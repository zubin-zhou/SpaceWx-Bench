"""Standard-library annual policy interface and validation on the declared release clock."""

import argparse
from datetime import datetime
from fractions import Fraction
import sys
import csv
import math
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "reproduce"))
from value_rules import decimal_value

TASKS = ("Dst", "Kp", "entry")
BASE = ("native", "inclusive", "linear", "climate")
HEADER = ("year", "task", "fallback", "fit_end_utc", "old", "mean")


def need(test, why):
    if not test:
        raise ValueError(why)


def schedule(last):
    need(last in (2025, 2026), "Unsupported final year")
    return tuple(
        (y, t, n)
        for y in range(1980, last + 1)
        for t in TASKS
        for n in (BASE + (("persistence",) if t == "Dst" else ()))
    )


def cutoff(year):
    return f"{year - 1:04d}-12-05T00:00:00Z"


def check_weight(u, v):
    need(
        math.isfinite(u) and math.isfinite(v) and 0 <= u <= 1 and 0 <= v <= 1 and u + v <= 1,
        "Infeasible weights",
    )
    return u, v


def check_time(y, s):
    if s == "fixed":
        return
    fmt = "%Y-%m-%dT%H:%M:%SZ"
    stamp = datetime.strptime(s, fmt)
    need(stamp.strftime(fmt) == s and s < cutoff(y), "Late or noncanonical validation release")


def read(file, last):
    roster = set(schedule(last))
    rows = {}
    with file.open(encoding="utf8", newline="") as stream:
        r = csv.reader(stream, strict=True)
        need(tuple(next(r, [])) == HEADER, "Expected " + ",".join(HEADER))
        for number, line in enumerate(r, 2):
            need(
                len(line) == len(HEADER) and all(c and c == c.strip() for c in line),
                f"Malformed row {number}",
            )
            y, t, b, s, a, m = line
            need(len(y) == 4 and y.isascii() and y.isdigit(), "Year field")
            key = int(y), t, b
            need(key in roster and key not in rows, "Unknown or duplicate key " + str(key))
            check_time(int(y), s)
            u = decimal_value(a, 1, "Old weight")
            v = decimal_value(m, 1, "Mean weight")
            # The exact decimal constraint also applies when the binary sum rounds to one.
            if u and v:
                need(Fraction(a) + Fraction(m) <= 1, "Decimal weights exceed unity")
            rows[key] = check_weight(u, v)
    return rows


def emit(file, last, how):
    with file.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(HEADER)
        if how == "empty":
            return
        for y, t, b in schedule(last):
            u, v = {"half": (0.5, 0), "shrink": (0, 0.5), "keep": (1, 0), "immediate": (0, 0)}[how]
            writer.writerow([y, t, b, "fixed", u, v])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("file", type=Path)
    p.add_argument("--end", type=int, choices=(2025, 2026), required=True)
    p.add_argument("--create", choices=("empty", "half", "shrink", "keep", "immediate"))
    a = p.parse_args()
    if a.create:
        emit(a.file, a.end, a.create)
    n = len(read(a.file, a.end))
    print(n, "declared rules,", len(schedule(a.end)) - n, "using immediate service by default")
