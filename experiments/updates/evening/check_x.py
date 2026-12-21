"""Reconstruct D5 rows from packet dates and compare losses, timing identities and interval endpoints."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import csv
import json
import math
from hashlib import sha256
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
DAY = timedelta(days=1)
TIMES = ("E3", "M2", "P2", "E2", "M1", "P1", "E1")
NAMES = ("all", "twice", "evening")
RANGE = range(7)
AUDIT = Counter()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def load(p):
    with p.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def compare(row, given):
    for name, x in given.items():
        if x is None:
            require(not row.get(name), ("Expected blank", name, row))
        elif isinstance(x, (int, np.integer)):
            require(row[name] == str(x), ("Count", name, x, row))
        else:
            require(
                math.isclose(float(row[name]), x, abs_tol=6e-13, rel_tol=6e-12),
                ("Number", name, x, row),
            )
        AUDIT["verified_fields"] += 1


def ts(s):
    return datetime.fromisoformat(s.removesuffix("Z"))


def by_day():
    seen = defaultdict(dict)
    for r in load(HERE.parent / "decade/messages.csv"):
        if r["state"] == "chosen" and r["radio"] == "ok":
            at = ts(r["scheduled_utc"])
            for lag in (1, 2):
                d = (at + lag * DAY).replace(hour=0, minute=0)
                if 2013 <= d.year <= 2022:
                    seen[d][at] = (
                        max(ts(r["wmo_utc"]), ts(r["issued_utc"])),
                        int(r["r3_day" + str(lag)]),
                    )
    for r in load(HERE.parent / "flare/forecasts.csv"):
        if r["archive"] == "iem" and r["r3_pct"]:
            seen[ts(r["target_utc"])][ts(r["scheduled_utc"])] = (
                max(ts(r["archive_utc"]), ts(r["issued_utc"])),
                int(r["r3_pct"]),
            )
    editions = defaultdict(list)
    for r in load(HERE / "editions.csv"):
        if not r["x1"]:
            continue
        t = ts(r["issued_utc"])
        m = ts(r["wmo_utc"])
        editions[r["product"], t.replace(hour=22, minute=0)].append(
            (
                max(m, t),
                m,
                t,
                r["sha256"],
                int(r["occurrence"]),
                tuple(int(r["x" + str(j)]) for j in range(1, 4)),
            )
        )
    return seen, editions


def chronology(series, pil, variant, sky, editions):
    every = np.full((len(series), 7), -1, dtype=int)
    direct = every.copy()
    complete = every.copy()
    hold = every.copy()
    exact = np.full((len(series), 3, 3), -1, dtype=int)
    for i, d in enumerate(series):
        offered = dict(sky[d])
        slots = []
        for j in (3, 2, 1):
            day = d - j * DAY
            if j < 3:
                slots.extend([day + timedelta(hours=h, minutes=30) for h in (0, 12)])
            stamp = day + timedelta(hours=22)
            slots.append(stamp)
            rows = sorted(editions[pil, stamp])
            if not rows:
                continue
            first = rows[0]
            if variant == "latest":
                valid = [a for a in rows if a[0] <= stamp + timedelta(minutes=30)]
                if valid:
                    first = next(a for a in valid if a[0] == valid[-1][0])
            if variant == "filtered" and (
                first[2] < stamp - timedelta(hours=1)
                or abs(first[1] - first[2]) > timedelta(hours=1)
            ):
                continue
            offered[stamp] = first[0], first[-1][j - 1]
        require(len(slots) == 7 and set(offered).issubset(slots), "Source clock")
        for k, t in enumerate(slots):
            cut = t + timedelta(minutes=30 if t.hour == 22 else 5)
            if t in offered:
                every[i, k] = offered[t][1]
            passed = sorted(s for s, (time, _) in offered.items() if max(time, s) <= cut)
            if t in passed:
                direct[i, k] = offered[t][1]
            if passed:
                complete[i, k] = slots.index(passed[-1])
                if t == passed[-1]:
                    passed.pop()
                if passed:
                    hold[i, k] = slots.index(passed[-1])
            AUDIT["cycle_decisions"] += 1
        for k in range(3):
            midnight = d - (2 - k) * DAY
            eligible = sorted(s for s, (time, _) in offered.items() if max(s, time) < midnight)
            for col, kind in enumerate((None, False, True)):
                options = [s for s in eligible if kind is None or ((s.hour == 22) == kind)]
                if options:
                    exact[i, k, col] = slots.index(options[-1])
                AUDIT["midnight_services"] += 1
    return every, direct, complete, hold, exact


def supports(days):
    batches = {
        "2013-19": (2013, 2019),
        "2020-22": (2020, 2022),
        "2023-25": (2023, 2025),
        "2026": (2026, 2026),
    }
    for k, (start, end) in batches.items():
        idx = [j for j, d in enumerate(days) if start <= d.year <= end]
        for skip in (0, 3):
            yield k, skip, np.array(idx[skip:])
    for year in range(2013, 2026):
        yield str(year), 0, np.array([j for j, d in enumerate(days) if d.year == year])


def intervals(days, ids, rows):
    # Consecutive chronological ranges. Resample in integer arithmetic at block level.
    starts = [0]
    label = lambda d: (d.year, (d.timetuple().tm_yday - 1) // 28)
    for j in range(1, len(ids)):
        if label(days[ids[j]]) != label(days[ids[j - 1]]):
            starts.append(j)
    count = Counter(days[ids[j]].year for j in starts)
    rng = np.random.default_rng(172201)
    draws = np.hstack(
        [rng.multinomial(c, [1 / c] * c, 10000) for _, c in sorted(count.items())]
    ).astype("float64")
    sums = np.add.reduceat(np.vstack([vec for _, vec in rows]), starts, axis=1)
    first = sums[::3] @ draws.T
    second = sums[1::3] @ draws.T
    third = np.count_nonzero(sums[2::3], axis=1)
    for j, (r, _) in enumerate(rows):
        valid = second[j] > 0
        k = int(valid.sum())
        if third[j] >= 2 and k >= 9500:
            quantiles = np.percentile(first[j, valid] / second[j, valid], [2.5, 97.5]) / 10000
            lo, hi = quantiles
            AUDIT["intervals"] += 1
        else:
            lo = hi = None
        compare(r, dict(changed_blocks=third[j], valid_draws=k, low=lo, high=hi))


def losses(r, u, v, changed_source, truth):
    y, other, missing = truth.T
    direct = (u != -1) & (v != -1)
    changed = (u != v) & direct
    left = (u - 100 * y) ** 2
    right = (v - 100 * y) ** 2
    delta = np.where(direct, left - right, 0)
    count = int(direct.sum())
    compare(
        r,
        dict(
            days=len(u),
            positive=y.sum(),
            events=y[direct].sum(),
            n=count,
            changes=changed.sum(),
            source_changes=np.count_nonzero(changed_source & direct),
            improve=np.count_nonzero(delta < 0),
            worsen=np.count_nonzero(delta > 0),
            equal_after_change=np.count_nonzero((delta == 0) & changed),
            ambiguous=missing[direct].sum(),
            affected=missing[changed].sum(),
            signed_sum=delta.sum(),
        ),
    )
    if count:
        alternate = (u - 100 * other) ** 2 - (v - 100 * other) ** 2
        flipped = (u - 100 + 100 * y) ** 2 - (v - 100 + 100 * y) ** 2
        lo = np.where(missing, np.minimum(delta, flipped), delta)
        hi = np.where(missing, np.maximum(delta, flipped), delta)
        avg = lambda z: np.sum(z[direct]) / (10000 * count)
        compare(
            r,
            dict(
                mean_a=avg(100 * u),
                mean_b=avg(100 * v),
                mean_abs_change=avg(abs(u - v) * 100),
                a_brier=avg(left),
                b_brier=avg(right),
                delta=avg(delta),
                scaled_delta=avg(alternate),
                minimum=avg(lo),
                maximum=avg(hi),
            ),
        )
    else:
        compare(
            r,
            {
                name: None
                for name in (
                    "mean_a",
                    "mean_b",
                    "mean_abs_change",
                    "a_brier",
                    "b_brier",
                    "delta",
                    "scaled_delta",
                    "minimum",
                    "maximum",
                )
            },
        )
    return r, np.stack((delta, direct, changed))


def validate(result):
    dataset = {}
    for name in ("cycles", "midnight", "coverage"):
        for row in load(result / (name + ".csv")):
            key = tuple(row[k] for k in ("product", "choice", "period", "skip", "slot")) + (
                row.get("study", "count"),
            )
            require(key not in dataset, "Repeated row")
            dataset[key] = row
    obs = load(HERE.parent / "decade/data/days.csv") + load(HERE.parent / "flare/data/days.csv")
    days = [ts(r["target_utc"]) for r in obs]
    require(days == [datetime(2013, 1, 1) + DAY * k for k in range(5021)], "Calendar")
    y = np.array(
        [[int(r["flux"]), int(r.get("scale", r["flux"])), int(r["uncertain"])] for r in obs]
    )
    service, packets = by_day()
    for pil in ("DAYDSF", "DAYPRE"):
        for variant in ("first", "filtered", "latest"):
            forecasts, new, post, omit, exact = chronology(days, pil, variant, service, packets)
            for period, skip, ids in supports(days):
                obs = y[ids]
                key = (pil, variant, period, str(skip))
                records = []

                def get(source):
                    return np.where(source < 0, 5, forecasts[ids, source])

                def compare_services(tag, s, lhs, r):
                    records.append(
                        losses(dataset.pop(key + (s, tag)), get(lhs), get(r), lhs != r, obs)
                    )

                for i, name in enumerate(TIMES):
                    c = post[ids, i]
                    z = omit[ids, i]
                    prev = post[ids, i - 1] if i else np.full(len(ids), -1)
                    on = c == i
                    have = forecasts[ids, i] >= 0
                    compare(
                        dataset.pop(key + (name, "count")),
                        dict(
                            days=len(ids),
                            available=have.sum(),
                            eligible=on.sum(),
                            late=(have & ~on).sum(),
                            carry=((~on) & (c >= 0)).sum(),
                            fallback=(c < 0).sum(),
                            positive=obs[:, 0].sum(),
                            direct_positive=obs[on, 0].sum(),
                        ),
                    )
                    compare_services("chronological", name, c, prev)
                    compare_services("new_slot", name, c, z)
                    compare_services("delayed", name, z, prev)
                    total, a, b = [int(x[0]["signed_sum"]) for x in records[-3:]]
                    require(total == a + b, "Wrong timing decomposition")
                    AUDIT["identities"] += 1
                    if i:
                        for stage in ["direct", "triple"] if i in (3, 4) else ["direct"]:
                            mask = (
                                (new[ids, 2:5] != -1).all(axis=1)
                                if stage == "triple"
                                else np.ones(len(ids), bool)
                            )
                            a = np.where(mask, new[ids, i], -1)
                            b = np.where(mask, new[ids, i - 1], -1)
                            records.append(
                                losses(dataset.pop(key + (name, stage)), a, b, mask, obs)
                            )
                for j, h in enumerate(("72", "48", "24")):
                    for c, name in enumerate(NAMES):
                        selected = exact[ids, j, c]
                        stats = Counter(selected)
                        count = dataset.pop(key + (name + "-" + h, "count"))
                        compare(
                            count,
                            dict(
                                days=len(ids),
                                fallback=stats[-1],
                                positive=obs[:, 0].sum(),
                                eligible=len(ids) - stats[-1],
                                direct_positive=obs[selected != -1, 0].sum(),
                                **{s: stats[i] for i, s in enumerate(TIMES)},
                            ),
                        )
                    for a, b in ((0, 1), (0, 2), (2, 1)):
                        compare_services(
                            NAMES[a] + "-" + NAMES[b], h, exact[ids, j, a], exact[ids, j, b]
                        )
                intervals(days, ids, records)
    require(not dataset, "Extra table row")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("tables", type=Path)
    p.add_argument("report", type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        validate(a.tables)
    audit = dict(
        status="passed",
        checks=dict(AUDIT),
        files={s.name: sha256(s.read_bytes()).hexdigest() for s in sorted(a.tables.glob("*.csv"))},
    )
    with a.report.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(audit, indent=2) + "\n")
    print(audit["checks"])
