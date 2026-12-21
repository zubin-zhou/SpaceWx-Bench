"""Pure Python decisions and verification for the daily-maximum task."""

from dataclasses import dataclass, replace
from datetime import timedelta
from fractions import Fraction
from itertools import pairwise

from deadlines import DATES, LEADS, POLICIES, RULES, read, ts
from weekly import HERE, digest, need, validate

CALENDAR = "8c686a92ffccafc5bf3419a2610dfef29237145a3dd4670276a3f76be4fb727e"
EDITION = "fcda34eac9aa856b55f55bbd4db59aab68a3bbf7c46b05829d4cb6a269fad4c5"
LABELS = {
    "../kp/data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    "../kp/data-2026/observations.csv": "b013ac067e6c6f30f8597d05fcf3bc60eebf04676e1aca54a4b4eb42043c34cf",
    "../kp/estimated.csv": "c80f05186d78076920d44267cf20237d8a48c9ce39bb29402abd11ca7945d0ee",
}
PERIODS = {"2023-25": range(1096), "2026": range(1096, 1369), "2026-Jan28": range(1123, 1369)}
TASKS = (("latest", "GFZ"), ("first", "GFZ"), ("latest", "DGD"))
COSTS = (Fraction(1, 20), Fraction(1, 5), Fraction(1, 2))
DECAYS = (Fraction(0), Fraction(1, 2), Fraction(1))
POINT = (COSTS[1], DECAYS[1])


@dataclass(frozen=True)
class Forecast:
    """One point on the Kp thirds scale. Negative age denotes a constant or no issue."""

    value: int
    source: str
    file: str
    age: int
    edition: str

    @property
    def direct(self):
        return self.source != "backup"

    @property
    def positive(self):
        return self.value >= 15


EMPTY = Forecast(9, "backup", "", -1, "")
FIXED = Forecast(9, "constant", "", -1, "")


def calendar(path):
    validate({"editions.md": EDITION})
    need(digest(path) == CALENDAR, "Mismatched decision calendar")
    cells = list(read(path))
    need(len(cells) == 3 * len(DATES), "Wrong calendar length")
    return [cells[i : i + 3] for i in range(0, len(cells), 3)]


def take(row, channel):
    name = row[channel + "_file"]
    if not name:
        return EMPTY
    source = row["short_channel"] if channel == "short" else "weekly"
    age = int(row[channel + "_age_s"])
    origin = ts(row["deadline"]) - timedelta(seconds=age)
    # All weekly transmissions with a common printed stamp share a table week.
    version = source + "/" + origin.isoformat() if source == "weekly" else source + "/" + name
    v = int(row[channel + "_thirds"])
    need(age >= 0 and 0 <= v <= 27 and source, "Invalid selected forecast")
    return Forecast(v, source, source + "/" + name, age, version)


