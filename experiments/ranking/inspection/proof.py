"""Exact finite-population certificates for two additive score differences.

The priority function sees interval widths only. The hindsight minimum is a
separate lower bound computed with the realized values, never a search order.
All arithmetic used to decide or certify a sign is integer.
"""

from bisect import bisect_right
from dataclasses import dataclass
from itertools import accumulate
from hashlib import sha256
import random


def need(ok, what):
    if not ok:
        raise ValueError(str(what))


def sign(lo, hi):
    if lo > 0:
        return "+"
    if hi < 0:
        return "-"
    if lo == hi == 0:
        return "0"
    return "?"


@dataclass(frozen=True)
class Record:
    key: str
    low: tuple[int, int]
    high: tuple[int, int]

    def width(self):
        return self.high[0] - self.low[0], self.high[1] - self.low[1]


@dataclass(frozen=True)
class Panel:
    name: str
    metrics: tuple[str, str]
    scale: tuple[int, int]
    fixed: tuple[int, int]
    records: tuple[Record, ...]

    def __post_init__(self):
        need(
            len(self.metrics) == len(self.scale) == len(self.fixed) == 2, "Two objectives required"
        )
        need(
            all(type(v) is int for v in (*self.fixed, *self.scale)) and min(self.scale) > 0,
            "Units",
        )
        order = [r.key for r in self.records]
        need(
            all(type(k) is str and k for k in order) and order == sorted(set(order)),
            "Duplicate or unordered record",
        )
        for r in self.records:
            need(
                len(r.low) == len(r.high) == 2
                and all(type(z) is int for z in r.low + r.high)
                and min(r.width()) >= 0,
                "Record endpoints",
            )

    def public(self):
        return {
            "name": self.name,
            "metrics": self.metrics,
            "denominators": self.scale,
            "fixed": self.fixed,
            "records": [[r.key, *r.low, *r.high] for r in self.records],
        }

    def active(self):
        return [r for r in self.records if any(r.width())]

    def bounds(self, values):
        """Query values are actual integer contributions. Missing keys remain uncertain."""
        keys = set(values)
        box = [*self.fixed, *self.fixed]
        for r in self.records:
            if r.key in keys:
                v = values[r.key]
                need(len(v) == 2 and all(type(q) is int for q in v), "Two integers per response")
                for j in (0, 1):
                    need(r.low[j] <= v[j] <= r.high[j], "Answer outside stated range")
                lo = hi = v
                keys.remove(r.key)
            else:
                lo, hi = r.low, r.high
            for j in (0, 1):
                box[j] += lo[j]
                box[j + 2] += hi[j]
        need(not keys, "Unknown response keys")
        return box


def priority(panel, rule):
    need(rule in RULES, "Unknown ranking rule")
    active = panel.active()
    a = sum(r.width()[0] for r in active)
    b = sum(r.width()[1] for r in active)

    def value(record):
        x, y = record.width()
        if rule == "normalized":
            return (-(x * (b or 1) + y * (a or 1)), record.key)
        if rule == "first":
            return (-x, -y, record.key)
        if rule == "second":
            return (-y, -x, record.key)
        if rule == "calendar":
            return (record.key,)
        raise ValueError("Unknown ranking rule")

    return [r.key for r in sorted(active, key=value)]


RULES = ("normalized", "first", "second", "calendar")


def complete(panel, order):
    need(isinstance(order, (list, tuple)) and all(type(k) is str for k in order), "Order format")
    need(
        set(order) == {r.key for r in panel.active()} and len(order) == len(set(order)),
        "Supply each active key exactly once",
    )


def signs(bounds):
    a, b, c, d = bounds
    return sign(a, c), sign(b, d)


def first_proof(panel, order, read):
    """Stop on the first joint proof. Query the supplied reader only for that prefix."""
    complete(panel, order)
    active = {r.key: r for r in panel.active()}
    status = panel.bounds({})
    steps = [None, None]
    before = None
    for i in range(len(order) + 1):
        for j, label in enumerate(signs(status)):
            if label != "?" and steps[j] is None:
                steps[j] = i
        if None not in steps:
            return dict(first=steps[0], second=steps[1], joint=i, prior=before, proof=status)
        need(i < len(order), "Incomplete query sequence")
        k = order[i]
        low, high = active[k].low, active[k].high
        before = status.copy()
        ans = read(k)
        need(isinstance(ans, (list, tuple)) and len(ans) == 2, "Response format")
        for j in (0, 1):
            v = ans[j]
            need(type(v) is int and low[j] <= v <= high[j], "Invalid query response")
            status[j] += v - low[j]
            status[j + 2] += v - high[j]
    raise ValueError("Not certified")


