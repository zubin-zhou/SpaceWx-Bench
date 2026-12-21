"""Exact loss accounting for a shared bulletin. Python 3.11+, standard library.

Input: columns file,exposed and one column of signed gain for each lead. Positive
values favor replacing the old method. Empty cells are UNSCHEDULED, zero is a
scheduled zero. The two forecasts must fall back to the same loss on a late use.
The caller is responsible for the schedule, chronology and units.
"""

import argparse
import csv
import json
import re
from itertools import accumulate
from pathlib import Path

RULES = ("file", "same_roster", "per_lead")


def check(q, text):
    if not q:
        raise ValueError(text)


def prefix(g):
    return list(accumulate(sorted((max(0, x) for x in g), reverse=True), initial=0))


def sweep(nominal, exposed):
    """Unnormalized gains. Each row is one exposed file, zeros for absent edges."""
    n = len(exposed)
    file = prefix(map(sum, exposed))
    joint = prefix(sum(max(0, x) for x in row) for row in exposed)
    lead = [0] * (n + 1)
    for col in zip(*exposed, strict=True):
        for k, g in enumerate(prefix(col)):
            lead[k] += g
    check(
        all(a <= b <= c for a, b, c in zip(file, joint, lead, strict=True)),
        "Non-nested uncertainty",
    )
    return {r: [nominal - g for g in v] for r, v in zip(RULES, (file, joint, lead), strict=True)}


def cancelled(row):
    return min(sum(x for x in row if x > 0), -sum(x for x in row if x < 0))


def first(seq, strict=False):
    return next((j for j, x in enumerate(seq) if (x < 0 if strict else x <= 0)), None)


def summary(nominal, exposed):
    curves = sweep(nominal, exposed)
    gap = curves["file"][-1] - curves["per_lead"][-1]
    check(
        gap == sum(map(cancelled, exposed)) and curves["same_roster"][-1] == curves["per_lead"][-1],
        "Cancellation mismatch",
    )
    info = dict(
        files=len(exposed), mixed=sum(cancelled(r) > 0 for r in exposed), nominal=nominal, gap=gap
    )
    for name, g in curves.items():
        info[name + "_erase"] = first(g)
        info[name + "_reverse"] = first(g, True)
        info[name + "_worst"] = g[-1]
    return info, curves


def parse(stream):
    reader = csv.reader(stream, strict=True)
    fields = next(reader, [])
    check(
        fields[:2] == ["file", "exposed"] and 3 <= len(fields) <= 1026,
        "Expected file,exposed,lead1,...",
    )
    check(
        len(set(fields)) == len(fields)
        and all(re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", a) for a in fields),
        "Duplicate or malformed column",
    )
    seen = set()
    n = nominal = 0
    exposed = []
    for row in reader:
        check(len(row) == len(fields), "Wrong row length")
        key, flag, *values = row
        check(
            re.fullmatch("[A-Za-z0-9][A-Za-z0-9_.:-]{0,127}", key) and key not in seen,
            "Invalid or repeated file",
        )
        seen.add(key)
        check(flag in ("0", "1") and any(values), "Missing schedule or invalid flag")
        gains = []
        for x in values:
            if x:
                check(
                    re.fullmatch(r"-?[0-9]{1,15}(?:\.[0-9]{1,10})?", x),
                    "Use finite decimal gains with at most ten places",
                )
                whole, _, frac = x.lstrip("-").partition(".")
                g = int(whole + frac.ljust(10, "0")) * (-1 if x.startswith("-") else 1)
                n += 1
                nominal += g
            else:
                g = 0
            gains.append(g)
        if flag == "1":
            exposed.append(gains)
    check(n > 0, "Empty input")
    return n, nominal, exposed


def example(stream, k=None):
    n, total, x = parse(stream)
    check(k is None or type(k) == int and 0 <= k <= len(x), "Budget outside file roster")
    info, curves = summary(total, x)
    info["scheduled"] = n
    den = 10**10 * n
    for key in info:
        if key in ("nominal", "gap") or key.endswith("_worst"):
            info[key] = info[key] / den
    if k is not None:
        info["k"] = k
        info["min_gain"] = {r: v[k] / den for r, v in curves.items()}
        info["strictly_positive"] = {r: v[k] > 0 for r, v in curves.items()}
    return info


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("ledger", type=Path)
    p.add_argument("-k", type=int, help="At most this many late files (per lead for per_lead)")
    args = p.parse_args()
    with args.ledger.open(encoding="utf8", newline="") as f:
        info = example(f, args.k)
    print(json.dumps(info, allow_nan=False, indent=2))
