"""Recalibrate on 2024 and replay identical dated files across all calls."""

import csv
import hashlib
from types import SimpleNamespace
import numpy as np

STORM = ["Bulletin", "Risk", "History", "Risk+wind"]
FLARE = ["Latest", "Ridge", "Boost", "MLP", "Ridge+SUVI"]
YEARS = (2025, 2026)


def save(folder, name, rows):
    with (folder / (name + ".csv")).open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def check(actual, expected, name):
    if not np.array_equal(actual, expected):
        raise ValueError(f"{name} mismatch: got {actual}, expected {expected}")


def read(banks, name, year):
    with np.load(banks / f"{name}{year}.npz", allow_pickle=False) as z:
        p = SimpleNamespace(**dict(z))
    p.n = len(p.t)
    p.year = year
    if name == "storm":
        p.key = np.array(
            [
                int(hashlib.sha256(f"pre-0-{lead}-{t}".encode()).hexdigest()[:12], 16)
                for lead in (24, 48)
                for t in p.t
            ]
        ).reshape(2, p.n)
        p.issue = p.prob[:, 0].reshape(2, p.n, 4)
        p.day = p.t.astype("U10").astype("datetime64[D]").astype(int)
        p.day -= p.day.min()
        p.active = np.flatnonzero(p.label)
    return p


def calibrate(p, budget):
    valid = p.label == 0
    if budget == 90:
        valid &= (p.ids[:, 0] >= 0).reshape(2, -1).any(0)
    quiet = np.flatnonzero(valid)
    check(len(quiet), {127: 2559, 90: 1805}[budget], "quiet targets")
    result = np.empty((2, 4), float), np.empty((2, 4), np.int64)
    for j in range(4):
        scores = p.issue[:, :, j]
        order = [quiet[np.lexsort((-h[quiet], -x[quiet]))] for x, h in zip(scores, p.key)]
        # Advance one lead at a time. A target hit by both leads costs only one slot.
        seen = set()
        last = [None, None]
        for k, i in enumerate(np.stack(order, axis=1).ravel()):
            last[k % 2] = i
            seen.add(i)
            if len(seen) == budget:
                break
        for lead, i in enumerate(last):
            result[0][lead, j] = scores[lead, i]
            result[1][lead, j] = p.key[lead, i]
    return result


def flags(p, cut):
    score, tie = cut
    prob = p.prob.reshape(2, p.n, 5, 4)
    return (prob > score[:, None, None, :]) | (
        (prob == score[:, None, None, :]) & (p.key[:, :, None, None] >= tie[:, None, None, :])
    )


def events(p, gap):
    # Never bridge a quiet bin for contiguous storms. A group needs 24 quiet hours to end.
    t = p.active
    starts = np.r_[0, 1 + np.flatnonzero((np.diff(t) - 1) * 3 >= max(3, gap))]
    begin = t[starts]
    age = 3 * (t - np.repeat(begin, np.diff(np.r_[starts, len(t)])))
    strong = np.logical_or.reduceat(p.strong[t], starts)
    return starts, begin, age, strong


def summarize(p, alerts, gap, first):
    starts, begin, age, strong = events(p, gap)
    lead = np.array([24, 48])[:, None] - age
    if first:
        lead[:, age != 0] = -1
    hours = np.maximum.reduceat((alerts[:, p.active] * lead[:, :, None]).max(0), starts, axis=0)
    hit = hours >= 12
    costs = 3 * ((p.label == 0)[:, None] & alerts.any(0))
    daily = np.zeros((p.day.max() + 1, 4), int)
    np.add.at(daily, p.day[begin], 48 * hit)
    np.add.at(daily, p.day, -costs)
    return begin, np.where(hit, hours, 0), costs.sum(0), daily, strong


