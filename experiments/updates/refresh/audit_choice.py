"""Check every yearly validation sum, allowed action and training boundary.
Only the standard library is needed. The point at which candidate lines intersect
provides an independent check of the minimax choice.
"""

from datetime import datetime, timedelta
import argparse
import csv
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from acquire import released, load_cells

OUTCOMES = ["Dst", "Kp", "entry", "occupancy"]
FAMILIES = ["linear", "tree", "attention"]
PAIRS = [(48, 24), (72, 48), (72, 24)]


def require(ok, why):
    if not ok:
        raise ValueError(why)


def sha(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def rows(f):
    with f.open(encoding="ascii", newline="") as stream:
        yield from csv.DictReader(stream, strict=True)


def near(x, y):
    require(
        math.isclose(float(x), float(y), abs_tol=1e-11, rel_tol=1e-10), "Policy numeric discrepancy"
    )


def optimum(sums):
    if min(v[0] for v in sums) <= 0:
        return None
    lines = []
    single = []
    for old, d, w in sums:
        lines.append(((d - w) / old, (w - min(d, w)) / old))
        single.append(1 if d < w else 0 if w < d else 0.5)
    points = {0.0, 0.5, 1.0}
    for (a, b), (c, d) in itertools.combinations(lines, 2):
        if a != c:
            joint = (d - b) / (a - c)
            if 0 < joint < 1:
                points.add(joint)

    def cost(p):
        return max(x * p + y for x, y in lines), abs(p - 0.5)

    best = min(points, key=cost)
    return best, cost(best)[0], single, cost(1.0)[0], cost(0.0)[0]


def stamps(year):
    jan = datetime(year, 1, 1)
    v = datetime(year, 1, 4)
    cut = datetime(year, 12, 5)
    arr = {}
    end = datetime(year + 1, 1, 1) if year != 2026 else datetime(2026, 10, 1)
    while v < end:
        release = v + timedelta(hours=4)
        arr[(v - jan).days // 28, int(release < cut)] = release
        v += timedelta(hours=3)
    return arr


def check_censor(year, source, dates):
    class Masked(dict):
        def __getitem__(self, k):
            if k[-2] == 0:
                raise AssertionError("December label opened before freeze")
            return super().__getitem__(k)

    # Drop all non-training years including the current year. Raise on any attempt
    # to open a loss in the late remainder of the previous year.
    guarded = {k: source[k] for k in range(year - 5, year)}
    guarded[year - 1] = Masked(guarded[year - 1])
    info = released(guarded, dates, year)
    return hashlib.sha256(
        json.dumps(info, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


def audit(data, policy, out):
    cells = {}
    end = 0
    for item in rows(data / "cells.csv"):
        y, o, h, c, b, t, n = [
            int(item[k]) for k in ("year", "old", "new", "complete", "block", "early", "n")
        ]
        end = max(end, y)
        loss = [float(item[k]) for k in ("base", "D", "W")]
        cells.setdefault((y, o, h, item["learner"], item["task"]), []).append((c, b, t, n, *loss))
    require(end in (2025, 2026), "Time")
    masks = {y: stamps(y) for y in range(1975, end + 1)}
    expected = {
        (y, o, h, m, c)
        for y, (o, h), m, c in itertools.product(range(1980, end + 1), PAIRS, FAMILIES, (0, 1))
    }
    n = len(expected)
    back = 0
    separately = 0
    shared = {}
    for r in rows(policy / "choices.csv"):
        y, o, h, c = map(int, [r["year"], r["old"], r["new"], r["complete"]])
        key = y, o, h, r["learner"], c
        expected.remove(key)
        cutoff = datetime(y - 1, 12, 5)
        prior = range(y - 5, y)
        last = max(q for yy in prior for q in masks[yy].values() if q < cutoff)
        require(r["through_utc"] == last.isoformat() + "Z", "Latest observation")

        def estimate(which):
            counts = []
            sums = []
            for goal in OUTCOMES:
                trials = [
                    a
                    for j in prior
                    for a in cells[j, o, h, r["learner"], goal]
                    if masks[j][a[1], a[2]] < cutoff and (which is None or a[0] == which)
                ]
                counts.append(sum(t[3] for t in trials))
                sums.append([math.fsum(t[j] for t in trials) for j in (4, 5, 6)])
            require(len(set(counts)) == 1, "Training support mismatch")
            return counts[0], optimum(sums)

        ref = estimate(None)[1]
        size, result = estimate(c)
        require(size == int(r["support"]), "Wrong validation size")
        mode = "none" if result is not None else "pool" if ref is not None else "equal"
        require(mode == r["fallback"], "Incorrect fallback")
        if mode != "none":
            back += 1
        if ref is None:
            require(all(float(r[v]) == 0.5 for v in ["pooled", "state", *OUTCOMES]), "No support")
            continue
        p, regret, single, a, b = result or ref
        for given, correct in zip(
            ["pooled", "state", "A", "B", "regret", *OUTCOMES], [ref[0], p, a, b, regret, *single]
        ):
            near(r[given], correct)
        separately += int(len(set(single)) > 1)
        shared[(y, o, h, r["learner"])] = shared.get((y, o, h, r["learner"]), set()) | {
            float(r["pooled"])
        }
    require(
        not expected and all(len(v) == 1 for v in shared.values()), "Unequal or missing policies"
    )
    src, period = load_cells(data)
    restricted = {str(y): check_censor(y, src, period) for y in range(1980, end + 1)}
    require(restricted == json.loads((policy / "views.json").read_bytes()), "Released features")
    result = dict(
        policy=sha(policy / "policy.json"),
        inputs=sha(data / "cells.csv"),
        decisions=n,
        backoffs=back,
        independent_disagreement=separately,
        masked_folds=len(restricted),
    )
    with out.open("x", encoding="ascii", newline="\n") as f:
        f.write(json.dumps(result, sort_keys=True, indent=2) + "\n")
    print(result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for field in ("data", "policy", "out"):
        p.add_argument(field, type=Path)
    a = p.parse_args()
    audit(a.data, a.policy, a.out)
