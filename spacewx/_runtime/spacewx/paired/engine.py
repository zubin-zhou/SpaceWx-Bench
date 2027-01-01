"""Compile a signed loss difference and replay both models from their options."""

import sys, json, hashlib, math
from collections import Counter, defaultdict
from datetime import timedelta
from ..core import ROOT, check
from .models import verify, issue

sys.path[:0] = [str(ROOT / "experiments/episodes"), str(ROOT / "experiments/linked")]
from outages import constrained, runs, stamp
from shared import Problem, combine, chain, solve


def encode(obj):
    return json.dumps(obj, allow_nan=False, separators=(",", ":"), sort_keys=True).encode()


def bounds(p, caps, limits=(1, 2, "free"), cuts=()):
    b = [i for i in limits if i != "free"]
    r = constrained(p, caps, b, cuts) if b else {}
    if "free" in limits:
        r.update({(k, "free"): v for k, v in solve(p, caps).items()})
    return r


def negative(p):
    return Problem(p.reports, -p.gain, {t: -v for t, v in p.terms.items()})


class Panel:
    def __init__(self, task, issued, seal=None, recover=False):
        self.task = task
        self.solar = task == "D6"
        self.recover = recover
        self.names, self.slots, self.rows = issued
        b = encode(issued)
        self.pin = hashlib.sha256(b).hexdigest()
        if seal is not None:
            seal.open("xb").write(b)
        self.index = {k: i for i, k in enumerate(self.names)}
        self.cuts = [
            i
            for i in range(1, len(self.names))
            if stamp(self.slots[self.names[i]]) - stamp(self.slots[self.names[i - 1]])
            != timedelta(hours=24 if self.solar else 12)
        ]
        self.scale = 10**7 if self.solar else 10**11
        self.obs = verify(task)
        self.counts = Counter(r[2] for r in self.rows)
        m = math.lcm(*self.counts.values())
        self.w = {h: m // v for h, v in self.counts.items()}
        self.den = m * len(self.w) * self.scale // (1 if self.solar else 1000)

    def gap(self, a, b, y):
        return abs(b - y) - abs(a - y) if self.solar else (b - y) ** 2 - (a - y) ** 2

    def problem(self, a, b):
        nums = Counter()
        terms = defaultdict(Counter)
        uses = defaultdict(list)
        for _, t, h, ks, _, p in self.rows:
            gains = [
                round(self.scale * self.gap(x, z, self.obs[t])) * self.w[h]
                for x, z in zip(p[a], p[b], strict=True)
            ]
            if not self.solar:
                uses[h].append(([self.index[k] for k in ks], gains[:-1], gains[-1]))
            else:
                i = self.index[ks[0]]
                nums[h] += gains[0]
                terms[h][i,] += gains[0] - gains[-1]
                if not self.recover and ks[1] in self.index:
                    j = self.index[ks[1]]
                    check(j < i, "Unexpected prior release")
                    d = gains[0] - gains[1]
                    terms[h][j,] += d
                    terms[h][j, i] -= d
        parts = [
            Problem(self.names, nums[h], dict(terms[h]))
            if self.solar
            else chain(self.names, uses[h])
            for h in self.w
        ]
        return combine(parts, [1] * len(parts)), parts

    def replay(self, a, b, mask, expected, detail=False):
        lost = {self.names[i] for i in mask}
        total = 0
        trace = []
        for date, t, h, ks, _, p in self.rows:
            if self.solar:
                rank = 2 if ks[0] in lost else int(not self.recover and ks[1] in lost)
            else:
                rank = next((i for i, k in enumerate(ks) if k not in lost), len(ks))
            x, z = p[a][rank], p[b][rank]
            delta = self.gap(x, z, self.obs[t])
            units = round(delta * self.scale) * self.w[h]
            total += units
            if detail:
                state = (
                    ("full", "no_prior", "emergency")[rank]
                    if self.solar
                    else ("terminal" if rank == len(ks) else ks[rank])
                )
                trace.append(
                    dict(
                        issue_utc=date,
                        target_utc=t,
                        lead=h,
                        state=state,
                        first=x,
                        second=z,
                        gain_units=units,
                    )
                )
        check(total == expected, "Direct replay failed")
        return trace
