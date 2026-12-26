"""As-of evaluation frames. Prediction and target paths are separate."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date
import numpy as np
from issue import daily
from records import (
    HERE,
    DAY,
    ISO,
    GATES,
    check,
    parse,
    sha,
    load,
    manifest,
    source_data,
)
from outages import additive, worst_association, solve, iid_interval

SEAL = "70bd197e70e8bb2ec80d5283ae41a8fb125f8770eab9564d3a9aa9cf4b2b0264"
DEPTH = 13


def evidence(folder):
    pin = load(HERE / "seal.json")
    check(sha((HERE / "seal.json").read_bytes()) == SEAL, "candidate record")
    for f, h in pin["files"].items():
        check(sha((HERE / f).read_bytes()) == h, f)
    check(sha((HERE / "inputs.json").read_bytes()) == pin["inputs"], "input list")
    items = manifest(folder)
    del items["issued.json"]
    check(load(folder / "issued.json") == items == pin["candidates"], "candidate seal")
    return list(parse((folder / "candidates.csv").read_bytes()))


def outcomes():
    return list(daily(parse(source_data(["INDO.csv"])["INDO.csv"])))


@dataclass(frozen=True)
class Use:
    day: date
    target: date
    h: int
    candidates: tuple
    em: int
    alternative: int
    key: int
    y: int | None

    @property
    def fresh(self):
        return bool(self.candidates) and self.candidates[0][0] == self.day

    @property
    def earlier(self):
        return self.candidates[int(self.fresh) :]

    @property
    def old(self):
        return self.earlier[0][1] if self.earlier else self.em

    @property
    def first(self):
        return self.candidates[0][1] if self.candidates else self.em


def frame(rows, daily_records, start, stop, asof=None):
    """A calendar is chosen using only issue dates, before looking up any feedback."""
    end = stop if not asof else min(stop, ISO(asof[:10]) - 20 * DAY)
    check(end == stop and start < stop, "feedback embargo")
    chosen = [r for r in rows if str(start) <= r["day"] < str(end)]
    seen = {
        r["day"]: r["peak"]
        for r in daily_records
        if r["ready"] and (asof is None or r["ready"] <= asof)
    }
    if asof:
        check(
            all(
                r["ready"] <= asof
                for r in daily_records
                if r["day"] < end + 13 * DAY and r["ready"]
            ),
            "unavailable feedback in earlier period",
        )
        check(
            all(r["deadline"] < asof and r["target"] < asof[:10] for r in chosen),
            "future row",
        )
    answer = []
    for r in chosen:
        pos = tuple(
            (ISO(s[:10]), int(s.split("=")[1])) for s in r["history"].split("|") if s
        )
        u = Use(
            ISO(r["day"]),
            ISO(r["target"]),
            int(r["lead"]),
            pos,
            int(r["fallback_mw"]),
            int(r["alt_mw"]),
            int(r["key_mw"]),
            seen.get(ISO(r["target"])),
        )
        check(
            u.old == int(r["lagged_mw"]) and u.fresh == bool(r["publication"]),
            "candidate contract",
        )
        answer.append(u)
    check(len(answer) == (end - start).days * 12, "complete decision roster")
    match = {
        str(r["day"])
        for r in daily_records
        if r["peak"] != "" and (not asof or r["ready"] <= asof)
    }
    check(
        all((u.y is not None) == (str(u.target) in match) for u in answer),
        "label coverage",
    )
    return answer


def transform(policy, lead, old, now):
    if policy == 50:
        return old + now
    return 2 * (now if policy >= lead else old)


def visits(chain, em, positions):
    end = None
    values = []
    for day, mw in chain:
        values.append(mw)
        if day not in positions:
            break
        if end is None:
            end = positions[day]
        check(
            positions[day] == end + 1 - len(values), "non-contiguous suppressed history"
        )
    else:
        values.append(em)
    return end, values


def changes(end, values, f, c):
    if end is not None:
        last = f(values[0])
        for i, v in enumerate(values[1:]):
            now = f(v)
            c[end, i] += now - last
            last = now


@dataclass(frozen=True)
class Board:
    ids: tuple
    count: int
    ref: int
    nominal: int
    transient: np.ndarray
    permanent: np.ndarray

    @property
    def gain(self):
        return self.ref - self.nominal

    def month(self):
        return worst_association(self.transient, [str(d)[:7] for d in self.ids])

    def instant(self):
        return additive(self.transient.sum(axis=1))

    def robust(self, k=None, trace=False):
        return solve(self.permanent, k, trace)

    def expectation(self, percent):
        n, d = iid_interval(self.permanent, percent)
        return self.nominal * d + n, d


def boards(uses, menu=GATES, shared=False):
    """Integer half MW. Coefficients of loss increase, ordered by end batch and depth."""
    ids = tuple(sorted({r.day for r in uses if r.fresh}))
    positions = {d: i for i, d in enumerate(ids)}
    fresh = np.zeros((len(ids), 12), dtype=np.int64)
    mid = np.zeros_like(fresh)
    perm = np.zeros((12, len(ids), DEPTH), dtype=np.int64)
    blend = np.zeros((len(ids), DEPTH), dtype=np.int64)
    alt = np.zeros_like(blend)
    ref = count = 0
    check(len(ids) > 0 and (not shared or tuple(menu) == (13,)), "service choice")
    mix = 50 in menu
    for u in uses:
        if u.y is None:
            continue
        count += 1
        old, y, j = u.old, u.y, u.h - 2
        ref += 2 * abs(old - y)
        if u.fresh:
            i = positions[u.day]
            fresh[i, j] = 2 * (abs(old - y) - abs(u.first - y))
            if mix:
                mid[i, j] = 2 * abs(old - y) - abs(u.first + old - 2 * y)
        end, v = visits(u.candidates, u.em, positions)
        changes(end, v, lambda a, y=y: 2 * abs(a - y), perm[j])
        if mix:
            changes(end, v, lambda a, t=2 * y - old: abs(a - t), blend)
        if shared:
            i, b = visits(u.earlier, u.em, positions)
            changes(i, b, lambda a, y=y: 2 * abs(a - y), alt)
    check(count > 0, "no verifications")
    out = {}
    for gate in menu:
        if gate == 50:
            tr = mid
            c = blend
        else:
            r = max(0, gate - 1)
            tr = fresh.copy()
            tr[:, r:] = 0
            c = perm[:r].sum(0) - alt
        out[gate] = Board(ids, count, ref, ref - int(tr.sum()), tr, c)
    return out


def actual(uses, removed, policy=13, contract="P"):
    """Slow path from ordered forecasts with no compiled loss increments.
    For shared faults returns the change against the damaged reference."""
    total = baseline = 0
    for u in uses:
        if u.y is None:
            continue
        older = u.old
        if contract == "P" or contract == "shared":
            now = next((v for d, v in u.candidates if d not in removed), u.em)
            if contract == "shared":
                older = next((v for d, v in u.earlier if d not in removed), u.em)
        elif contract == "T":
            now = older if u.day in removed else u.first
        else:
            raise ValueError(contract)
        total += abs(transform(policy, u.h, older, now) - 2 * u.y)
        baseline += 2 * abs(older - u.y)
    return total - baseline


def missing(uses, contract, lower=None):
    lost = defaultdict(list)
    bound = 0
    for u in uses:
        if u.y is not None:
            continue
        lost[u.target].append((u.old, u.first))
        opts = [v for d, v in u.candidates] + [u.em]
        if contract == "T":
            bound += abs(u.first - u.old)
        elif contract == "shared":
            bound += max(opts) - min(opts)
        else:
            bound += max(abs(a - u.old) for a in opts)
    lo = hi = 0
    for t, pairs in lost.items():
        origin = (lower or {}).get(t, 0)
        levels = {origin} | {z for pair in pairs for z in pair if z >= origin}
        v = [sum(abs(y - a) - abs(y - b) for a, b in pairs) for y in levels]
        lo += min(v)
        hi += max(v)
    return dict(
        gap_days=len(lost),
        unverified=sum(map(len, lost.values())),
        min_gain2=lo * 2,
        max_gain2=hi * 2,
        radius2=bound * 2,
    )
