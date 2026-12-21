"""Exact structural check on the stored floating inputs, without solving a linear program."""

from bisect import bisect_left, bisect_right
from itertools import product
from math import lcm
import numpy as np
from cases import check, panels, read, data, sha
from audit_files import save
from choose import arguments, load


def restrictions(d, b, indices):
    """Return strict cuts as integer ratios for x=(y-L)/(U-L).

    The unknown stays in [0,1]. The sentinels -1 and 2 include endpoints.
    Only conditions with nonpositive worst margin need attention.
    """
    lower, upper = (-1, 1), (2, 1)
    for j in indices:
        s = b[j]
        c = d[j]
        if c + abs(s) <= 0:
            return None
        if s > 0:
            if -c * lower[1] > s * lower[0]:
                lower = (-c, s)
        else:
            if (c - s) * upper[1] < (-s) * upper[0]:
                upper = (c - s, -s)
    if lower[0] * upper[1] >= upper[0] * lower[1]:
        return None
    return lower, upper


def intersections(d, b, pairs):
    """Exact rational elimination for two nominated winners."""
    # If a service cannot pass one policy, every pair containing it fails.
    a = [v for k in pairs[0] if (v := restrictions(d, b, k)) is not None]
    if not a:
        return []
    c = [v for k in pairs[1] if (v := restrictions(d, b, k)) is not None]
    intervals = []
    for (lo, hi), (l2, h2) in product(a, c):
        if l2[0] * lo[1] > lo[0] * l2[1]:
            lo = l2
        if h2[0] * hi[1] < hi[0] * h2[1]:
            hi = h2
        if lo[0] * hi[1] < hi[0] * lo[1]:
            intervals.append((lo, hi))
    return intervals