def choices(day, rule):
    need(rule in RULES, "Unsupported version policy")
    out = {k: [] for k in POLICIES}
    for j, (lead, row) in enumerate(zip(LEADS, day, strict=True)):
        need(int(row["lead_h"]) == lead, "Lead order")
        week = take(row, rule)
        short = take(row, "short")
        current = short if short.direct else week
        if j == 0:
            old = week
        elif old.direct:
            old = replace(old, age=old.age + 24 * 3600)
        carry = short if short.direct else old
        rounded = replace(current, value=3 * ((current.value + 1) // 3))
        for name, item in zip(POLICIES, (week, short, current, carry, FIXED, rounded), strict=True):
            out[name].append(item)
    return out


def actions(line, short):
    """First action lead for each causal policy. Zero means no action."""
    a = {
        "always": 72,
        "never": 0,
        "only72": 0,
        "only48": 0,
        "only24": 0,
        "first72": 0,
        "first48": 0,
        "short": 0,
        "repeat": 0,
        "distinct": 0,
        "edition": 0,
    }
    n = 0
    seen = set()
    printed = set()
    for lead, p, q in zip(LEADS, line, short, strict=True):
        if q.positive and not a["short"]:
            a["short"] = lead
        if not p.positive:
            continue
        n += 1
        need(p.file and p.edition, "Alarm needs an edition")
        seen.add(p.file)
        printed.add(p.edition)
        a[f"only{lead}"] = lead
        if not a["first72"]:
            a["first72"] = lead
        if lead <= 48 and not a["first48"]:
            a["first48"] = lead
        if n >= 2 and not a["repeat"]:
            a["repeat"] = lead
        if len(seen) >= 2 and not a["distinct"]:
            a["distinct"] = lead
        if len(printed) >= 2 and not a["edition"]:
            a["edition"] = lead
    return a


def observations():
    validate(LABELS)
    out = {}
    for tag, files, var in [
        ("GFZ", list(LABELS)[:2], "kp_thirds"),
        ("DGD", list(LABELS)[2:], "estimated_thirds"),
    ]:
        bins = [(ts(r["target_utc"]), int(r[var])) for f in files for r in read(HERE / f)]
        need(
            len(bins) == 8 * len(DATES)
            and all(
                t == DATES[j // 8] + timedelta(hours=3 * (j % 8)) and 0 <= q <= 27
                for j, (t, q) in enumerate(bins)
            ),
            tag + " verification grid",
        )
        out[tag] = [max(k for _, k in bins[i : i + 8]) for i in range(0, len(bins), 8)]
    return out


def stats(choices, truth, paired=False):
    pairs = [(p, t) for p, t in zip(choices, truth, strict=True) if p.direct or not paired]
    n = len(pairs)
    direct = sum(p.direct for p, t in pairs)
    hits = sum(p.positive and t >= 15 for p, t in pairs)
    false = sum(p.positive and t < 15 for p, t in pairs)
    misses = sum(not p.positive and t >= 15 for p, t in pairs)
    err = sum(abs(p.value - t) for p, t in pairs)
    return dict(
        n=n,
        direct=direct,
        error_thirds=err,
        mae=format(err / (3 * n), ".12g") if n else "",
        hits=hits,
        false_alarms=false,
        misses=misses,
        correct_negatives=n - hits - false - misses,
    )


def counts(leads, truth):
    pick = list(zip(leads, truth, strict=True))
    h = [sum(u == v and y >= 15 for u, y in pick) for v in LEADS]
    f = [sum(u == v and y < 15 for u, y in pick) for v in LEADS]
    m = sum(u == 0 and y >= 15 for u, y in pick)
    return dict(
        n=len(pick),
        actions=sum(h) + sum(f),
        misses=m,
        late_twice=h[1] + 2 * h[2],
        hit72=h[0],
        hit48=h[1],
        hit24=h[2],
        false72=f[0],
        false48=f[1],
        false24=f[2],
        correct_negatives=len(pick) - sum(h) - sum(f) - m,
    )


def coefficients(r):
    """Plane multiplied by two to keep the half-day penalty integral."""
    return (2 * r["actions"], r["late_twice"], 2 * r["misses"])


def residual(plane, p):
    a, b, c = plane
    return a * p[0] + b * p[1] + c


def intersection(polygon, ab):
    """Clip a closed convex polygon, preserving a tying line or point."""
    if not polygon:
        return []
    kept = []
    for x, y in pairwise([*polygon, polygon[0]]):
        u, v = residual(ab, x), residual(ab, y)
        if u <= 0:
            kept.append(x)
        if u * v < 0:
            lam = u / (u - v)
            kept.append(tuple(s + lam * (t - s) for s, t in zip(x, y, strict=True)))
    return list(dict.fromkeys(kept))


def area(poly):
    if len(poly) < 3:
        return Fraction(0)
    return abs(sum(a * d - b * c for (a, b), (c, d) in pairwise([*poly, poly[0]]))) / 2


def regions(rows):
    planes = {k: coefficients(v) for k, v in rows.items()}
    result = {}
    for name, vec in planes.items():
        p = [(Fraction(x), Fraction(y)) for x, y in ((0, 0), (1, 0), (1, 1), (0, 1))]
        for other in planes.values():
            p = intersection(p, tuple(a - b for a, b in zip(vec, other, strict=True)))
        eq = [k for k, val in planes.items() if val == vec]
        kind = (
            "empty" if not p else "point" if len(p) == 1 else "line" if area(p) == 0 else "polygon"
        )
        result[name] = dict(
            shape=kind,
            vertices=" ".join(f"{a}:{b}" for a, b in p),
            area_exact=str(area(p)),
            equivalent=" ".join(eq),
        )
    # Same total losses at all parameters imply identical closed winning regions.
    need(
        sum(Fraction(r["area_exact"]) / len(r["equivalent"].split()) for r in result.values()) == 1,
        "Region coverage",
    )
    return result
