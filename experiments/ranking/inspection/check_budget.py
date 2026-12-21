"""Verify all lower bound inequalities and adaptive choices independently.

This grader works from the separate numerical forecast panels. It directly
enumerates the possible two-coordinate contributions for each timed record.
"""

import argparse
from bisect import bisect_left
from collections import Counter
from itertools import accumulate, product
from pathlib import Path
import json
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from audit import bounds, check, check_box, digest, h, index, orders, read
from reconstruct import require, rebuild

DESIGN = "a7d79f0641dfbe75090c0e1ce47dada4aa8306c2e0539034b1d8791a7ac68c2f"


def optimistic(start, lo, hi, effects, active):
    widths = {k: [hi[k][j] - lo[k][j] for j in (0, 1)] for k in active}
    w = [sum(x[j] for x in widths.values()) for j in (0, 1)]

    def targets(i):
        minima = start[i]
        maxima = start[i + 2]
        out = {}
        for s, possible, r in (
            ("-", minima < 0, maxima + 1),
            ("0", minima <= 0 <= maxima, w[i]),
            ("+", maxima > 0, 1 - minima),
        ):
            if possible:
                out[s] = max(r, 0)
        return out

    def count(points, n):
        sums = list(accumulate(sorted(points, reverse=True), initial=0))
        return bisect_left(sums, n)

    def gains(k, sign, answer):
        out = []
        for j, s in enumerate(sign):
            a, b = lo[k][j], hi[k][j]
            change = {"-": b - answer[j], "+": answer[j] - a, "0": b - a}
            out.append(change[s])
        return out

    verified = {}
    first = targets(0)
    second = targets(1)
    for s, t in product(first, second):
        joint = []
        shared = []
        sign = s + t
        u, v = first[s], second[t]
        potentials = None
        if effects is not None:
            potentials = [(gains(k, sign, [0, 0]), gains(k, sign, effects[k])) for k in active]
        for weight in range(33):
            a = (w[1] or 1) * weight
            b = (w[0] or 1) * (32 - weight)
            goal = a * u + b * v
            size = count((a * x + b * y for x, y in widths.values()), goal)
            shared.append(size)
            if potentials is None:
                joint.append(size)
            else:
                best = (max(a * x + b * y, a * r + b * z) for (x, y), (r, z) in potentials)
                joint.append(count(best, goal))
        verified[sign] = dict(
            first=shared[-1],
            second=shared[0],
            marginal=max(shared[0], shared[-1]),
            shared=max(shared),
            shared_h=shared.index(max(shared)),
            joint=max(joint),
            joint_h=joint.index(max(joint)),
        )
    return verified


def replay(base, lo, hi, truth, queries, ranked):
    box = bounds(base, lo, hi, truth, set())
    old = None
    left = set(ranked["calendar"])
    singles = [iter(sorted(left, key=lambda k: (lo[k][j] - hi[k][j], k))) for j in (0, 1)]
    balanced = iter(ranked["normalized"])
    for k in queries:
        unresolved = [i for i in (0, 1) if box[i] != box[i + 2] and box[i] <= 0 <= box[i + 2]]
        require(unresolved and k in left, "Excess query")
        stream = balanced if len(unresolved) == 2 else singles[unresolved[0]]
        require(k == next(x for x in stream if x in left), ("Adaptive choice", k))
        left.remove(k)
        old = box[:]
        for j in (0, 1):
            box[j] += truth[k][j] - lo[k][j]
            box[j + 2] += truth[k][j] - hi[k][j]
    require(all(box[i] > 0 or box[i + 2] < 0 or box[i] == box[i + 2] for i in (0, 1)), "No proof")
    require(box == bounds(base, lo, hi, truth, set(queries)), "Final endpoints")
    return old, box


def verify(frozen, result, primary):
    b = read(frozen)
    info = read(result / "report.json")
    need_files = {k: h(result / k) for k in ("adaptive.json", "budgets.csv")}
    require(b["protocol"] == h(HERE / "budgets.md") == info["protocol"] == DESIGN, "Budget plan")
    require(info["bounds"] == h(frozen) and info["sha256"] == need_files, "Hash mismatch")
    routes = read(result / "adaptive.json")
    rows = index(result / "budgets.csv", "name")
    panels = index(primary / "panels.csv", "name")
    fixed = index(primary / "orders.csv", "name rule")
    require(
        len(routes) == len(rows) == info["cases"] == len(b["results"]) == len(panels) == 60,
        "Coverage",
    )
    totals = Counter()
    for entry in b["results"]:
        name = entry["name"]
        row = rows.pop((name,))
        base, den, metrics, lo, hi, truth, metadata = rebuild(name)
        public = dict(
            name=name,
            metrics=metrics,
            denominators=den,
            fixed=base,
            records=[[k, *lo[k], *hi[k]] for k in sorted(lo)],
        )
        require(digest(public) == entry["view"], "Different view")
        start = bounds(base, lo, hi, truth, set())
        ranked = orders(lo, hi)
        active = ranked["calendar"]
        require(len(active) == entry["active"], "Active union")
        valid = optimistic(start, lo, hi, metadata[0] if metadata else None, active)
        require(valid == entry["by_direction"], ("Bounds", name))
        vector = {q: min(v[q] for v in valid.values()) for q in ("marginal", "shared", "joint")}
        require(all(entry[q] == v for q, v in vector.items()), "Min across signs")
        floor = vector["joint"]
        seq = routes[name]
        before, after = replay(base, lo, hi, truth, seq, ranked)
        check(
            row,
            active=len(active),
            **vector,
            adaptive=len(seq),
            fifth_excluded=int(floor > len(active) // 5),
            queries=digest(seq),
        )
        check_box(row, "before", before)
        check_box(row, "end", after)
        optimum = int(panels[(name,)]["joint_min"])
        require(vector["marginal"] <= vector["shared"] <= floor <= optimum <= len(seq), "Order")
        baseline = int(fixed[name, "normalized"]["joint"])
        totals["shared_improved"] += int(vector["shared"] > vector["marginal"])
        totals["coupled_improved"] += int(floor > vector["shared"])
        totals["fifth_excluded"] += int(5 * floor > len(active))
        totals[
            "adaptive_"
            + ("fewer" if len(seq) < baseline else "more" if len(seq) > baseline else "same")
        ] += 1
        totals["sign_pairs"] += len(valid)
        totals["readings"] += len(seq)
    return dict(
        status="passed",
        protocol=DESIGN,
        prior=h(primary / "report.json"),
        sealed=h(frozen),
        followup=h(result / "report.json"),
        summary=totals,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for opt in ("bounds", "results", "primary", "out"):
        p.add_argument("--" + opt, type=Path, required=True)
    args = p.parse_args()
    report = verify(args.bounds, args.results, args.primary)
    with args.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write("\n")
    print(report["status"], report["summary"], h(args.out))