def table9(out, valid, windows):
    validation, rows, trace, timeline = [], [], [], []
    costs = {}
    for budget in (127, 90):
        cut = calibrate(valid, budget)
        costs[budget] = cut
        a = flags(valid, cut)[:, :, 0]
        _, lead, fee, _, _ = summarize(valid, a, 0, False)
        check(fee, [3 * budget] * 4, "validation false hours")
        brier = ((valid.issue - valid.label[None, :, None]) ** 2).mean((0, 1))
        best = np.lexsort((brier, -(lead > 0).sum(0)))[0]
        check([brier.argmin(), best], [1, 1 if budget == 127 else 3], "model selection")
        for j, m in enumerate(STORM):
            validation.append(
                dict(
                    budget=budget,
                    model=m,
                    brier=brier[j],
                    hits=(lead[:, j] > 0).sum(),
                    cut24=cut[0][0, j],
                    cut48=cut[0][1, j],
                    tie24=cut[1][0, j],
                    tie48=cut[1][1, j],
                )
            )
    save(out, "validation", validation)
    draws = []
    for p in windows:
        p.bits = {b: flags(p, c) for b, c in costs.items()}
        n = p.day.max() + 1
        rng = np.random.default_rng(381000 + p.year)
        idx = rng.integers(n, size=(5000, (n + 26) // 27))
        dates = (idx[:, :, None] + np.arange(27)).reshape(5000, -1)[:, :n] % n
        draws.append(
            np.bincount(
                (dates + np.arange(5000)[:, None] * n).ravel(), minlength=n * 5000
            ).reshape(5000, n)
        )
    for gap in (0, 24):
        for first in (False, True):
            rule = "first" if first else "any"
            paired, diff, count, fee = [], 0, 0, 0
            for p, weights in zip(windows, draws):
                a = p.bits[90][:, :, 0]
                begin, lead, f, daily, strong = summarize(p, a, gap, first)
                count += len(begin)
                paired.append(lead[:, [1, 3]])
                fee += f[[1, 3]]
                diff += weights @ (daily[:, 3] - daily[:, 1])
                for start, h, s in zip(begin, lead, strong):
                    trace.append(
                        dict(
                            gap_h=gap,
                            target=rule,
                            onset=p.t[start],
                            strong=int(s),
                            risk_h=h[1],
                            wind_h=h[3],
                        )
                    )
                if not first:
                    st, _, _, _ = events(p, gap)
                    for i, t in enumerate(begin):
                        z = p.active[st[i] : st[i + 1] if i + 1 < len(st) else None]
                        for j in (1, 3):
                            for k, offset in zip(*np.where(a[:, z, j])):
                                target = z[offset]
                                notice = 24 * (1 + k) - 3 * (target - t)
                                stamp = np.datetime64(p.t[target][:13]) - np.timedelta64(
                                    24 * (1 + k), "h"
                                )
                                timeline.append(
                                    dict(
                                        gap_h=gap,
                                        model=STORM[j],
                                        onset=p.t[t],
                                        issued_utc=str(stamp),
                                        target=p.t[target],
                                        notice_h=notice,
                                    )
                                )
            left, right = (np.vstack(paired) > 0).T
            value = int(fee[0] - fee[1] + 48 * (right.sum() - left.sum()))
            low, high = np.quantile(diff, [0.025, 0.975])
            rows.append(
                dict(
                    gap_h=gap,
                    target=rule,
                    events=count,
                    risk=left.sum(),
                    wind=right.sum(),
                    lost=(left & ~right).sum(),
                    gained=(~left & right).sum(),
                    false_risk_h=fee[0],
                    false_wind_h=fee[1],
                    value_h=value,
                    low=round(low, 3),
                    high=round(high, 3),
                )
            )
    save(out, "table9", rows)
    save(out, "storm_events", trace)
    save(out, "alerts", timeline)
    check(
        [
            [r[k] for k in ("events", "risk", "wind", "false_risk_h", "false_wind_h", "value_h")]
            for r in rows
        ],
        [
            [104, 22, 15, 765, 489, -60],
            [104, 17, 13, 765, 489, 84],
            [59, 18, 13, 765, 489, 36],
            [59, 10, 7, 765, 489, 132],
        ],
        "Table 9",
    )
    np.testing.assert_allclose(
        [[r["low"], r["high"]] for r in rows],
        [[-351, 207], [-198.075, 324], [-204, 258], [-141.075, 360]],
        atol=1e-6,
    )
    print("Table 9    net hours", [r["value_h"] for r in rows], flush=True)
