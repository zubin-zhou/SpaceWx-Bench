"""Reproduce published response tables, train controls, and verify independent endpoints."""

from pathlib import Path
from time import perf_counter
import argparse
from robust import HERE, need, write
from common import read, sha
from study import main
from other_tasks import days, radio


def check(out):
    ref = HERE / "tables"
    rows = [p for p in ref.iterdir() if p.is_file() and p.name != "timing.csv"]
    need(len(rows) == 21, "table count")
    for p in rows:
        need(sha(p) == sha(out / p.name), p.name)
    # The previous evaluator was run before this study. Verify every standard endpoint.
    prev = HERE.parent / "fair/tables"
    lookup = {
        (r["panel"], r["model"], r["rate"]): r
        for r in read(prev / "decision/scores.csv")
        if r["threshold"] == "ordinary"
    }
    count = 0
    for r in read(out / "curves.csv"):
        key = r["panel"], r["model"], r["rate"]
        if key not in lookup or r["rule"] != "continuous-any" or r["runs"] != "2":
            continue
        v = lookup[key]
        if r["cap"] == "0":
            need((r["hits"], r["false_h"]) == (v["intact"], v["merged_h"]), "intact")
            count += 1
        if r["cap"] == v["cap"]:
            need((r["hits"], r["max_false_h"]) == (v["minimum"], v["max_h"]), "minimum")
            count += 1
    need(count == 144, "incomplete endpoints")
    print(len(rows), "files match and", count, "prior Kp endpoints agree")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    a.out.mkdir(parents=True)
    start = perf_counter()
    main(a.out)
    days(a.out)
    radio(a.out)
    check(a.out)
    print("Seconds", round(perf_counter() - start, 2))