def costs(panel, answers):
    """Adverse change of each margin if a revealed answer is hidden again."""
    need(set(answers) == {r.key for r in panel.records}, "All realized values required")
    full = panel.bounds(answers)
    need(full[:2] == full[2:], "Unknown totals")
    allow = [max(0, abs(t) - 1) for t in full[:2]]
    points = []
    for r in panel.active():
        v = answers[r.key]

        def loss(j):
            t = full[j]
            if t == 0:
                return int(r.low[j] != r.high[j])
            if t > 0:
                return v[j] - r.low[j]
            return r.high[j] - v[j]

        points.append((loss(0), loss(1), r.key))
    return full[:2], allow, points


def marginal(cap, points, j):
    """Smallest number of queries for just outcome j. Stable by key."""
    left = sum(z[j] for z in points)
    chosen = []
    for v in sorted(points, key=lambda z: (-z[j], z[2])):
        if left <= cap:
            break
        chosen.append(v[2])
        left -= v[j]
    return sorted(chosen)


def jointly(cap, points):
    """Leave as many items unqueried as fit in both adverse-change budgets.

    Zero-cost items can always be omitted. Given the chosen mixed items, the
    two lists of one-sided items admit independent cheapest-first solutions.
    For each mixed cardinality retain only nondominated cost pairs.
    """
    A, B = cap
    ax = []
    by = []
    both = []
    free = []
    for a, b, k in points:
        if a > A or b > B:
            continue
        if a and b:
            both.append((a, b, k))
        elif a:
            ax.append((a, k))
        elif b:
            by.append((b, k))
        else:
            free.append(k)
    ax.sort()
    by.sort()
    both.sort()
    px = list(accumulate((a for a, k in ax), initial=0))
    py = list(accumulate((b for b, k in by), initial=0))
    levels = [[(0, 0, 0)]]
    # Each mixed item appears at most once, via the descending update.
    for i, (a, b, _) in enumerate(both):
        bit = 1 << i
        for j in range(len(levels) - 1, -1, -1):
            new = [(x + a, y + b, m | bit) for x, y, m in levels[j] if x + a <= A and y + b <= B]
            if not new:
                continue
            old = levels[j + 1] if j + 1 < len(levels) else []
            front = []
            for x, y, m in sorted(new + old):
                if not front or y < front[-1][1]:
                    front.append((x, y, m))
            if old:
                levels[j + 1] = front
            else:
                need(j + 1 == len(levels), "Gap in frontier")
                levels.append(front)
    best = -1
    pick = None
    for j, options in enumerate(levels):
        for x, y, mask in options:
            u = bisect_right(px, A - x) - 1
            v = bisect_right(py, B - y) - 1
            if j + u + v > best:
                best = j + u + v
                pick = u, v, mask
    u, v, mask = pick
    hidden = set(free)
    hidden.update(k for _, k in ax[:u])
    hidden.update(k for _, k in by[:v])
    hidden.update(k for i, (_, _, k) in enumerate(both) if mask & (1 << i))
    need(len(hidden) == len(free) + best, "Certificate complement")
    return sorted(k for _, _, k in points if k not in hidden)


def certificates(panel, answers):
    full, cap, points = costs(panel, answers)
    first = marginal(cap[0], points, 0)
    second = marginal(cap[1], points, 1)
    joint = jointly(cap, points)
    need(
        max(len(first), len(second)) <= len(joint) <= len(set(first) | set(second)),
        "Joint comparison",
    )
    records = []
    for keys, items in ((first, (0,)), (second, (1,)), (joint, (0, 1))):
        b = panel.bounds({k: answers[k] for k in keys})
        need(all(signs(b)[j] == sign(full[j], full[j]) for j in items), "Invalid witness")
        records.append({"keys": keys, "box": b})
    return full, records


def random_orders(panel, answers, draws=1024):
    """Random ordering costs using Fisher-Yates on the same active union."""
    seed = sha256(("SpaceWx inspection 1 " + panel.name).encode("ascii")).hexdigest()
    stream = random.Random(int(seed, 16))
    status = panel.bounds({})
    items = []
    for r in panel.active():
        u, v = answers[r.key]
        items.append((u - r.low[0], v - r.low[1], r.high[0] - u, r.high[1] - v))
    samples = []
    for _ in range(draws):
        values = items.copy()
        stream.shuffle(values)
        a, b, c, d = status
        used = 0
        for x, y, z, t in values:
            if (a > 0 or c < 0 or a == c) and (b > 0 or d < 0 or b == d):
                break
            a += x
            b += y
            c -= z
            d -= t
            used += 1
        need("?" not in signs([a, b, c, d]), "Unresolved permutation")
        samples.append(used)
    return seed, samples
