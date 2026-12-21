"""Export a historical roster or evaluate a forecast CSV without importing participant code."""

import argparse
import csv
import json
import re
import sys
from decimal import Decimal
from itertools import zip_longest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from association import margins, truth
from forecast import by_origin, inputs, pool, schedule
from wxio import CREDIT, PANELS, check, dump, put, ratio

FIELDS = [
    "panel",
    "decision_utc",
    "target_day",
    "step",
    "available",
    "file_id",
    "reading",
    "forecast",
    "prior",
    "backup",
]
SCALE = 1000000


def roster(panel):
    check(panel in PANELS, "unknown panel")
    ledger, _ = pool(by_origin(inputs()), panel, "base")
    ordered = sorted(schedule(panel, "base", ledger), key=lambda r: (r["day"], r["step"]))
    for row in ordered:
        active = row["active"]
        values = (
            panel,
            row["deadline"],
            row["target"],
            row["step"],
            active,
            row["forecast"],
            row["x"] // 2 if active else "",
            row["raw"] // 2 if active else "",
            row["prior"],
            row["backup"],
        )
        yield dict(zip(FIELDS, map(str, values), strict=True))


def annotate(path):
    with path.with_name(path.name + ".credit.txt").open("x", encoding="utf8", newline="") as f:
        f.write(CREDIT + "\n")


def score(panel, submission):
    # Receive all values, require the full original input fields and a common
    # fallback. Forecast creation and access to labels occur in separate stages.
    with submission.open(encoding="utf8", newline="") as fp:
        return parse_and_score(panel, fp)


def parse_and_score(panel, fp):
    rows = []
    supplied = csv.DictReader(fp)
    check(supplied.fieldnames == FIELDS + ["estimate"], "wrong columns")
    for i, (r, v) in enumerate(zip_longest(roster(panel), supplied), start=2):
        check(
            r is not None and v is not None and None not in v and all(v[k] == r[k] for k in FIELDS),
            f"roster line {i}",
        )
        value = v["estimate"]
        check(
            value is not None and re.fullmatch(r"-?\d{1,6}(?:\.\d{1,6})?", value) is not None,
            f"finite decimal required at line {i}",
        )
        pred = int(Decimal(value) * SCALE)
        active = int(r["available"])
        ref = int(r["reading"] if active else r["backup"]) * SCALE
        check(active or pred == ref, f"invalid backup at line {i}")
        rows.append((r, pred, ref, active))
    y = truth()
    full = {}
    complete = {}
    seen = {}
    total = sum_ref = sum_rule = lost = scheduled = observed = exposed = 0
    for r, estimate, base, active in rows:
        scheduled += 1
        exposed += active
        if r["target_day"] not in y:
            lost += abs(base - estimate)
            continue
        actual = y[r["target_day"]] * (SCALE // 2)
        observed += 1
        left, right = abs(base - actual), abs(estimate - actual)
        sum_ref += left
        sum_rule += right
        total += left - right
        if active:
            d = r["decision_utc"][:10]
            full.setdefault(d, [0, 0, 0])[int(r["step"]) - 1] = left - right
            seen[d] = seen.get(d, 0) + 1
    complete = {k: v for k, v in full.items() if seen[k] == 3}
    a, lines = margins(full, False)
    b, curves = margins(complete)
    check(a["total2"] == total, "sum")
    result = dict(
        panel=panel,
        scheduled=scheduled,
        available=exposed,
        scored=observed,
        reference_mae=ratio(sum_ref, observed * SCALE),
        entrant_mae=ratio(sum_rule, observed * SCALE),
        gain=ratio(total, observed * SCALE),
        lower=ratio(total - lost, scheduled * SCALE),
        upper=ratio(total + lost, scheduled * SCALE),
        calendar_files=a["files"],
        calendar_first=a["file"],
        complete_files=b["files"],
        complete_first=b["file"],
        complete_month=b["month"],
        classification=b["result"],
    )

    def curve(metric, points, k, n):
        return {
            name: ratio(metric["total2"] - chunk[k], n * SCALE) for name, chunk in points.items()
        }

    outputs = []
    for scope, metrics, removal, den in [
        ("calendar", a, lines, observed),
        ("complete", b, curves, 3 * len(complete)),
    ]:
        for i in range(metrics["files"] + 1):
            v = curve(metrics, removal, i, den)
            outputs.append(
                dict(
                    scope=scope,
                    budget=i,
                    linked=v["file"],
                    month=v.get("month", ""),
                    selective=v["selective"],
                    per_step=v["per_step"],
                )
            )
    return result, outputs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(required=True, dest="mode")
    for command in ["export", "score"]:
        p = sub.add_parser(command)
        p.add_argument("panel", choices=list(PANELS))
        if command == "score":
            p.add_argument("file", type=Path)
        p.add_argument("out", type=Path)
    args = parser.parse_args()
    if args.mode == "export":
        annotate(args.out)
        put(args.out, roster(args.panel))
    else:
        outcome, paths = score(args.panel, args.file)
        args.out.mkdir(exist_ok=False, parents=True)
        (args.out / "CREDIT.txt").write_bytes((CREDIT + "\n").encode())
        dump(args.out / "summary.json", outcome)
        put(args.out / "curve.csv", paths)
        print(json.dumps(outcome))


if __name__ == "__main__":
    main()
