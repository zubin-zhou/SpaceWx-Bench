"""Reproduce the matched warning comparison offline. Python 3.11, NumPy 2.2.6 only for --solve."""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DATA = HERE / "coverage"
YEARS = ("2025", "2026")


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def rows(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def case():
    storms = {(r["model"], r["onset"]): r for r in rows(HERE / "storms.csv")}
    records = rows(DATA / "episodes.csv")
    require(len(records) == len({r["onset"] for r in records}) == 104, "Check event calendar")
    counts = defaultdict(Counter)
    for r in records:
        pair = [storms[m, r["onset"]] for m in ("bulletin", "history")]
        a, b = (int(x["timely_bins"]) for x in pair)
        duration = int(pair[0]["length_bins"]) * 3
        require(all(int(x["length_bins"]) * 3 == duration and
                    (int(x["notice_h"]) >= 12) == (int(x["timely_bins"]) > 0)
                    for x in pair), r["onset"])
        tags = ["All", "3-9 h" if duration <= 9 else "12+ h"]
        if int(r["peak_thirds"]) >= 21:
            tags.append("Kp >= 7")
        if not r["onset"].startswith("2025-06-02T06"):
            tags.append("Without June 2")
        for tag in tags:
            counts[tag].update(n=1, left=a, right=b, B=int(a > 0), H=int(b > 0),
                               gained=int(a == 0 < b), lost=int(b == 0 < a))
    print("Matched proxy replay | Bulletin -> History | 127 validation negatives each")
    print("Events          Total   Timely bins   Covered    Gained   Lost")
    for k in ("All", "3-9 h", "12+ h", "Kp >= 7", "Without June 2"):
        c = counts[k]
        print(f"{k:15} {c['n']:5}   {c['left']:3} -> {c['right']:2}     "
              f"{c['B']:2} -> {c['H']:2}    {c['gained']:3}     {c['lost']:2}")
    require([counts["All"][k] for k in ("left", "right", "B", "H", "gained", "lost")] ==
            [64, 56, 29, 30, 7, 6], "Unexpected matched scores")
    rules = rows(HERE / "policies.csv")
    def totals(product, policy):
        output = []
        for model in ("B", "R"):
            selected = [x for x in rules if x["model"] == product + "_" + model
                        and x["policy"] == policy and x["cap"] == "5" and x["year"] in YEARS]
            require(sorted(x["year"] for x in selected) == list(YEARS), "Missing policy year")
            output.append(tuple(sum(int(x[k]) for x in selected) for k in ("hits", "false_h", "actual48")))
        return output
    main, strict, omni = totals("Q", "equal"), totals("Q", "legacy"), totals("A", "equal")
    require(main == [(29, 1077, 14), (30, 894, 12)], "Check threshold mapping")
    print("At least 12 h before onset. Repeats", counts["All"]["left"] - main[0][0],
          "->", counts["All"]["right"] - main[1][0])
    print(f"False hours {main[0][1]} -> {main[1][1]}. With 48 h notice {main[0][2]} -> {main[1][2]}.")
    groups = {x["group_start"]: (int(x["group_b"]) > 0, int(x["group_h"]) > 0) for x in records}
    require(len(groups) == 59, "Missing consolidated event")
    print("24 h separation |", sum(v[0] for v in groups.values()), "->",
          sum(v[1] for v in groups.values()), "of", len(groups))
    print(f"Other rules | strict ceiling on proxy {strict[0][0]} -> {strict[1][0]}. "
          f"Matched retrospective OMNI {omni[0][0]} -> {omni[1][0]}.")
    print("The separate custom-model tutorial uses its own fallback and thresholds.")


def daily(year):
    records = rows(HERE / "daily.csv")
    def select(name):
        return {r["date"]: r for r in records if r["model"] == name and r["date"].startswith(year)}
    b, h = select("bulletin"), select("history")
    require(set(h) == set(b), "Services must share a calendar")
    def delta(d, key):
        return int(h[d][key]) - int(b[d][key])
    return {d: (delta(d, "hits"), delta(d, "false_h")) for d in sorted(b)}


def solve(year, length, metric):
    """Independent array implementation of the two-run minimum, using the same lost files for both services."""
    import numpy as np
    calendar = daily(year)
    n = len(calendar)
    rng = np.random.default_rng(20261218 + length + 100 * n)
    starts = rng.integers(n, size=(999, (n + length - 1) // length))
    sample = ((starts[:, :, None] + np.arange(length)) % n).reshape(999, -1)[:, :n]
    weights = np.vstack([np.ones(n, dtype="i4")] + [np.bincount(i, minlength=n) for i in sample])
    index = {d: i for i, d in enumerate(calendar)}
    credit = 48 if metric == "U" else 1
    given = weights @ np.array([credit * h - (f if metric == "U" else 0)
                                for h, f in calendar.values()])
    spec = json.loads((DATA / f"score{year}.json").read_text())
    N = spec["files"]
    cap = N // 20
    changes = defaultdict(list)
    gap = set(spec["gaps"])
    # A unit table gives changes from the intact margin. Charge it when the last file is decided.
    # Width[i] is the number of earlier loss bits still needed when deciding file i.
    width = np.ones(N + 1, dtype=int)
    for field, multiplier in (("hits", credit), ("hours", int(metric == "U"))):
        if not multiplier:
            continue
        for stamp, keys, table in spec[field]:
            require(table[0] == 0 and len(table) == 1 << len(keys), "Invalid response")
            end = keys[-1]
            for i in range(keys[0] + 1, end + 1):
                width[i] = max(width[i], i - keys[0])
            changes[end].append((index[stamp[:10]], keys, np.array(table) * multiplier))
    # Concatenate both signs so the same minimizer also returns the maximum.
    w = np.concatenate([weights.T, -weights.T], axis=1).astype("i4")
    K = cap + 1
    # suffix[r, z, k] has r runs already started, past loss mask z and k losses left.
    # Before the first run the only possible mask is zero, with the full budget.
    suffix = np.zeros((2, 2, K, w.shape[1]), dtype="i4")
    first = np.zeros(w.shape[1], dtype="i4")
    for i in range(N - 1, -1, -1):
        size = 1 << width[i]
        new = np.zeros((2, size, K, w.shape[1]), dtype="i4")
        for z in range(size):
            keep = (z * 2) % suffix.shape[1]
            skip, lose = 0, 0
            for d, ids, delta in changes[i]:
                mask = sum(((z >> (i - j - 1)) & 1) << jx for jx, j in enumerate(ids[:-1]))
                skip = skip + int(delta[mask]) * w[d]
                lose = lose + int(delta[mask + len(delta) // 2]) * w[d]
            if z == 0:
                first = np.minimum(first + skip, suffix[0, keep + 1, cap - 1] + lose)
            new[:, z] = suffix[:, keep] + skip
            start = int(i in gap or z % 2 == 0)
            take = suffix[start:, keep + 1, :-1] + lose
            np.minimum(new[:2-start, z, 1:], take, out=new[:2-start, z, 1:])
        suffix = new
    return np.column_stack([given, given + first[:1000], given - first[1000:]])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--solve", action="store_true", help="Recompute paired outage bounds from local response tables")
    p.add_argument("--block", choices=[27, 7, 54], type=int, default=27, help="Days per circular block")
    args = p.parse_args()
    case()
    draws = rows(DATA / "bounds.csv")
    for key, name in [("H", "Coverage"), ("U", "U48")]:
        pooled = []
        for yr in YEARS:
            yr_rows = [x for x in draws if x["year"] == yr and x["obj"] == key
                       and int(x["block"]) in (0, args.block)]
            require([int(x["draw"]) for x in yr_rows] == list(range(1000)), "Draw IDs do not match")
            values = [[int(x[j]) for j in ("intact", "low", "high")] for x in yr_rows]
            require(all(lo <= x <= hi for x, lo, hi in values), "Invalid interval")
            if args.solve:
                print(f"Solving {yr} {name} ...", flush=True)
                require(solve(yr, args.block, key).tolist() == values, "Recomputed extrema differ")
            pooled.append(values)
        results = [tuple(x+y for x, y in zip(a, b)) for a, b in zip(*pooled)]
        v, lo, hi = results[0]
        print(f"{name} | observed dates {v:+} with shared-loss range [{lo:+}, {hi:+}]")
        a = sum(x > 0 for x, _, _ in results[1:])
        b = sum(l > 0 for _, l, _ in results[1:])
        c = sum(l == 0 for _, l, _ in results[1:])
        print(f"{args.block}-day blocks | positive {a}/999 intact, {b}/999 for every allowed outage")
        print(f"Lower bound positive / zero / negative = {b} / {c} / {999-b-c}")
    print("Recomputed all annual extrema." if args.solve else "Summarized stored extrema. Use --solve with NumPy to recompute them.")
    print("These counts measure sensitivity to date weights. They do not estimate outage probabilities.")


if __name__ == "__main__":
    import sys
    if "--annual" not in sys.argv:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        import wxbench
        sys.exit(wxbench.main(["coverage", *sys.argv[1:]]))
    sys.argv.remove("--annual")
    print("Annual-update sensitivity analysis")
    main()
