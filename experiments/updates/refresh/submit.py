"""Issue checks and point scores for a decision shared by four forecasting tasks."""

import argparse
import csv
from datetime import datetime
from decimal import Decimal
import math
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acquire import (
    DATES,
    KEY,
    MODELS,
    PAIRS,
    TASKS,
    keys,
    load_cells,
    need,
    sha,
    validation_end,
    save,
)

COLUMNS = KEY + ["through_utc", "p_D"]
NUMBER = re.compile(r"(?:0(?:\.[0-9]{1,24})?|1(?:\.0{1,24})?)", re.ASCII)
PROB = {"D": "1", "W": "0", "equal": "0.5"}


def parse(file, stop):
    roster = {
        tuple(str(field) for field in row): row for y in range(1980, stop + 1) for row in keys(y)
    }
    result = {}
    with Path(file).open("r", encoding="ascii", newline="") as f:
        rd = csv.reader(f, strict=True)
        need(next(rd, None) == COLUMNS, "Incorrect columns")
        for line in rd:
            need(len(line) == len(COLUMNS), "Field count")
            tag = tuple(line[:5])
            need(tag in roster, "Unknown or noncanonical key")
            case = roster[tag]
            need(case not in result, "Repeated decision")
            through, d = line[5:]
            if through != "fixed":
                date = datetime.strptime(through, DATES)
                need(
                    date.strftime(DATES) == through and date < validation_end(case[0]),
                    "Release too late",
                )
            need(NUMBER.fullmatch(d) is not None, "p_D must be a decimal from zero to one")
            exact = Decimal(d)
            value = float(exact)
            need(
                (exact == 1) == (value == 1.0) and (exact == 0) == (value == 0.0),
                "Indistinguishable probability",
            )
            result[case] = value
    need(len(result) == len(roster), "Incomplete submission")
    return result


def template(path, stop, method):
    with path.open("x", encoding="ascii", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        for y in range(1980, stop + 1):
            for case in keys(y):
                writer.writerow([*case, "fixed", PROB[method]])


def metrics(sums, file, stop):
    p = parse(file, stop)
    byyear = {}
    for y in range(1980, stop + 1):
        entries = byyear[y] = {}
        for (o, h, m, c, b, t, j), (n, prior, d, w, both) in sorted(sums[y].items()):
            pr = p[y, o, h, m, c]
            row = entries.setdefault((o, h, m, j), [])
            row.append([n, n * pr, pr * d + (1.0 - pr) * w, prior, d, w, both])
    for first, last in [(1980, 2025), *((y, y) for y in range(1980, stop + 1))]:
        for old, new in PAIRS:
            for m in MODELS:
                for task in TASKS:
                    combined = [
                        obs for y in range(first, last + 1) for obs in byyear[y][old, new, m, task]
                    ]
                    n, uses, *losses = map(math.fsum, zip(*combined))
                    root = task in TASKS[:2]
                    policy, base, d, w, both = [math.sqrt(x / n) if root else x / n for x in losses]
                    yield dict(
                        start=first,
                        last=last,
                        old=old,
                        new=new,
                        learner=m,
                        task=task,
                        n=int(n),
                        p_D=uses / n,
                        metric="RMSE" if root else "Brier",
                        score=policy,
                        prior=base,
                        D=d,
                        W=w,
                        B=both,
                        minus_D=policy - d,
                        minus_W=policy - w,
                    )


def run(a):
    if a.command == "create":
        template(a.file, a.last, a.rule)
        print(len(parse(a.file, a.last)), "canonical decisions")
    else:
        data, calendar = load_cells(a.data)
        rows = list(metrics(data, a.file, max(calendar)))
        a.out.mkdir(exist_ok=False, parents=True)
        with (a.out / "scores.csv").open("x", encoding="ascii", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        save(
            a.out / "report.json",
            dict(trials=sha(a.data / "cells.csv"), decisions=sha(a.file), rows=len(rows)),
        )
        print(len(rows), "scores")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="command", required=True)
    first = sub.add_parser("create")
    first.add_argument("file", type=Path)
    first.add_argument("--rule", choices=sorted(PROB), default="equal")
    first.add_argument("--last", choices=(2025, 2026), default=2026, type=int)
    second = sub.add_parser("score")
    second.add_argument("data", type=Path)
    second.add_argument("file", type=Path)
    second.add_argument("out", type=Path)
    run(p.parse_args())
