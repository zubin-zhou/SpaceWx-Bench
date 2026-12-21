import math
import numpy as np
from outages import runs


def intervals(p, cap):
    # For contiguous Kp supports the damage of a mask is additive across its runs.
    # Make all possible single intervals. Tie break by shorter length, then earlier start.
    assert all(t == tuple(range(t[0], t[-1] + 1)) for t in p.terms)
    assert sum(map(abs, p.terms.values())) < 2**62
    n = p.n
    endcost = np.zeros((cap + 1, n), dtype=np.int64)
    for t, v in p.terms.items():
        if len(t) <= cap:
            endcost[len(t), t[-1]] += v
    endcost = endcost.cumsum(axis=0)
    damage = np.zeros_like(endcost)
    for length in range(1, cap + 1):
        damage[length, length - 1 :] = (
            damage[length - 1, length - 2 : n - 1] + endcost[length, length - 1 :]
            if length > 1
            else endcost[1]
        )
    return damage


def segments(p, cap):
    damage = intervals(p, cap)
    length, end = np.nonzero(damage > 0)
    value = damage[length, end]
    start = end - length + 1
    order = np.argsort(-value, kind="stable")
    return tuple(x[order] for x in (value, start, end, length))


def heuristic(p, data, k, b, balanced, exchange):
    value, start, end, length = data

    def add(prev, room):
        ok = length <= room
        for j in prev:
            ok &= (end < start[j] - 1) | (start > end[j] + 1)
        hits = np.flatnonzero(ok)
        return [hits[0]] if len(hits) else []

    def score(items):
        return sum(int(value[i]) for i in items)

    chosen = []
    for step in range(b):
        room = k - sum(int(length[i]) for i in chosen)
        if room <= 0:
            break
        if balanced:
            room = math.ceil(room / (b - step))
        more = add(chosen, room)
        if not more:
            break
        chosen.extend(more)
    if exchange:
        for _ in range(10):
            best = chosen
            for j in range(len(chosen) + int(len(chosen) < b)):
                fixed = chosen[:j] + chosen[j + 1 :]
                other = fixed + add(fixed, k - sum(int(length[i]) for i in fixed))
                if score(other) > score(best):
                    best = other
            if score(best) <= score(chosen):
                break
            chosen = best
    lost = sorted(i for j in chosen for i in range(int(start[j]), int(end[j]) + 1))
    assert len(lost) <= k and runs(lost) <= b and p.value(lost) == p.gain - score(chosen)
    return p.value(lost), lost
