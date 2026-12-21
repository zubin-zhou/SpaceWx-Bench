"""Standalone participant. This file only receives the exported input CSV.
Cap the proposed change, then halve it. This is an interface example,
not a fitted model or a claim of competitive performance.
"""

import argparse
import csv
from decimal import Decimal
from pathlib import Path


def predict(r, method):
    if not r["document"]:
        return r["backup"]
    x = Decimal(r["observation"])
    f = Decimal(r["forecast"])
    if method == "reference":
        return str(x)
    if method == "midpoint":
        return str((x + f) / 2)
    # Small bounded correction. Uses just the two simultaneous inputs.
    return str(x + max(-3, min(3, f - x)) / Decimal(2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("inputs", type=Path)
    p.add_argument("submission", type=Path)
    p.add_argument("--method", choices=["reference", "midpoint", "capped"], default="capped")
    args = p.parse_args()
    with (
        args.inputs.open(encoding="utf8", newline="") as fi,
        args.submission.open("x", encoding="utf8", newline="") as fo,
    ):
        raw = csv.DictReader(fi)
        w = csv.DictWriter(fo, raw.fieldnames + ["estimate"], lineterminator="\n")
        w.writeheader()
        for row in raw:
            w.writerow(dict(row, estimate=predict(row, args.method)))
