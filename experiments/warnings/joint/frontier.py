"""Exact checker for joint sign changes and for signs protected by file evidence.

Each Episode gives signed loss sums on the same keys, including fallback.
A file can be ambiguous in one episode only. Use the union of coupled
decisions as an episode if that condition would otherwise fail.
"""

from dataclasses import dataclass
from itertools import combinations
from math import gcd


def require(value, message):
    if not value:
        raise ValueError(message)


def subsets(items):
    seq = sorted(items)
    for n in range(len(seq) + 1):
        yield from combinations(seq, n)


def dot(x, y):
    return sum(a * b for a, b in zip(x, y, strict=True))


def add(x, y):
    return tuple(a + b for a, b in zip(x, y, strict=True))


def sub(x, y):
    return tuple(a - b for a, b in zip(x, y, strict=True))


@dataclass(frozen=True)
class Episode:
    name: str
    # sorted tuple of delayed file IDs -> signed loss sums, including () for nominal
    states: dict


@dataclass(frozen=True)
class Cover:
    # Choose at most one option per episode. Surpass every integer threshold.
    rhs: tuple
    groups: dict
    nominal: tuple


def check_episodes(events):
    used = set()
    names = set()
    require(bool(events) and () in events[0].states, "No nominal scenario")
    m = len(events[0].states[()])
    require(m > 0, "Empty comparison")
    for e in events:
        require(e.name not in names and () in e.states, "Duplicate or absent episode")
        names.add(e.name)
        files = {f for x in e.states for f in x}
        require(
            not files & used and all(isinstance(f, str) and f for f in files),
            "An uncertain file connects episodes",
        )
        used.update(files)
        require(
            len(e.states) == 2 ** len(files) and set(e.states) == set(subsets(files)),
            "Incomplete or duplicate states",
        )
        for row in e.states.values():
            require(len(row) == m and all(type(n) is int for n in row), "Integer loss sums only")
    return len(used)


def problem(events, cols, protect=False):
    """Compile an exact covering problem. cols are zero-based indices."""
    check_episodes(events)
    require(
        cols
        and len(set(cols)) == len(cols)
        and all(0 <= j < len(events[0].states[()]) for j in cols),
        "Columns",
    )
    nominal = tuple(sum(e.states[()][j] for e in events) for j in cols)
    require(all(nominal), "A nominal tie has no sign")
    orient = tuple(1 if t > 0 else -1 for t in nominal)
    margins = tuple(map(abs, nominal))
    groups = {}
    rhs = tuple(-t for t in margins) if protect else margins
    for e in events:
        if len(e.states) == 1:
            continue
        impact = {
            s: tuple(
                sign * (e.states[()][j] - row[j]) for j, sign in zip(cols, orient, strict=True)
            )
            for s, row in e.states.items()
        }
        if protect:
            # Each comparison must survive even its own worst remaining release pattern.
            worst = tuple(map(max, zip(*impact.values())))
            rhs = add(rhs, worst)

            def residual(fixed):
                return tuple(
                    map(max, zip(*(v for late, v in impact.items() if set(fixed).isdisjoint(late))))
                )

            impact = {s: sub(worst, residual(s)) for s in e.states}
        groups[e.name] = impact
    return Cover(rhs, groups, nominal)


def achieved(p, files):
    """Amount above each threshold. Strictly positive in every column is feasible."""
    chosen = set(files)
    require(len(chosen) == len(files), "Repeated file")
    gains = tuple(-t for t in p.rhs)
    for opts in p.groups.values():
        ids = set().union(*opts)
        take = tuple(sorted(ids & chosen))
        gains = add(gains, opts[take])
        chosen.difference_update(ids)
    require(not chosen, "Unknown or ineligible file")
    return gains


