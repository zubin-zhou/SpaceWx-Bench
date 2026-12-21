"""Test late postings, immutability, empty submissions and all public reference scores."""

import argparse
import csv
from datetime import timedelta
from itertools import product
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import submit as model
from weekly import need
from deadlines import read, LEADS, DATES
from policies import actions, Forecast


def check_cli(out, tables):
    out.mkdir(exist_ok=False, parents=True)
    base = out / "example.csv"
    model.create(base, True)
    model.run(base, out / "demo")
    spec = list(read(out / "demo/decisions.csv"))
    need(len(spec) == 4107, "Whole calendar")
    for r in spec:
        h = int(r["start_h"])
        need(
            int(r["source_lead"]) == (48 if h == 24 else 72)
            and float(r["peak_kp"]) == (5 if h == 24 else 4),
            "A late version arrived prematurely",
        )
    for filename, filters, keys, fields in [
        (
            "actions",
            "reference",
            ("period", "truth", "rule"),
            "actions misses late_twice area_exact cost_per_day",
        ),
        ("daily", "combined", ("period", "truth", "lead_h", "support"), "mae"),
    ]:
        ref = {
            tuple(r[k] for k in keys): r
            for r in read(tables / (filename + ".csv"))
            if r["version"] == "latest" and (filename == "actions" or r["policy"] == filters)
        }
        for r in read(out / "demo" / ("scores.csv" if filename == "daily" else "actions.csv")):
            if filename == "daily":
                if r["support"] != "service":
                    continue
                r["lead_h"] = r["start_h"]
                r["mae"] = r["reference_mae"]
            elif r["service"] != filters:
                continue
            q = ref.pop(tuple(r[k] for k in keys))
            for name in fields.split():
                need(
                    q[name] == r[name]
                    or (
                        name == "cost_per_day"
                        and math.isclose(float(q[name]), float(r[name]), abs_tol=1e-11)
                    ),
                    name,
                )
        if filename == "daily":
            need(len(ref) == 18 and all(k[-1] == "direct" for k in ref), "Unused service scores")
        else:
            need(not ref, "Omitted action")
    file = out / "input.csv"

    def send(items):
        with file.open("w", encoding="utf8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(model.HEADER)
            w.writerows(items)
        return model.extract(file)[0]

    need(send([]) == {}, "Empty submission")
    key0, (day, _, t0) = next(model.schedule())
    post = model.stamp(t0)
    row = [*key0, post, post, "day001", "5"]
    r = send([row])
    need(model.route(r, day, 72, t0)[0] == 72, "Equality was not accepted")
    invalid = [["x"], row[:-1], row + ["more"]]
    for k, values in {
        0: ["", post[:-1], post[:10]],
        1: ["1990-01-01T00:00:00Z"],
        2: ["072", "48"],
        3: ["none", model.stamp(t0 + timedelta(seconds=1))],
        4: [
            model.stamp(t0 - timedelta(seconds=1)),
            model.stamp(day),
            post[:-1],
            post[:-1] + "+00:00",
        ],
        5: ["", "=file", "../../step", "x " * 100],
        6: [
            "-1e-22",
            "9.0000000000000000001",
            "4.999999999999999999",
            "6_0",
            "NaN",
            "1e-900",
            "1e300",
            "Inf",
            "2.0 ",
        ],
    }.items():
        invalid.extend(row[:k] + [v] + row[k + 1 :] for v in values)
    duplicate = [*list(model.schedule())[1][0], *row[3:]]
    trials = [[x] for x in invalid] + [
        [row, row],
        [row, duplicate[:-1] + ["6"]],
        [row, duplicate[:4] + [model.stamp(t0 + timedelta(days=1))] + duplicate[5:]],
    ]
    for records in trials:
        try:
            send(records)
        except ValueError:
            continue
        raise ValueError("Bad row passed")
    send([row, duplicate])
    # 0 = no forecast, 1 = exact, 2 = one second late, 3 = a full day late,
    # 4 = one second after the next decision, capped just before the target day.
    examples = 0
    for slots in product(range(5), repeat=3):
        inputs = {}
        for slot, h in zip(slots, LEADS, strict=True):
            if not slot:
                continue
            late = [0, 0, 1, 86400, 86401][slot]
            inputs[day, h] = (
                min(day - timedelta(seconds=1), day - timedelta(hours=h) + timedelta(seconds=late)),
                str(h),
                6,
                "fixed",
            )
        for h in LEADS:
            cutoff = day - timedelta(hours=h)
            best = min((k for (_, k), x in inputs.items() if k >= h and x[0] <= cutoff), default=0)
            source, p, _, _ = model.route(inputs, day, h, cutoff)
            need(source == best and p.value == (18 if best else 9), "Carriage failure")
            examples += 1
    patterns = 0
    for ids in product("ABC", repeat=3):
        for alarms in product([False, True], repeat=3):
            seq = [
                Forecast(15 if q else 14, "weekly", k, 0, k)
                for q, k in zip(alarms, ids, strict=True)
            ]
            due = actions(seq, seq)
            n = [k for k, q in zip(LEADS, alarms, strict=True) if q]
            versions = {}
            for u, b, id0 in zip(LEADS, alarms, ids, strict=True):
                if b:
                    versions.setdefault(id0, u)
            v = list(versions.values())
            need(due["repeat"] == (n[1] if len(n) > 1 else 0), "Repeat")
            need(
                due["edition"] == due["distinct"] == (v[1] if len(v) > 1 else 0), "Source identity"
            )
            patterns += 1
    need(len(DATES) == 1369, "Days")
    result = dict(
        status="passed",
        calendar=len(spec),
        rejected=len(trials),
        arrivals=examples,
        patterns=patterns,
        reference_regions=66,
    )
    with (out / "report.json").open("x", encoding="utf8", newline="") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print(result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--tables", type=Path, required=True)
    a = p.parse_args()
    check_cli(a.out, a.tables)
