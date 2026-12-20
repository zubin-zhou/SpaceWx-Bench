"""Recompute both endpoints for each paired calendar draw under nested run budgets."""

import argparse
import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

root = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(root / "analysis/decisions"))
from coverage import DATA, daily, rows


def solve(year, metric, runs):
    calendar = daily(year)
    n = len(calendar)
    rng = np.random.default_rng(20261218 + 27 + 100 * n)
    starts = rng.integers(n, size=(999, (n + 26) // 27))
    sample = ((starts[:, :, None] + np.arange(27)) % n).reshape(999, -1)[:, :n]
    weights = np.vstack([np.ones(n, dtype="i4")] + [np.bincount(i, minlength=n) for i in sample])
    index = {d: i for i, d in enumerate(calendar)}
    U = metric == "U"
    given = weights @ np.array([48 * h - f if U else h for h, f in calendar.values()])
    spec = json.loads((DATA / f"score{year}.json").read_text())
    N = spec["files"]
    cap = N // 20
    changes = defaultdict(list)
    gap = set(spec["gaps"])
    width = np.ones(N + 1, dtype=int)
    for field, multiplier in (("hits", 48 if U else 1), ("hours", int(U))):
        if not multiplier:
            continue
        for stamp, keys, table in spec[field]:
            assert table[0] == 0 and len(table) == 1 << len(keys)
            end = keys[-1]
            for i in range(keys[0] + 1, end + 1):
                width[i] = max(width[i], i - keys[0])
            changes[end].append((index[stamp[:10]], keys, np.array(table) * multiplier))
    w = np.concatenate([weights.T, -weights.T], axis=1).astype("i4")
    # Index r counts runs left. Without a run limit the resource dimension collapses.
    R = runs + 1
    suffix = np.zeros((R, 2, cap + 1, w.shape[1]), dtype="i4")
    for i in range(N - 1, -1, -1):
        size = 1 << width[i]
        new = np.empty((R, size, cap + 1, w.shape[1]), dtype="i4")
        for z in range(size):
            keep = (z * 2) % suffix.shape[1]
            skip, lose = 0, 0
            for d, ids, delta in changes[i]:
                mask = sum(((z >> (i - j - 1)) & 1) << jx for jx, j in enumerate(ids[:-1]))
                skip = skip + int(delta[mask]) * w[d]
                lose = lose + int(delta[mask + len(delta) // 2]) * w[d]
            new[:, z] = suffix[:, keep] + skip
            start = int(bool(runs) and (i in gap or z % 2 == 0))
            take = suffix[: R - start, keep + 1, :-1] + lose
            np.minimum(new[start:, z, 1:], take, out=new[start:, z, 1:])
        suffix = new
    best = suffix[-1, 0, cap]
    return np.column_stack([given, given + best[:1000], given - best[1000:]])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="New summary CSV path")
    args = p.parse_args()
    if args.out.exists() or not __debug__:
        sys.exit("Choose a new output and run without -O")
    records = rows(DATA / "bounds.csv")
    summary = []
    for key in ["H", "U"]:
        prev = {}
        for r in [2, 4, 0]:
            vals = {yr: solve(yr, key, r) for yr in ["2025", "2026"]}
            vals["pooled"] = sum(vals.values())
            for yr, x in vals.items():
                if r == 2 and yr != "pooled":
                    v = [
                        [int(row[k]) for k in ["intact", "low", "high"]]
                        for row in records
                        if row["year"] == yr and row["obj"] == key and int(row["block"]) in [0, 27]
                    ]
                    np.testing.assert_array_equal(x, v)
                if yr in prev:
                    assert (
                        (x[:, 1] <= prev[yr][:, 1]).all()
                        and (x[:, 2] >= prev[yr][:, 2]).all()
                        and (x[:, 0] == prev[yr][:, 0]).all()
                    )
                prev[yr] = x
                a = x[1:, 1]
                lo, m, hi = np.quantile(a, [0.025, 0.5, 0.975], method="inverted_cdf")
                line = {
                    "year": yr,
                    "metric": key,
                    "runs": r or "free",
                    "intact": x[0, 0],
                    "low": x[0, 1],
                    "high": x[0, 2],
                    "positive": (a > 0).sum(),
                    "tie": (a == 0).sum(),
                    "negative": (a < 0).sum(),
                    "q025": lo,
                    "median": m,
                    "q975": hi,
                }
                summary.append(line)
                if yr == "pooled":
                    print(
                        f"{key}, runs={r or 'free'}: [{x[0, 1]}, {x[0, 2]}], strictly ahead in {(a > 0).sum()}/999",
                        flush=True,
                    )
    with args.out.open("x", newline="", encoding="utf8") as f:
        wr = csv.DictWriter(f, list(summary[0]))
        wr.writeheader()
        wr.writerows(summary)
