"""A standalone rule with no project imports and only the roster as input."""

import csv
import sys
from decimal import Decimal as Q
from pathlib import Path


def run(source, dest):
    with (
        source.open(encoding="utf8", newline="") as src,
        dest.open("x", newline="", encoding="utf8") as dst,
    ):
        rows = csv.DictReader(src)
        w = csv.DictWriter(dst, fieldnames=rows.fieldnames + ["estimate"], lineterminator="\n")
        w.writeheader()
        for r in rows:
            if r["available"] == "0":
                val = Q(r["backup"])
            else:
                previous = Q(r["prior"] or r["reading"])
                x, f = Q(r["reading"]), Q(r["forecast"])
                if previous == x:
                    val = (x + f) / 2
                elif previous < x:
                    val = max(x, f)
                else:
                    val = min(x, f)
            w.writerow({**r, "estimate": val})
    notice = source.with_name(source.name + ".credit.txt")
    if notice.exists():
        with dest.with_name(dest.name + ".credit.txt").open("xb") as f:
            f.write(notice.read_bytes())


if __name__ == "__main__":
    run(*map(Path, sys.argv[1:]))
