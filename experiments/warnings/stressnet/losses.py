"""Compile arbitrary report-subset responses to integer problems in release order."""

from grid import HERE, SEEDS, grid, roster, targets, unroll, check, periods, digest
from spacewx.paired.engine import bounds, negative, Problem, runs, stamp
from spacewx.core import sha
from collections import Counter, defaultdict
from functools import lru_cache
from datetime import timedelta
from pathlib import Path
import numpy as np
import json

SCALE = 10**12
PAIRS = (("ridge", "boost"), ("mlp", "resnet"))
STRATEGIES = ("full", "recent", "stress")
BUDGETS = (2, 4, 6)


def key(m, seed, j):
    return f"{m}_{0 if m in PAIRS[0] else seed}_{j}"


def menu(names, seed, budget):
    return [key(m, seed, j) for j in (1, 2, 0) for m in names][:budget]


def catalog():
    return list(dict.fromkeys(m for seed in SEEDS for pair in PAIRS for m in menu(pair, seed, 6)))


@lru_cache(None)
def bank(k, path):
    f = path / (k + ".npz")
    if path == HERE / "bank":
        check(
            sha(f) == json.loads((path / "hashes.json").read_bytes())[f.name],
            "Modified predictions",
        )
    with np.load(f, allow_pickle=False) as z:
        return dict(z)


def inventory(k, t):
    if k != "D6":
        return roster(t)
    slots = {s[0][1]: s[0][0] for s in grid(k, t).links}
    return sorted(slots, key=slots.get), slots


class Panel:
    def __init__(self, k, t, path, mode="shared"):
        self.k = k
        self.t = t
        self.g = g = grid(k, t)
        self.names, self.slots = inventory(k, t)
        self.n = len(self.names)
        self.cuts = [
            i
            for i in range(1, self.n)
            if stamp(self.slots[self.names[i]]) - stamp(self.slots[self.names[i - 1]])
            != timedelta(hours=24 if k == "D6" else 12)
        ]
        index = {v: i for i, v in enumerate(self.names)}
        self.links = [[index[f] for _, f in ids] for ids in g.links]
        self.local = np.full((len(self.links), 4), self.n, dtype=int)
        for i, ls in enumerate(self.links):
            check(len(set(ls)) == len(ls) <= 4, "Report count")
            self.local[i, : len(ls)] = ls
        self.size = np.array(list(map(len, self.links)))
        self.start = g.starts
        self.pats = []
        terms = {}
        for d in range(1, 5):
            I = np.flatnonzero(self.size == d)
            if not len(I):
                continue
            ix = self.start[I, None] + np.arange(1 << d)
            buckets = []
            for mask in range(1, 1 << d):
                ids = []
                for i in I:
                    group = tuple(
                        sorted(v for bit, v in enumerate(self.links[i]) if mask >> bit & 1)
                    )
                    ids.append(terms.setdefault(group, len(terms)))
                buckets.append(np.array(ids))
            self.pats.append((ix, buckets, d))
        self.terms = list(terms)
        b = bank(k, path)
        check(str(b[t + "_pin"]) == g.signature, "Different forecast grid")
        y = targets(g)
        self.y = y
        self.w = self.weights(np.isfinite(y))
        dates = np.unique(np.array([d[:10] for d in g.target]))
        recent = np.array([d[:10] for d in g.target]) >= dates[len(dates) // 2]
        self.last = self.weights(recent & np.isfinite(y)) if t == "val" else None
        row = np.repeat(np.arange(len(self.size)), 1 << self.size)
        self.loss = {}
        self.intloss = {}
        for model in catalog():
            v = unroll(g, b[t + "_" + model], mode)
            check(
                np.isfinite(v).all() and (k == "D6" or ((v >= 0) & (v <= 1)).all()),
                "Forecast range",
            )
            err = np.abs(v - np.nan_to_num(y[row]))
            self.loss[model] = err if k == "D6" else 1000 * err**2
            self.intloss[model] = np.rint(self.loss[model] * self.w[row] * SCALE).astype(np.int64)

    def weights(self, known):
        groups = self.g.group
        count = Counter(groups[known])
        check(len(count) == len(set(groups)), "Unverified group")
        return np.array([1 / (count[a] * len(count)) if b else 0 for a, b in zip(groups, known)])

    def response(self, models):
        return sum(self.intloss[m] for m in models)

    def compile(self, loss):
        # On each Boolean cube, invert subset sums. Solver terms express loss reductions.
        coeff = np.zeros(len(self.terms), dtype=np.int64)
        for ix, buckets, d in self.pats:
            a = loss[ix].copy()
            for j in range(d):
                tmp = a.reshape(len(a), -1, 2, 1 << j)
                tmp[:, :, 1] -= tmp[:, :, 0]
            for j, b in enumerate(buckets, 1):
                np.add.at(coeff, b, -a[:, j])
        return Problem(
            tuple(self.names), int(loss[self.start].sum()), dict(zip(self.terms, coeff.tolist()))
        )

    def indices(self, lost):
        flags = np.zeros(self.n + 1, int)
        flags[list(lost)] = 1
        return self.start + flags[self.local] @ np.array([1, 2, 4, 8])

    def replay(self, loss, mask, expected):
        check(len(set(mask)) == len(mask) and all(0 <= i < self.n for i in mask), "Bad mask")
        check(int(loss[self.indices(mask)].sum()) == expected, "Replay mismatch")

    def measure(self, models, mask):
        ix = self.indices(mask)
        return float(self.w @ np.mean([self.loss[m][ix] for m in models], axis=0))

    def labels(self):
        return dict(
            task=self.k,
            period=self.t,
            reports=self.n,
            used=len(set(i for row in self.links for i in row)),
            scheduled=len(self.y),
            verified=int(np.isfinite(self.y).sum()),
            cuts=len(self.cuts),
        )


def select(panel, records, selection):
    check(panel.t == "val", "Cannot select on test")
    n = panel.n * 5 // 100
    stats = {}
    for model in catalog():
        raw = panel.intloss[model]
        prob = panel.compile(raw)
        cost, lost = bounds(negative(prob), [n], (2,))[n, 2]
        panel.replay(raw, lost, -cost)
        stats[model] = dict(
            full=prob.gain / SCALE,
            recent=float(panel.last @ panel.loss[model][panel.start]),
            stress=-cost / SCALE,
        )
        records.append(
            dict(
                **panel.labels(),
                candidate=model,
                **stats[model],
                cap=n,
                validation_mask=" ".join(map(str, lost)),
            )
        )
    winners = {}
    for strategy in STRATEGIES:
        for budget in BUDGETS:
            policies = []
            for family, pair in zip(("classic", "neural"), PAIRS):
                chosen = []
                for seed in SEEDS if family == "neural" else (0,):
                    options = menu(pair, seed, budget)
                    top = min(options, key=lambda m: stats[m][strategy])
                    chosen.append(top)
                    selection.append(
                        dict(
                            task=panel.k,
                            strategy=strategy,
                            budget=budget,
                            family=family,
                            seed=seed,
                            model=top,
                            value=stats[top][strategy],
                        )
                    )
                policies.append(tuple(chosen))
            winners[strategy, budget] = tuple(policies)
    return winners
