"""Create a label-free D4/D5 input file or score a participant's numeric CSV.

No participant executable is loaded. Predictions transform one eligible
bulletin at a time, so the same submitted rows support every timing scenario.
"""

import argparse
import csv
from collections import defaultdict
from datetime import date, timedelta
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from matched import source, need, parse, write
from archive import upper
from frontier import Episode, achieved, check_episodes, problem, single, subsets

KEYS = ("archive", "target_date", "decision_utc", "slot_utc", "file_sha256", "available_utc")
VALUES = tuple("kp_thirds_%02d" % h for h in range(0, 24, 3)) + ("x_percent",)
DEFAULT = (6,) * 8 + (5,)
DAY = timedelta(days=1)


def ticks():
    for s in ("iem", "ncei"):
        for i in range(1369):
            t = date(2023, 1, 1) + i * DAY
            yield s, str(t), parse(str(t - DAY) + "T12:35:00Z")


def candidates(archive):
    by = {}
    for r in archive.rows("messages.csv"):
        s = r["archive"]
        if r["status"] != {"iem": "chosen", "ncei": "retained"}[s]:
            continue
        k = s, parse(r["scheduled_utc"])
        need(k not in by, "Archive slot duplicated")
        by[k] = r
    for s, t, decision in ticks():
        for j in range(4):
            q = decision - timedelta(minutes=5, hours=12 * j)
            r = by.get((s, q))
            if r is None:
                continue
            when = max(
                upper(r["issued_utc"]), upper(r["stamp_utc"]) if s == "iem" else r["stamp_utc"]
            )
            if parse(when) > decision:
                continue
            fields = ["kp%02d" % k for k in range(0, 24, 3)] + ["r3"]
            row = dict(
                archive=s,
                target_date=t,
                decision_utc=decision.strftime("%Y-%m-%dT%H:%M:%SZ"),
                slot_utc=r["scheduled_utc"],
                file_sha256=r["sha256"],
                available_utc=when,
            )
            row.update({name: int(r[f"d{j // 2 + 1}_{key}"]) for name, key in zip(VALUES, fields)})
            yield row


def validate(expected, submitted):
    waiting = {tuple(r[k] for k in KEYS): r for r in expected}
    need(len(waiting) == len(expected), "Candidate collision")
    grouped = defaultdict(dict)
    with submitted.open(encoding="utf8", newline="") as f:
        rows = csv.DictReader(f, strict=True)
        need(tuple(rows.fieldnames or ()) == KEYS + VALUES, "Unexpected header or field order")
        for row in rows:
            need(None not in row and None not in row.values(), "Incomplete or extra fields")
            k = tuple(row[t] for t in KEYS)
            need(k in waiting, "Duplicate, foreign or altered key or timestamp")
            del waiting[k]
            s, t, clock, slot, name, stamp = k
            delta = (parse(clock) - parse(stamp)).total_seconds()
            need(0 <= delta, "Forecast unavailable")
            latest = slot[:10] == clock[:10] and slot[11:16] == "12:30"
            numbers = []
            for label in VALUES:
                x = row[label]
                limit = 100 if label == "x_percent" else 27
                need(
                    len(x) <= 3
                    and x.isascii()
                    and x.isdigit()
                    and str(int(x)) == x
                    and 0 <= int(x) <= limit,
                    "Report canonical integer predictions in physical range",
                )
                numbers.append(int(x))
            grouped[s, t][slot] = (name, latest, delta < 10800, tuple(numbers))
    need(not waiting, "Missing eligible candidate")
    return grouped


def build(archive, submitted):
    # Reconstruct the forecast roster BEFORE opening verification files.
    expected = list(candidates(archive))
    predictions = validate(expected, submitted)
    kp = {}
    for file in ("kp.csv", "kp26.csv"):
        for r in archive.rows(file):
            stamp = r["target_utc"]
            need(stamp not in kp, "Duplicate verification")
            kp[stamp] = int(r["kp_thirds"])
    x = {r["target_utc"][:10]: 100 * int(r["flux"]) for r in archive.rows("flare.csv")}
    need(len(kp) == 8 * 1369 and len(x) == 1369, "Label coverage")
    panels = defaultdict(list)
    count = defaultdict(int)
    for s, t, decision in ticks():
        panel = s + ("_2026" if t[:4] == "2026" else "_2023-25")
        y = tuple(kp[f"{t}T{h:02d}:00:00Z"] for h in range(0, 24, 3))
        chosen = predictions[s, t]
        slot_order = [chosen[key] for key in sorted(chosen, reverse=True)]
        count[panel] += len(slot_order)
        states = {}
        for miss in subsets([f for f, _, late, _ in slot_order if late]):

            def pick(withhold):
                return next(
                    (p for f, new, _, p in slot_order if f not in miss and not (new and withhold)),
                    DEFAULT,
                )

            new, old = pick(False), pick(True)
            states[miss] = (
                sum(abs(p - truth) - abs(q - truth) for p, q, truth in zip(new, old, y)),
                (new[-1] - x[t]) ** 2 - (old[-1] - x[t]) ** 2,
            )
        panels[panel].append(Episode(t, states))
    return panels, count


