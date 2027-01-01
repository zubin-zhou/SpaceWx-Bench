"""A fixed outage universe. Endpoints refer to rows of the exported UTC calendar."""

import hashlib
from collections import Counter
from common import dt, encode, need, np
from dp_adapter import Problem, bounds, negative


class Calendar:
    def __init__(self, links):
        ordered = sorted(links)
        self.slots, self.files = map(tuple, zip(*ordered))
        self.n = len(ordered)
        self.cap = self.n // 20
        need(self.n == len(set(self.files)) == len(set(self.slots)), "calendar collision")
        self.cuts = [
            i
            for i in range(1, self.n)
            if (dt(self.slots[i]) - dt(self.slots[i - 1])).total_seconds() != 43200
        ]
        self.rules = dict(files=ordered, cap=self.cap, max_runs=2, step_h=12)
        self.key = hashlib.sha256(encode(self.rules)).hexdigest()
        # Count binary strings by deletion count, runs and last bit. Include all zeros.
        counts = {(0, 0, 0): 1}
        for i in range(self.n):
            nxt = Counter()
            for (k, r, b), num in counts.items():
                nxt[k, r, 0] += num
                r += int(not b or i in self.cuts)
                if k < self.cap and r <= 2:
                    nxt[k + 1, r, 1] += num
            counts = nxt
        self.size = sum(counts.values())

    def optimum(self, objective, high=False):
        need(objective.reports == self.files, "different calendar")
        if high:
            objective = negative(objective)
        v, mask = bounds(objective, [self.cap], limits=[2], cuts=self.cuts)[self.cap, 2]
        ids = sorted(map(int, mask))
        need(
            len(ids) <= self.cap
            and len(set(ids)) == len(ids)
            and sum(j - 1 not in ids or j in self.cuts for j in ids) <= 2
            and objective.value(ids) == v,
            "bad witness",
        )
        return int(-v if high else v), ids

    def info(self):
        return dict(calendar=self.key, files=self.n, cap=self.cap, lists=self.size)


def contrast(a, b):
    need(a.reports == b.reports, "incompatible objectives")
    c = Counter(a.terms)
    c.subtract(b.terms)
    return Problem(a.reports, a.gain - b.gain, dict(c))


def bounds_pair(cal, models, first, last, replay):
    """Minimize the paired gap itself, not a difference of two independent minima."""
    out = {}
    for field in ["hits", "false"]:
        obj = contrast(models[first][field], models[last][field])
        for side in ("min", "max"):
            value, ids = cal.optimum(obj, side == "max")
            a, b = replay(first, ids), replay(last, ids)
            need(a[field] - b[field] == value, "paired replay")
            out[field + "_" + side] = dict(value=value, ids=ids, first=a, second=b)
    return out
