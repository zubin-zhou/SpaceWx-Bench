"""Independent sharp lower bound for the number of necessary inspections.

Test whether k revealed records could move each relevant interval endpoint
far enough. This verifier maximizes nonnegative linear combinations of the
two *gains*, branches when the linear bound is inconclusive, and uses exact
integers throughout. It does not use the complement Pareto program.
"""

from collections import defaultdict
from functools import lru_cache
from itertools import accumulate
from math import gcd


def discrete(usable, k, first, second, p, q, slack, counts):
    """Enumerate attainable counts within groups of equal first gain."""
    counts["integer"] += 1
    # At fixed k the loss relative to the best weighted sum is exactly
    # the sum of distances to the pivot weight over all changed records.
    scores = [(p * x + q * y, x, y) for x, y, _ in usable]
    pivot = sorted(scores, reverse=True)[k - 1][0]
    groups = defaultdict(list)
    for z, x, y in scores:
        if z > pivot + slack:
            k -= 1
            first -= x
            second -= y
        elif z >= pivot - slack:
            groups[x].append(y)
    # For a group contributing m queries, the highest m second gains
    # suffice. Test every relevant m. Bounds on each suffix ignore the
    # other coordinate, so they can reject but cannot certify a pair.
    gains = sorted(groups, reverse=True)
    pref = [list(accumulate(sorted(groups[x], reverse=True), initial=0)) for x in gains]
    lo = {}
    hi = {}
    a = []
    b = []
    for i in reversed(range(len(gains))):
        x = gains[i]
        a = ([x] * len(groups[x]) + a)[:k]
        b = sorted(b + groups[x], reverse=True)[:k]
        lo[i] = list(accumulate(a, initial=0))
        hi[i] = list(accumulate(b, initial=0))

    @lru_cache(None)
    def feasible(i, left, r, t):
        counts["branches"] += 1
        if r <= 0 and t <= 0:
            return True
        if left <= 0 or i == len(gains):
            return False
        m = min(len(lo[i]) - 1, left)
        if lo[i][m] < r or hi[i][m] < t:
            return False
        if r <= 0 or t <= 0:
            return True
        for j in range(min(left, len(pref[i]) - 1), -1, -1):
            if feasible(i + 1, left - j, max(0, r - j * gains[i]), max(0, t - pref[i][j])):
                return True
        return False

    result = feasible(0, k, first, second)
    feasible.cache_clear()
    return result


def decide(pairs, k, first, second, counts):
    counts["nodes"] += 1
    if max(first, second) <= 0:
        return True
    if k <= 0:
        return False
    usable = [r for r in pairs if r[0] or r[1]]
    if not usable:
        return False
    if k >= len(usable):
        return sum(z[0] for z in usable) >= first and sum(z[1] for z in usable) >= second
    top = sorted(usable, reverse=True)[:k]
    right = sorted(usable, key=lambda x: (x[1], x[0]), reverse=True)[:k]

    def totals(group):
        return sum(a for a, b, i in group), sum(b for a, b, i in group)

    a, b = totals(top)
    u, v = totals(right)
    if a < first or v < second:
        return False
    if b >= second or u >= first:
        return True
    # top is deficient on goal two and right on goal one. Look for a
    # better supported point or a separating weighted inequality.
    while True:
        p = v - b
        q = a - u
        counts["bounds"] += 1
        chosen = sorted(usable, key=lambda t: p * t[0] + q * t[1], reverse=True)[:k]
        x, y = totals(chosen)
        if p * x + q * y < p * first + q * second:
            return False
        if x >= first and y >= second:
            return True
        if p * x + q * y == p * a + q * b:
            return discrete(
                usable, k, first, second, p, q, p * x + q * y - p * first - q * second, counts
            )
        if x < first:
            if y < second:
                return False
            right = chosen
            u, v = x, y
        else:
            top = chosen
            a, b = x, y


def requirements(base, low, high, truth):
    # One key can reveal both contributions, under the same answer.
    bundle = []
    target = []
    for j in (0, 1):
        known = base[j] + sum(r[j] for r in truth.values())
        if known > 0:
            gain = {k: truth[k][j] - low[k][j] for k in low}
            need = 1 - base[j] - sum(r[j] for r in low.values())
        elif known < 0:
            gain = {k: high[k][j] - truth[k][j] for k in low}
            need = 1 + base[j] + sum(r[j] for r in high.values())
        else:
            gain = {k: high[k][j] - low[k][j] for k in low}
            need = sum(gain.values())
        if any(z < 0 for z in gain.values()):
            raise ValueError("Invalid endpoint")
        scale = gcd(*gain.values()) or 1
        target.append(max(0, (need + scale - 1) // scale))
        bundle.append({k: v // scale for k, v in gain.items()})
    items = [(bundle[0][k], bundle[1][k], k) for k in sorted(low)]
    return items, target


def rule_out(items, needs, claimed, counts):
    for j in (0, 1):
        left = needs[j]
        n = 0
        for x in sorted((t[j] for t in items), reverse=True):
            if left <= 0:
                break
            left -= x
            n += 1
        if left > 0 or n != claimed[j]:
            raise ValueError("Marginal minimum")
    k = claimed[2]
    if k < max(claimed[:2]):
        raise ValueError("Impossible joint claim")
    if k and decide(items, k - 1, *needs, counts):
        raise ValueError("A shorter joint proof exists")
    # This also checks attainability if no separate witness is given.
    if not decide(items, k, *needs, counts):
        raise ValueError("Joint cost cannot be achieved")
