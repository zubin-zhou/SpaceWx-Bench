"""Compare certified bounds. Work in exact integer ticks through replay."""

import math
from collections import Counter
from itertools import combinations
from tasks import np, need, Problem, curve, contrast


def compile_scores(t, units):
    terms = [Counter() for n in t.names]
    gains = [0] * len(t.names)
    for u in units:
        z = u.v.copy()
        for i in range(len(u.keys)):
            a = z.reshape(-1, 2, 1 << i, len(t.names))
            a[:, 1] -= a[:, 0]
        for j, v in enumerate(z[0]):
            gains[j] += int(v)
        for m in range(1, len(z)):
            key = tuple(k for i, k in enumerate(u.keys) if m >> i & 1)
            for j, v in enumerate(z[m]):
                if v:
                    terms[j][key] -= int(v)
    return {
        n: Problem(t.files, g, {k: v for k, v in c.items() if v})
        for n, g, c in zip(t.names, gains, terms)
    }


def opt(t, p, high=False):
    return curve(t, p, high, caps=[t.cap])[t.cap]


def simple(t, i, j):
    """Sum of independent minima and run-constrained fractional file cover."""
    den = math.lcm(*range(1, 1 + max(len(u.keys) for u in t.units)))
    weights = Counter()
    local = gain = 0
    for u in t.units:
        d = u.v[:, i] - u.v[:, j]
        gain += int(d[0])
        local += int(min(d))
        w = [0] * len(u.keys)
        for m, v in enumerate(d):
            loss = int(d[0] - v)
            if loss <= 0:
                continue
            share = loss * den // m.bit_count()
            for k in range(len(w)):
                if m >> k & 1:
                    w[k] = max(w[k], share)
        for k, v in zip(u.keys, w):
            weights[k] += v
    # Values are maximum covered damage with exactly r runs and k files.
    off = np.full((3, t.cap + 1), -(2**60), dtype=np.int64)
    on = off.copy()
    off[0, 0] = 0
    for k in range(t.n):
        prev = np.maximum(off, on)
        nxt = np.full_like(on, -(2**60))
        nxt[1:, 1:] = prev[:-1, :-1] if k in t.cuts else off[:-1, :-1]
        if k not in t.cuts:
            np.maximum(nxt[:, 1:], on[:, :-1], out=nxt[:, 1:])
        off, on = prev, nxt + weights[k]
    return local, gain - int(max(on.max(), off.max())) // den


def reverse(t, pairs):
    """Independent right-to-left DP on local truth tables, no polynomials."""
    keep = [1 << i for i in range(t.n)]
    end = [[] for _ in keep]
    for u in t.units:
        need(len(u.keys) > 0, "empty scope")
        end[u.keys[0]].append(u)
        for i in range(u.keys[0] + 1, u.keys[-1] + 1):
            keep[i] |= sum(1 << j for j in u.keys if j >= i)
    ixs, jxs = np.array(pairs).T
    blank = np.full((3, t.cap + 1, len(pairs) * 2), 2**60, dtype=np.int64)
    dp = {0: blank.copy()}
    dp[0][0, 0] = 0
    for i in reversed(range(t.n)):
        nxt = {}
        for key, old in dp.items():
            for bit in (0, 1):
                mask = key | (bit << i)
                new = mask & keep[i]
                r = int(bit and (i + 1 in t.cuts or not (key >> (i + 1) & 1)))
                if new not in nxt:
                    nxt[new] = blank.copy()
                target = nxt[new][r:, bit:]
                costs = old[: 3 - r, : t.cap + 1 - bit]
                if end[i]:
                    values = np.zeros(len(t.names), np.int64)
                    for u in end[i]:
                        values += u.v[
                            sum(((mask >> k) & 1) << x for x, k in enumerate(u.keys))
                        ]
                    delta = values[ixs] - values[jxs]
                    costs = costs + np.concatenate([delta, -delta])
                np.minimum(target, costs, out=target)
        dp = nxt
    a = np.minimum.reduce(list(dp.values())).min((0, 1))
    return [(int(l), -int(h)) for l, h in zip(*np.split(a, 2))]


def check(t, ids):
    need(
        all(type(i) is int and 0 <= i < t.n for i in ids)
        and list(ids) == sorted(set(ids))
        and len(ids) <= t.cap
        and sum(i in t.cuts or i - 1 not in ids for i in ids) <= 2,
        "illegal outage",
    )


def solve(t, names=None, verify=True, times=None):
    from time import perf_counter

    def stage(label):
        nonlocal start
        if times is not None:
            times[label] = times.get(label, 0.0) + perf_counter() - start
        start = perf_counter()

    start = perf_counter()
    p = compile_scores(t, t.units)
    solo = {}
    split = []
    if t.task == "D6":
        split = [
            compile_scores(t, [u for u in t.units if u.lead == h])
            for h in sorted({u.lead for u in t.units})
        ]
    names = names or t.names
    pairs = [
        (a, b) if p[a].gain >= p[b].gain else (b, a) for a, b in combinations(names, 2)
    ]
    idx = [(t.names.index(a), t.names.index(b)) for a, b in pairs]
    stage("compile")
    if verify:
        cross = reverse(t, idx)
    stage("cross")
    full = t.direct([])
    for n in names:
        need(full[n][0] == p[n].gain, "intact")
    stage("replay")
    for n in names:
        solo[n] = [opt(t, p[n], h)[0] for h in (False, True)]
    stage("separate")
    rows = []
    for z, ((a, b), (i, j)) in enumerate(zip(pairs, idx)):
        d = contrast(p[a], p[b])
        separate = solo[a][0] - solo[b][1]
        local, file = simple(t, i, j)
        lead = sum(opt(t, contrast(v[a], v[b]))[0] for v in split) if split else None
        best = max([local, file, separate] + ([] if lead is None else [lead]))
        stage("relaxations")
        (lo, left), (hi, right) = [opt(t, d, h) for h in (False, True)]
        stage("joint")
        need(best <= lo <= d.gain <= hi, "bound")
        if verify:
            need(cross[z] == (lo, hi), "cross-check")
        r = dict(
            task=t.task,
            period=t.period,
            rule=t.rule,
            calendar=t.calendar,
            files=t.n,
            cap=t.cap,
            units=len(t.units),
            a=a,
            b=b,
            den=t.den,
            intact=d.gain,
            separate=separate,
            local=local,
            file=file,
            lead=lead,
            best=best,
            low=lo,
            high=hi,
        )
        for label, ids in [("full", ()), ("low", left), ("high", right)]:
            check(t, ids)
            actual = t.direct(ids)
            r[label + "_ids"] = " ".join(map(str, ids))
            for s, n in zip("ab", [a, b]):
                v, f, _ = actual[n]
                need(v == p[n].value(ids), "replay")
                r[label + "_" + s] = v
                r[label + "_false_" + s] = f
        rows.append(r)
        stage("replay")
    return rows


def shortlist(t, rows):
    regret = {n: 0 for n in t.names}
    for r in rows:
        a, b = r["a"], r["b"]
        regret[a] = max(regret[a], -r["low"])
        regret[b] = max(regret[b], r["high"])
    for n in t.names:
        losses = [r for r in rows if r["b"] == n]
        yield dict(
            task=t.task,
            period=t.period,
            rule=rows[0]["rule"],
            model=n,
            den=rows[0]["den"],
            **{
                "keep_" + k: int(all(r[k] <= 0 for r in losses))
                for k in ["separate", "best", "low"]
            },
            dominated_by=" ".join(r["a"] for r in losses if r["low"] > 0),
            regret=regret[n],
            minimax=int(regret[n] == min(regret.values())),
        )
