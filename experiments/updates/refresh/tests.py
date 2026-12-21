"""Adversarial interface and clock checks. No scientific dependencies unless --numeric."""

import argparse
import copy
import csv
from io import StringIO
from pathlib import Path
import json
import math
import sys

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from acquire import (
    keys,
    read,
    sha,
    need,
    save,
    slots,
    load_cells,
    released,
    decisions,
    opt,
    validation_end,
)
from submit import template, parse, metrics
from play import canonical, no_repeat, check_reply
from hashlib import sha256


def run(a):
    a.out.mkdir(exist_ok=False, parents=True)
    data = a.data / "panel"
    counts = {}

    def test(name, ok):
        need(name not in counts and bool(ok), name)
        counts[name] = True

    def reject(name, operation):
        try:
            operation()
        except (ValueError, csv.Error, UnicodeError):
            test(name, True)
            return
        raise ValueError("Accepted " + name)

    file = a.out / "equal.csv"
    template(file, 2026, "equal")
    submitted = parse(file, 2026)
    test("decision count", len(submitted) == 846 and set(submitted.values()) == {0.5})
    rows = list(csv.reader(StringIO(file.read_text(encoding="ascii"))))

    def problem(name, change):
        lines = [row.copy() for row in rows]
        change(lines)
        path = a.out / "invalid.csv"
        with path.open("w", encoding="ascii", newline="") as f:
            csv.writer(f).writerows(lines)
        reject(name, lambda: parse(path, 2026))

    problem("absent", lambda r: r.pop())
    problem("duplicate", lambda r: r.append(r[-1]))
    problem("trailing column", lambda r: r[1].append("0"))
    problem("task column", lambda r: r[0].append("task"))
    problem("empty row", lambda r: r.append([]))
    for i, (column, value) in enumerate(
        [
            (0, "1979"),
            (0, "1980.0"),
            (1, "072"),
            (2, "23"),
            (3, "TREE"),
            (4, "01"),
            (4, "2"),
            (5, "1979-12-05T00:00:00Z"),
            (5, "1980-01-01T00:00:00Z"),
            (5, "1979-12-04"),
            (5, "1979-12-04T23:59:59+00:00"),
            (5, "1979-2-01T00:00:00Z"),
            (5, ""),
            *[
                (6, v)
                for v in (
                    "NaN",
                    "Infinity",
                    "-0.1",
                    "1.1",
                    " 0",
                    "1e-7",
                    "0.999999999999999999999",
                    "0.",
                    "+1",
                    "-0",
                    "01",
                    "",
                    "0." + "1" * 25,
                )
            ],
        ]
    ):
        problem("bad cell " + str(i), lambda r: r[1].__setitem__(column, value))
    dated = rows[1].copy()
    dated[5] = "1979-12-04T23:59:59Z"
    ok = a.out / "valid.csv"
    with ok.open("x", encoding="ascii", newline="") as f:
        csv.writer(f).writerows([rows[0], *reversed(rows[2:]), dated])
    test("order independent and second before cutoff", parse(ok, 2026) == submitted)
    reject("wrong endpoint", lambda: parse(ok, 2025))
    reject("duplicate JSON", lambda: json.loads('{"p_D":[],"p_D":[]}', object_pairs_hook=no_repeat))
    for i, msg in enumerate(
        [
            {},
            {"year": 1979, "p_D": ["0"] * 18},
            {"year": 1980, "p_D": [0] * 18},
            {"year": 1980, "p_D": ["0"] * 17},
            {"year": 1980, "p_D": ["0"] * 18, "task": "Dst"},
        ]
    ):
        reject("invalid player " + str(i), lambda: check_reply(msg, 1980))
    test("tie", opt(dict(a=(1, 2, 2))) == (0.5, [0.5], 0.0, 0.0, 0.0))
    test("zero old loss", opt(dict(a=(0, 1, 1))) is None)
    test("both signs", math.isclose(opt(dict(a=(2, 3, 1), b=(4, 1, 2)))[0], 0.2))
    test("one direction", opt(dict(a=(3, 2, 1)))[0] == 0 and opt(dict(a=(3, 1, 2)))[0] == 1)
    test("prefix days", sum(x[0] for x in slots(2026).values()) == 2160)
    test("leap", sum(x[0] for x in slots(2000).values()) == 2904)
    test("cutover", validation_end(2026).isoformat() == "2025-12-05T00:00:00")
    test("annual availability key", len(keys(2026)) == len(set(keys(2026))) == 18)

    sums, period = load_cells(data)
    test(
        "binary bound",
        all(
            max(v[1:]) <= v[0] + 1.0e-12
            for m in sums.values()
            for k, v in m.items()
            if k[-1] in ("entry", "occupancy")
        ),
    )
    panel = released(sums, period, 1980)
    test(
        "history hash",
        sha256(canonical(panel)).hexdigest() == read(a.data / "policy" / "views.json")["1980"],
    )
    test("release", panel["through_utc"] == "1979-12-04T22:00:00Z")
    test("prior only", set(r[0] for r in panel["rows"]) == set(range(1975, 1980)))
    late = copy.deepcopy(panel)
    late["through_utc"] = late["cutoff"]
    reject("equal cutoff", lambda: list(decisions(late)))
    after = copy.deepcopy(panel)
    after["rows"][-1][6] = 0
    reject("late block", lambda: list(decisions(after)))
    after["rows"][-1][0] = 1980
    reject("decision year in fit", lambda: list(decisions(after)))
    # The simple test complements the independent deletion check across all years.
    zero = {
        k: {j: ((v[0],) + (0.0,) * 4 if k == 1979 and not j[-2] else v) for j, v in r.items()}
        for k, r in sums.items()
        if k < 1980
    }
    test("poison late losses", released(zero, period, 1980) == panel)
    zero[1975] = {j: (v[0], 0.0, 0.0, 0.0, 0.0) for j, v in zero[1975].items()}
    test("positive control", released(zero, period, 1980) != panel)
    output = list(metrics(sums, file, 2026))
    test("score count", len(output) == 1728)
    test(
        "expectation over losses",
        all(
            math.isclose(z["score"] ** 2, (z["D"] ** 2 + z["W"] ** 2) / 2, rel_tol=1.0e-12)
            if z["metric"] == "RMSE"
            else math.isclose(z["score"], (z["D"] + z["W"]) / 2, rel_tol=1.0e-12)
            for z in output
        ),
    )
    tmp = a.out / "broken"
    tmp.mkdir()
    raw = (data / "cells.csv").read_text(encoding="ascii").splitlines()

    def damage(label, value, update=True):
        fp = tmp / "cells.csv"
        fp.write_text("\n".join(value) + "\n", encoding="ascii", newline="\n")
        cfg = read(data / "summary.json")
        if update:
            cfg["cells"] = sha(fp)
        (tmp / "summary.json").write_text(json.dumps(cfg), encoding="ascii")
        reject(label, lambda: load_cells(tmp))

    damage("digest", raw[:-1], False)
    damage("missing task", raw[:-1])
    damage("duplicate trial", [*raw[:3], raw[2], *raw[3:]])
    for col, value in [
        (2, "49"),
        (3, "2"),
        (4, "15"),
        (5, "3"),
        (6, "0"),
        (7, "oracle"),
        (8, "other"),
        (9, "NaN"),
        (12, "-1"),
    ]:
        x = raw[1].split(",")
        x[col] = value
        damage("panel column " + str(col), [raw[0], ",".join(x), *raw[2:]])
    if a.numeric:
        numeric(test, reject)
    save(a.out / "passed.json", counts)
    print(len(counts), "interface and time checks")