def rational_inputs(x):
    # Each binary64 has a power-of-two denominator. The two factors
    # cancel the exact group weights and measurement denominators.
    denominator = max(
        float(k).as_integer_ratio()[1] for block in (x.p, x.y[np.isfinite(x.y)]) for k in block.flat
    )

    def integer(z):
        n, d = float(z).as_integer_ratio()
        return n * (denominator // d)

    lo, hi = map(integer, x.limits)
    group, count = np.unique(x.g, return_counts=True)
    multiplier = lcm(*map(int, count))
    weight = {k: 10**9 * (multiplier // int(n)) for k, n in zip(group, count)}
    epsilon = multiplier * len(group) * denominator**2
    order = [(rule, i, j) for rule in (0, 1) for i in range(3) for j in range(3) if i != j]
    total = [-epsilon] * 12
    slope = []
    delta = []
    observed = []
    for row, g, y in zip(x.p, x.g, x.y):
        p = [[integer(k) for k in policy] for policy in row]
        v = integer(y) if np.isfinite(y) else None
        observed.append(v)
        increment = []
        change = []
        for q, (rule, i, j) in enumerate(order):
            m, n = p[rule][i], p[rule][j]
            # Independent squared errors at both endpoints and the actual value.
            bottom = ((n - lo) ** 2 - (m - lo) ** 2) * weight[g]
            top = ((n - hi) ** 2 - (m - hi) ** 2) * weight[g]
            real = 0 if v is None else ((n - v) ** 2 - (m - v) ** 2) * weight[g]
            total[q] += real
            increment.append(top - bottom)
            change.append(min(top, bottom) - real)
        slope.append(increment)
        delta.append(change)
    return total, slope, delta, observed, lo, hi


def remaining(total, delta, candidates):
    d = list(total)
    for k in candidates:
        d = [a + b for a, b in zip(d, delta[k])]
    return d


def miss(d):
    # Two inequalities against the rivals for each nominee in each policy.
    return [[tuple(q for q in (j, j + 1) if d[q] <= 0) for j in range(s, s + 6, 2)] for s in (0, 6)]


def exact_score(intervals, lo, hi, sample):
    length = 0.0
    hits = 0
    for (a, b), (c, d) in intervals:
        num = min(c, d) * b - max(a, 0) * d
        length += num / (d * b)
        # Count readings on the open interval using integer comparisons.
        first = lo + ((hi - lo) * a) // b
        last = lo - ((lo - hi) * c // d)
        hits += bisect_left(sample, last) - bisect_right(sample, first)
    return length, hits


def priority(masses, counts, spread, ids, rule):
    ids = list(ids)
    use = list(range(len(masses)))
    if rule == "empirical":
        high = max(counts)
        use = [j for j in use if counts[j] == high]
    best = max(masses[j] for j in use)
    use = [j for j in use if masses[j] >= best - 1.0e-12]
    top = max(spread[ids[j]] for j in use)
    return next(j for j in use if top - spread[ids[j]] <= 1.0e-12 * top)


def examine(x, days, plan, full=False):
    total, b, delta, observed, lo, hi = rational_inputs(x)
    natural = days == 0
    checks = possible = checked_choices = initial = work = 0
    spread = x.inputs()[-1].sum(axis=1)
    next_start = x.t[0]
    starts = range(1) if natural else range(len(x.t))
    for i in starts:
        row = plan[i]
        if natural:
            indices = [j for j, v in enumerate(observed) if v is None]
        else:
            end = np.searchsorted(x.t, x.t[i] + 24 * days)
            indices = range(i, end)
            keep = x.t[i] >= next_start
            check(keep == bool(row[4]), "Nonoverlap start mismatch")
            if keep:
                next_start = x.t[i] + 24 * days
        check(row[1] == len(indices) and row[0] == x.t[i], "Wrong mask")
        d = remaining(total, delta, indices)
        pairs = miss(d)
        already = all(() in p for p in pairs)
        check(already == bool(row[2]), "Wrong initial eligibility")
        if already:
            initial += 1
            continue
        checks += 1
        work += len(indices)
        if full:
            sample = sorted(
                [j for j in observed if j is not None] if natural else observed[:i] + observed[end:]
            )
        any_set = False
        masses, counts = [], []
        for j in indices:
            segments = intersections(d, b[j], pairs)
            any_set |= bool(segments)
            if full:
                length, hits = exact_score(segments, lo, hi, sample)
                check(0 <= length <= 1 + 1e-13 and 0 <= hits <= len(sample), "Invalid exact set")
                masses.append(length)
                counts.append(hits)
        check(any_set == bool(row[3]), "Structural feasibility differs")
        possible += int(any_set)
        if full:
            for q, rule in enumerate(("length", "empirical")):
                check(
                    priority(masses, counts, spread, indices, rule) == row[5 + q],
                    "Different exact selection " + x.key(days) + " " + str(i) + " " + rule,
                )
                checked_choices += 1
    return [initial, checks, possible, work, checked_choices]


def main(a):
    plans = load(a)
    receipt = data(a.out / "score.json")
    check(receipt["seal"] == sha(a.out / "sealed.json"), "Scores refer to other choices")
    for k, v in receipt["outputs"].items():
        check(v == sha(a.out / k), "Changed output " + k)
    rows = {
        (r["panel"], r["phase"], r["spec"], int(r["days"])): r
        for r in read(a.out / "by-phase.csv")
        if r["sample"] == "all"
    }
    natural = {(r["panel"], r["phase"], r["spec"]): r for r in read(a.out / "natural.csv")}
    checked = {"all": np.zeros(5, dtype=np.int64), "real": np.zeros(5, dtype=np.int64)}
    for x in panels(a):
        if x.phase in ("00", "grid"):
            print("Exact structural check", x.panel, x.spec, flush=True)
        key = (x.panel, x.phase, x.spec)
        if np.isnan(x.y).any():
            r = natural.pop(key)
            detail = examine(x, 0, plans.pop(x.key(0)), True)
            check(
                detail[2] == int(r["can_gain_for_some_reading"])
                and detail[0] == int(r["both_before"]),
                "Natural decision differs",
            )
            checked["real"] += detail
        if x.phase == "pooled":
            continue
        for days in (7, 27):
            r = rows.pop((*key, days))
            detail = examine(x.measure(), days, plans.pop(x.key(days)), x.phase == "00")
            check(
                detail[1] == int(r["unresolved"]) and detail[1] - detail[2] == int(r["impossible"]),
                "Window counts differ",
            )
            checked["all"] += detail
    check(not plans and not rows and not natural, "Incomplete review")
    keys = (
        "already",
        "unresolved",
        "potentially_resolvable",
        "unresolved_candidates",
        "exact_priority_checks",
    )
    save(
        a.out / "verified.json",
        dict(
            status="passed",
            computed=sha(a.out / "score.json"),
            structural={k: dict(zip(keys, map(int, v))) for k, v in checked.items()},
        ),
    )
    print("Structural verification passed")


if __name__ == "__main__":
    main(arguments(__doc__))
