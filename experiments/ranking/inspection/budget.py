"""Lower bounds on any joint proof using only one exported inspection view."""

import argparse
from itertools import product
import json
from pathlib import Path


def thresholds(lo, hi):
    result = {}
    if lo < 0:
        result["-"] = max(0, hi + 1)
    if lo <= 0 <= hi:
        result["0"] = hi - lo
    if hi > 0:
        result["+"] = max(0, 1 - lo)
    return result


def prefix(scores, need):
    if need == 0:
        return 0
    for i, v in enumerate(sorted(scores, reverse=True), 1):
        need -= v
        if need <= 0:
            return i
    return len(scores) + 1  # infeasible even with all records


def directions(sums):
    first, second = [n or 1 for n in sums]
    return [(h * second, (32 - h) * first) for h in range(33)]


def characterize(view):
    clock = view["name"].startswith("time_")
    records = [(c - a, d - b, a + c, b + d) for k, a, b, c, d in view["records"] if c > a or d > b]
    box = [
        (f + sum(r[j + 1] for r in view["records"]), f + sum(r[j + 3] for r in view["records"]))
        for j, f in enumerate(view["fixed"])
    ]
    targets = [thresholds(left, h) for left, h in box]
    weights = directions([h - left for left, h in box])
    evidence = {}
    for s, t in product(*targets):
        r = targets[0][s]
        z = targets[1][t]
        a = prefix([x for x, y, d, e in records], r)
        b = prefix([y for x, y, d, e in records], z)
        common = []
        coupled = []
        for p, q in weights:
            required = p * r + q * z
            # Shared costs, allowing each query the maximum gain in
            # both coordinates even with incompatible outcomes.
            common.append(prefix([p * x + q * y for x, y, d, e in records], required))
            if not clock or "0" in (s, t):
                coupled.append(common[-1])
            else:
                # For the binary timing view, each coordinate is either
                # shifted by its signed effect or unchanged. If the two
                # best gains require opposite answers, at most one helps.
                positive = s == t
                gains = [
                    max(p * x, q * y) if x * y and ((d * e > 0) != positive) else p * x + q * y
                    for x, y, d, e in records
                ]
                coupled.append(prefix(gains, required))
        evidence[s + t] = dict(
            first=a,
            second=b,
            marginal=max(a, b),
            shared=max(common),
            shared_h=common.index(max(common)),
            joint=max(coupled),
            joint_h=coupled.index(max(coupled)),
        )
    result = {k: min(v[k] for v in evidence.values()) for k in ("marginal", "shared", "joint")}
    if not (0 <= result["marginal"] <= result["shared"] <= result["joint"] <= len(records)):
        raise ValueError("No jointly feasible sign pair")
    return dict(name=view["name"], active=len(records), **result, by_direction=evidence)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--view", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    a = p.parse_args()
    result = characterize(json.loads(a.view.read_bytes()))
    with a.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(result, f, sort_keys=True, allow_nan=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