def numeric(test, reject):
    import numpy as np
    from frontier import statistics, project
    from windows import VIEWS, labels, grid, history, complete

    v = np.array([110])
    raw = np.arange(140 * 5, dtype=float).reshape(140, 5)
    k = np.zeros(140)
    z = history(raw, v)
    test(
        "13 views",
        len(VIEWS) == 13 and sum(VIEWS["h48_24W"].flat) == 216 and VIEWS["h48_24D"].sum() == 144,
    )
    test("availability", complete(z).all())
    for lead in (24, 48, 72):
        mask = VIEWS[f"h{lead}"]
        issue = v[0] - lead
        before = z[:, mask].copy()
        mutated = raw.copy()
        mutated[issue - 1 :] = -1.0e6
        test("future denied " + str(lead), np.array_equal(history(mutated, v)[:, mask], before))
        mutated[issue - 2] = -2.0e6
        test(
            "last observable " + str(lead), not np.array_equal(history(mutated, v)[:, mask], before)
        )
    new = raw.copy()
    new[61:85, 0] = -1.0e6
    test(
        "W cannot use fresh Dst",
        np.array_equal(history(new, v)[:, VIEWS["h48_24W"]], z[:, VIEWS["h48_24W"]]),
    )
    test(
        "D admits fresh Dst",
        not np.array_equal(history(new, v)[:, VIEWS["h48_24D"]], z[:, VIEWS["h48_24D"]]),
    )
    # Disturbed hours at v-25 and v-24 create occupancy without a fresh entry.
    for i, (active, outcomes) in enumerate(
        [
            ([], (0, 0)),
            ([86], (1, 1)),
            ([85, 86], (0, 1)),
            ([109], (1, 1)),
            ([110], (0, 0)),
            ([85, 109], (0, 1)),
            ([84, 109], (1, 1)),
        ]
    ):
        x = raw.copy()
        x[active, 0] = -50
        test("event " + str(i), tuple(labels(x, k, v)[0, 2:].astype(int)) == outcomes)
    reject("missing target end", lambda: labels(raw, k[:112], v))
    for year in range(1975, 2027):
        train, evaluate, end = grid(year)
        test("cut " + str(year), train[-1] + 4 < end < evaluate[0] - 72)
    x = np.array([1.0, -0.5, 0.0, 0.5])
    fixed, rule, margin = statistics(x, -x / 2, x / 2)
    test("constant optimum", abs(fixed - 1.0 / 3) < 1.0e-14 and rule == 0.5 and margin < 0)
    box = np.stack((x, -x / 2, x / 2))
    r = project(box, box)
    test("point region", r["margin_low"] == r["margin_high"] == margin)
    test("signed improvement", statistics(x, -abs(x) - 1, -np.ones(4))[1] < 0)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--data", type=Path, default=ROOT / "data")
    p.add_argument("--numeric", action="store_true")
    run(p.parse_args())