def frontier_2d(p, limit):
    """Pareto DP over integer changes at each exact file count, up to limit."""
    keep = {0: {0: (0, ())}}
    for alternatives in p.groups.values():
        after = {}
        for used, previous in keep.items():
            for action, (delta1, delta2) in alternatives.items():
                fee = used + len(action)
                if fee > limit:
                    continue
                states = after.setdefault(fee, {})
                for a, (b, files) in previous.items():
                    x, y = a + delta1, b + delta2
                    if x not in states or y > states[x][0]:
                        states[x] = y, files + action
        for fee, states in after.items():
            best = None
            take = {}
            for x in sorted(states, reverse=True):
                y, files = states[x]
                if best is None or y > best:
                    take[x] = y, files
                    best = y
            after[fee] = take
        keep = after
    for fee in sorted(keep):
        for a, (b, files) in keep[fee].items():
            if a > p.rhs[0] and b > p.rhs[1]:
                need(len(files) == fee and min(achieved(p, files)) > 0, "DP witness")
                return sorted(files)
    return None


def score(archive, submitted, output, limit=12):
    need(0 <= limit <= 100, "Choose a limit between 0 and 100")
    data, counts = build(archive, submitted)
    output.mkdir(parents=True)
    summary = []
    for name, events in data.items():
        exposed = check_episodes(events)
        nominal = [sum(e.states[()][i] for e in events) for i in (0, 1)]
        document = {
            "names": ["D4", "D5"],
            "episodes": [
                {
                    "id": e.name,
                    "states": [
                        {"late": list(key), "loss_sums": sums} for key, sums in e.states.items()
                    ],
                }
                for e in events
            ],
        }
        with (output / (name + ".json")).open("x", encoding="utf8", newline="\n") as f:
            json.dump(document, f, separators=(",", ":"))
            f.write("\n")
        separate = [
            single(problem(events, (j,)), 0) if value else None for j, value in enumerate(nominal)
        ]
        witness = None
        if not all(nominal):
            status = "nominal tie"
        elif None in separate:
            status = "impossible"
        else:
            p = problem(events, (0, 1))
            witness = frontier_2d(p, min(exposed, limit))
            if witness is not None:
                status = "exact"
            elif limit >= exposed:
                status = "impossible"
            else:
                status = f"no witness through {limit}"
        n = len(events)
        summary.append(
            dict(
                panel=name,
                scheduled=n,
                candidates=counts[name],
                exposed=exposed,
                kp_sum=nominal[0],
                x_sum=nominal[1],
                delta_mae=f"{nominal[0] / (24 * n):.10f}",
                delta_brier=f"{nominal[1] / (10000 * n):.10f}",
                kp_files=separate[0],
                x_files=separate[1],
                joint=len(witness) if witness else None,
                status=status,
                witness=" ".join(witness or []),
            )
        )
    write(output / "scores.csv", summary)
    return summary


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("mode", choices=["prepare", "score"])
    ap.add_argument("inputs", type=Path)
    ap.add_argument("submission", type=Path)
    ap.add_argument("out", type=Path, nargs="?")
    ap.add_argument("--limit", type=int, default=12)
    args = ap.parse_args()
    a = source(args.inputs)
    if args.mode == "prepare" and args.out is None:
        rows = list(candidates(a))
        write(args.submission, rows)
        print(len(rows), "eligible rows")
    elif args.mode == "score" and args.out is not None:
        report = score(a, args.submission, args.out, args.limit)
        for r in report:
            print(r["panel"], r["delta_mae"], r["delta_brier"], r["status"], r["joint"])
    else:
        ap.error("Prepare writes a single file. Scoring requires an output directory.")
