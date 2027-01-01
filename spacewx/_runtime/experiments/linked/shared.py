"""Signed changes under missing reports. Positive gain means lower loss.

Use integer arithmetic. Each coefficient is a change in damage, after
aggregating ALL uses of that exact set of report IDs. A budget is an upper
limit on distinct missing reports. See METHOD.md for the derivation.
"""
from collections import defaultdict
from dataclasses import dataclass
from math import lcm

import numpy as np


def need(test, reason):
    if not test:
        raise ValueError(reason)


def ids(indices, n):
    seq = tuple(indices)
    need(len(set(seq)) == len(seq) and
         all(type(i) is int and 0 <= i < n for i in seq), "invalid or duplicate report")
    return tuple(sorted(seq))


@dataclass
class Problem:
    reports: tuple
    gain: int
    terms: dict

    def __post_init__(self):
        need(type(self.gain) is int and len(self.reports) == len(set(self.reports))
             and all(type(i) is str and i for i in self.reports), "roster or scale")
        cleaned = defaultdict(int)
        for term, value in self.terms.items():
            need(term and type(value) is int, "invalid coefficient")
            cleaned[ids(term, self.n)] += value
        self.terms = {s: cleaned[s] for s in sorted(cleaned) if cleaned[s]}

    @property
    def n(self):
        return len(self.reports)

    @property
    def width(self):
        return max((t[-1]-t[0] for t in self.terms), default=0)

    def value(self, lost):
        gone = set(ids(lost, self.n))
        return self.gain-sum(c for t, c in self.terms.items() if gone.issuperset(t))

    def singles(self):
        return [self.terms.get((i,), 0) for i in range(self.n)]

    def approximation(self, k):
        lost = best(self.singles(), k)
        return self.gain-sum(self.terms[(i,)] for i in lost), lost

    def reverse(self):
        return Problem(self.reports[::-1], self.gain,
                       {tuple(self.n-1-i for i in t): c for t, c in self.terms.items()})


def best(cost, k):
    need(type(k) is int and 0 <= k <= len(cost), "budget")
    return tuple(sorted(sorted((i for i, v in enumerate(cost) if v > 0),
                               key=lambda i: (-cost[i], i))[:k]))


def combine(problems, weights):
    need(len(problems) == len(weights) and len(weights) and
         all(type(v) is int and v >= 0 for v in weights) and sum(weights), "weights")
    g, d = 0, defaultdict(int)
    reports = problems[0].reports
    for p, w in zip(problems, weights):
        need(p.reports == reports, "different report universes")
        g += p.gain*w
        for t, c in p.terms.items():
            d[t] += c*w
    return Problem(reports, g, d)


def chain(reports, uses):
    """A use is (ordered eligible IDs, gain at each option, terminal gain).
    The last gain applies if all options fail. Accept report indices only.
    """
    d, g = defaultdict(int), 0
    for order, gains, terminal in uses:
        order, gains = tuple(order), tuple(gains)
        ids(order, len(reports))
        need(len(order) == len(gains) and all(type(v) is int for v in gains+(terminal,)),
             "gain series")
        g += gains[0] if gains else terminal
        for j, (a, b) in enumerate(zip(gains, gains[1:]+(terminal,))):
            d[tuple(sorted(order[:j+1]))] += a-b
    return Problem(reports, g, d)