def single(p, j):
    """Exact one-column optimum, including multiple-file episodes."""
    best = {0: 0}
    simple = []
    for states in p.groups.values():
        if len(states) == 2:
            v = max(g[j] for g in states.values())
            if v:
                simple.append(v)
            continue
        nxt = {}
        for s, v in states.items():
            for cost, old in best.items():
                c = cost + len(s)
                nxt[c] = max(nxt.get(c, old + v[j]), old + v[j])
        best = nxt
    total = 0
    optimum = None
    for k, change in enumerate([0] + sorted(simple, reverse=True)):
        total += change
        for extra, value in best.items():
            if total + value > p.rhs[j] and (optimum is None or k + extra < optimum):
                optimum = k + extra
        if optimum is not None and k >= optimum:
            break
    return optimum


def required(rhs, groups):
    # Tighten strict thresholds to the first reachable lattice point.
    step = [0] * len(rhs)
    for states in groups.values():
        for files, vector in states.items():
            if files and max(vector) > 0:
                for j, n in enumerate(vector):
                    step[j] = gcd(step[j], n)
    return tuple((x // (g or 1) + 1) * (g or 1) for x, g in zip(rhs, step, strict=True))


def _exclude(rhs, groups, budget, cert):
    """Prove there is no feasible choice of at most budget files."""
    if budget < 0:
        require(cert == "over", "Expected budget exhaustion")
        return 1
    if "branch" in cert:
        require(set(cert) == {"branch", "cases"}, "Unknown proof fields")
        name = cert["branch"]
        rest = groups.copy()
        states = rest.pop(name)
        require(type(cert["cases"]) is list and len(states) == len(cert["cases"]), "Missing branch")
        return sum(
            _exclude(sub(rhs, states[s]), rest, budget - len(s), child)
            for s, child in zip(sorted(states), cert["cases"], strict=True)
        )
    require(set(cert) == {"price", "weights"}, "Malformed lower bound")
    w, price = cert["weights"], cert["price"]
    require(
        type(price) is int
        and price >= 0
        and type(w) is list
        and len(w) == len(rhs)
        and sum(w)
        and all(type(x) is int and x >= 0 for x in w),
        "Weights must be nonnegative, integral and not all zero",
    )
    # We can discard actions with no positive gain. Reachable sums lie on a lattice.
    # For each episode, pay price per file and take its best net gain.
    limit = price * budget + sum(
        max(dot(w, gain) - price * len(files) for files, gain in states.items())
        for states in groups.values()
    )
    require(
        limit < dot(w, rhs) + sum(w) or limit < dot(w, required(rhs, groups)),
        "Lower bound does not certify this budget",
    )
    return 1


def verify(p, certificate):
    """A solver's status or a floating-point gap is never accepted as a proof."""
    require(set(certificate) == {"witness", "exclude"}, "Incomplete certificate")
    witness = certificate["witness"]
    if witness is None:
        k = None
        ceiling = sum(max(map(len, opts)) for opts in p.groups.values())
        gains = None
    else:
        require(type(witness) is list and witness == sorted(witness), "File list")
        gains = achieved(p, witness)
        require(min(gains) > 0, "Witness does not clear every comparison")
        k = len(witness)
        ceiling = k - 1
    leaves = _exclude(p.rhs, p.groups, ceiling, certificate["exclude"])
    return dict(minimum=k, strict_margins=gains, leaves=leaves)


def shortest_episode(events, cols):
    """One continuous full-cap interruption. Days include weekends and gaps."""
    check_episodes(events)
    initial = [sum(e.states[()][j] for e in events) for j in cols]
    require(all(initial), "No sign at zero")
    signs = [1 if s > 0 else -1 for s in initial]
    prefix = [[0] * len(cols)]
    counts = [0]
    for e in events:
        all_late = max(e.states, key=len)
        diff = [
            s * (e.states[()][j] - e.states[all_late][j]) for s, j in zip(signs, cols, strict=True)
        ]
        prefix.append(add(prefix[-1], diff))
        counts.append(counts[-1] + len(all_late))
    rhs = tuple(map(abs, initial))
    for length in range(1, len(events) + 1):
        for start in range(len(events) - length + 1):
            end = start + length
            if all(a - b > t for a, b, t in zip(prefix[end], prefix[start], rhs, strict=True)):
                return dict(
                    days=length,
                    first=events[start].name,
                    last=events[end - 1].name,
                    reports=counts[end] - counts[start],
                )
    return dict(days=None, first="", last="", reports=None)
