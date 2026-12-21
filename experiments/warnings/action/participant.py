"""A small adapter for the recent three-lead service. No participant code is imported.
Export a label-free, dated roster. Supply replacement forecasts, then score.
The reference is the reading in the same report. Both sides revert to the
listed common backup on an unavailable pair or a file miss.
"""

import argparse
import csv
import io
import json
import re
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bundle import example
from common import HOURS, between, digest, need, save, write
from fit import labels, reports, sample

FIELDS = (
    "decision_utc",
    "target_utc",
    "lead",
    "document",
    "eligible_utc",
    "observation",
    "forecast",
    "backup",
)


def roster(data):
    # This path only reads the product fields, with no access to DSD labels.
    book = reports(data, "recent")
    records = []
    for d in between(date(2024, 1, 1), date(2026, 9, 30)):
        for h in HOURS:
            r, _ = sample(book, d, h)
            records.append(
                dict(
                    decision_utc=r["decision"] + "T23:00:00Z",
                    target_utc=r["target"] + "T20:00:00Z",
                    lead=str(h),
                    document=r["doc"],
                    eligible_utc=r["stamp"],
                    observation=str(r["x"]) if r["pair"] else "",
                    forecast=str(r["f"]) if r["pair"] else "",
                    backup=str(r["backup"]),
                )
            )
    return sorted(records, key=lambda r: (r["decision_utc"], r["lead"]))


def submit(data, source):
    # Reject a repeated/missing slot or rewritten input before loading outcomes.
    old = roster(data)
    expected = {tuple(r.values()): r for r in old}
    predictions = {}
    with source.open(encoding="utf8", newline="") as f:
        submitted = csv.DictReader(f, strict=True)
        need(submitted.fieldnames == list(FIELDS) + ["estimate"], "Submission columns")
        for row in submitted:
            need(None not in row and None not in row.values(), "Truncated or surplus fields")
            key = tuple(row[k] for k in FIELDS)
            need(key in expected, "Unexpected, changed or repeated input")
            r = expected.pop(key)
            p = row["estimate"]
            need(
                re.fullmatch(r"[0-9]{1,9}(?:\.[0-9]{1,10})?", p),
                "Use nonnegative decimal sfu, at most ten places",
            )
            y = Decimal(p)
            need(r["document"] or y == Decimal(r["backup"]), "Unknown fallback")
            predictions[key] = y
    need(not expected, "Remainder in the fixed calendar")
    return [(r, predictions[tuple(r.values())]) for r in old]


def fmt(v):
    return format(v, "f")


def score(data, source, out, budget):
    issued = submit(data, source)
    targets = labels(data)
    days = {}
    baseline = alternative = Decimal(0)
    total = 0
    for r, z in issued:
        d = r["decision_utc"][:10]
        file = r["document"]
        h = r["lead"]
        t = Decimal(targets[r["target_utc"][:10]][0])
        a = Decimal(r["observation"] or r["backup"])
        old = abs(t - a)
        new = abs(t - z)
        total += 1
        baseline += old
        alternative += new
        g = days.setdefault(
            d, dict(file=file or d, exposed=int(bool(file)), **{str(j): "" for j in HOURS})
        )
        need(g["file"] == (file or d) and g[h] == "", "Document coherence")
        g[h] = fmt(old - new)
    mem = io.StringIO()
    writer = csv.DictWriter(mem, list(next(iter(days.values()))), lineterminator="\n")
    writer.writeheader()
    writer.writerows(days.values())
    mem.seek(0)
    result = example(mem, budget)
    need(
        result["scheduled"] == total == 3012 and len(days) == 1006 and result["files"] == 985,
        "Schedule",
    )
    result.update(
        reference="same-report observation",
        units="sfu",
        mae_reference=float(baseline / total),
        mae_new=float(alternative / total),
    )
    out.mkdir(parents=True, exist_ok=False)
    write(out / "gains.csv", days.values())
    save(out / "result.json", result)
    return result


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    p = ap.add_subparsers(dest="mode", required=True)
    create = p.add_parser("export")
    create.add_argument("data", type=Path)
    create.add_argument("csv", type=Path)
    run = p.add_parser("score")
    run.add_argument("data", type=Path)
    run.add_argument("submission", type=Path)
    run.add_argument("output", type=Path)
    run.add_argument("-k", type=int)
    opt = ap.parse_args()
    need(
        digest(opt.data / "inputs.zip")
        == "dc1584058b0de9c8348a4919071e4834327824bc9e4a19c741a57a42b31191e7",
        "Official ledger",
    )
    if opt.mode == "export":
        print(write(opt.csv, roster(opt.data)), "scheduled estimates")
    else:
        print(json.dumps(score(opt.data, opt.submission, opt.output, opt.k), indent=2))