def solve(p, budgets, trace=True, max_bytes=800_000_000):
    """Worst gains and witnesses for several caps, in one pass per problem.

    An optional unbudgeted pass covers a cap of n. No consecutive-ID
    assumption. A sparse long-range interaction may still exceed the size
    guard. Permute IDs jointly across all rows or supply a smaller problem.
    """
    caps = sorted(set(budgets))
    need(caps and all(type(k) is int and 0 <= k <= p.n for k in caps), "budget")
    out = {}
    if not p.width:
        order = best(p.singles(), p.n)
        rank = sorted(order, key=lambda i: (-p.terms[(i,)], i))
        for k in caps:
            sel = tuple(sorted(rank[:k]))
            out[k] = (p.gain-sum(p.terms[(i,)] for i in sel), sel if trace else ())
        return out
    w = p.width
    need(w <= 16, "dependency span exceeds 16")
    states = 1 << w
    bound = sum(abs(v) for v in p.terms.values())
    need(bound < 1 << 60, "scale too large")
    typ, floor = (np.int32, -(1 << 30)) if bound < 1 << 29 else (np.int64, -(1 << 61))
    inside = [k for k in caps if k < p.n]
    cols = max(inside, default=0)+1
    extra = 0
    if w > 8:
        patterns = {sum(1 << (t[-1]-1-j) for j in t[:-1]) for t in p.terms}
        extra = len(patterns)+24
    need(states*(p.n*np.dtype(typ).itemsize + cols*(48 + p.n*int(trace)) + extra) <= max_bytes,
         "memory guard")
    # Bit 0 is the previous file. Terms ending at i activate only when i is lost.
    delta = np.zeros((p.n, states), typ)
    filters = {0: slice(None)}
    for term, coef in p.terms.items():
        i = term[-1]
        mask = sum(1 << (i-1-j) for j in term[:-1])
        if mask not in filters:
            filters[mask] = (np.arange(states) & mask) == mask
        delta[i, filters[mask]] += coef

    def run(keys, unlimited):
        width = 1 if unlimited else max(keys)+1
        f = np.full((states, width), floor, typ)
        f[0] = 0
        temp = np.empty_like(f)
        track = np.empty((p.n, states, width), bool) if trace else None
        half = states//2
        take = slice(None) if unlimited else slice(1, None)
        old = slice(None) if unlimited else slice(None, -1)
        for i, row in enumerate(delta):
            np.maximum(f[:half], f[half:], out=temp[::2])
            if trace:
                track[i, ::2] = f[half:] > f[:half]
            if not unlimited:
                temp[1::2, 0] = floor
                if trace:
                    track[i, 1::2, 0] = False
            gone = f[:, old]+row[:, None]
            np.maximum(gone[:half], gone[half:], out=temp[1::2, take])
            if trace:
                track[i, 1::2, take] = gone[half:] > gone[:half]
            f, temp = temp, f
        for k in keys:
            b = 0 if unlimited else k
            state = int(f[:, b].argmax())
            val = p.gain-int(f[state, b])
            lost = []
            if trace:
                for i in range(p.n-1, -1, -1):
                    parent = (state >> 1)+int(track[i, state, b])*half
                    if state & 1:
                        lost.append(i)
                        if not unlimited:
                            b -= 1
                    state = parent
                need(state == 0 and b >= 0 and len(lost) <= k
                     and p.value(lost) == val, "witness does not replay")
            out[k] = val, tuple(reversed(lost))
    if inside:
        run(inside, False)
    if p.n in caps:
        run([p.n], True)
    need(all(out[i][0] >= out[j][0] for i, j in zip(caps, caps[1:])), "monotonicity")
    return out


def charges(p, k, tighten=False):
    """Return scaled report loads whose sum over any feasible mask bounds damage.

    A positive joint charge can be distributed in ANY nonnegative shares.
    The optional refinement cancels a negative subset against its positive
    supersets before distributing, then balances loads with integer units.
    """
    need(type(k) is int and 0 <= k <= p.n, "budget")
    selected = {t: c for t, c in p.terms.items() if len(t) <= k}
    orders = {len(t) for t in selected if len(t) > 1}
    need(max(orders, default=1) <= 18, "charge order")
    scale = lcm(*orders)
    if tighten:
        from itertools import combinations
        # For A subset B, 1_B - 1_A <= 0. Removing the pair increases
        # the upper envelope pointwise, but can tighten the linear bound.
        for t in sorted(selected, key=lambda t: (-len(t), t)):
            if selected[t] <= 0 or len(t) < 2:
                continue
            for size in range(len(t)-1, 0, -1):
                if not selected[t]:
                    break
                for sub in combinations(t, size):
                    if selected.get(sub, 0) < 0:
                        z = min(-selected[sub], selected[t])
                        selected[sub] += z
                        selected[t] -= z
                        if not selected[t]:
                            break
    load = [scale*selected.get((i,), 0) for i in range(p.n)]
    for t, val in selected.items():
        if len(t) == 1 or val <= 0:
            continue
        if not tighten:
            for i in t:
                load[i] += val*(scale//len(t))
        else:
            amount = val*scale
            order = sorted(t, key=lambda i: (load[i], i))
            for j in range(1, len(order)+1):
                if j == len(order) or amount <= j*(load[order[j]]-load[order[0]]):
                    q, r = divmod(amount, j)
                    for a, i in enumerate(order[:j]):
                        load[i] += q+int(a < r)
                    break
                rise = load[order[j]]-load[order[0]]
                for i in order[:j]:
                    load[i] += rise
                amount -= j*rise
    return load, scale


def charge(p, k, tighten=False):
    load, scale = charges(p, k, tighten)
    mask = best(load, k)
    return sum(load[i] for i in mask)//scale, mask


def screen(p, k, refine=True):
    """Return [guaranteed low, attainable high], witness, method.

    For a strict test min_gain > h: pass if low > h, fail if high <= h.
    Use exact optimization otherwise. No sample probability is implied.
    """
    need(type(k) is int and 0 <= k <= p.n, "budget")
    if not k:
        return p.gain, p.gain, (), 'zero'
    approx, mask = p.approximation(k)
    if not any(2 <= len(s) <= k for s in p.terms):
        return approx, approx, mask, 'linear'
    hi, ix = min((p.gain, ()), (p.value(mask), mask))
    damage, sel = charge(p, k)
    hi, ix = min((hi, ix), (p.value(sel), sel))
    if refine:
        other, tmp = charge(p, k, True)
        damage = min(damage, other)
        hi, ix = min((hi, ix), (p.value(tmp), tmp))
    low = p.gain-damage
    need(low <= hi, 'certificate')
    return low, hi, ix, 'balanced' if refine else 'uniform'
