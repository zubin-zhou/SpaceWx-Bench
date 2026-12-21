"""Score the two-center Ap replay and compute sharp delays for one dispatch per issue."""

import argparse
from datetime import date
import json
from pathlib import Path
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from fetch import digest, need
from history import specifications, retained
from route import PERIODS, design, days

AP = [
    0,
    2,
    3,
    4,
    5,
    6,
    7,
    9,
    12,
    15,
    18,
    22,
    27,
    32,
    39,
    48,
    56,
    67,
    80,
    94,
    111,
    132,
    154,
    179,
    207,
    236,
    300,
    400,
]
KCODE = {round(i * 10 / 3): a for i, a in enumerate(AP)}
SEED = 142698
TIMES = ["2345", "0000"]
AMOUNTS = [1, 5, 15]


def observations(root):
    daily = {}
    for name, h in specifications()["indices"].items():
        b = retained(name, (root / name).read_bytes())
        need(digest(b) == h, "WDC identity")
        year = int(name[6:10])
        for line in b.splitlines():
            if not line or line.startswith(b"#"):
                continue
            day = date(year, int(line[2:4]), int(line[4:6]))
            need(int(line[:2]) == year % 100 and day not in daily, "WDC date")
            k = [int(line[i : i + 2]) for i in range(12, 28, 2)]
            a = [int(line[i : i + 3]) for i in range(31, 55, 3)]
            value = int(line[55:58])
            need([KCODE[j] for j in k] == a and abs(sum(a) / 8 - value) <= 0.5, "WDC consistency")
            daily[day] = (value, max(k) >= 50)
    need(len(daily) == (date(2026, 10, 1) - date(2010, 1, 1)).days, "Missing WDC")
    return daily


def sealed(folder):
    frozen = (folder / "seal.json").read_bytes()
    need(
        digest(frozen) == "a03b7cbcf257b5ddcd34c94ff49fbd032d6e0d7fb9bea732b35fca655586b7f4",
        "Unrecognized decision seal",
    )
    proof = json.loads(frozen)
    need(all(proof["inputs"][k] == v for k, v in design().items()), "Design")
    for name in ["issues.csv", "decisions.csv"]:
        need(digest((folder / name).read_bytes()) == proof["files"][name], "Seal")
    roster = pd.read_csv(folder / "issues.csv", dtype={"period": str})
    decisions = pd.read_csv(folder / "decisions.csv", dtype={"period": str, "deadline": str})
    need(
        len(roster) == proof["issues"] == 18345 and len(decisions) == proof["decisions"] == 44904,
        "Schedule",
    )
    need(not roster.duplicated(["target", "days"]).any(), "Duplicate issue")
    need(
        not decisions.duplicated(["target", "days", "clock", "deadline"]).any(),
        "Duplicate decision",
    )
    return roster, decisions


def weights(dates):
    # Sample the calendar prior to masking any forecasts or conditioning on storm days.
    idx = pd.DatetimeIndex(dates)
    b = idx.year * 100 + (idx.dayofyear - 1) // 28
    levels, code = np.unique(b, return_inverse=True)
    rng = np.random.default_rng(SEED)
    pieces = []
    for year in sorted(set(idx.year)):
        k = (levels // 100 == year).sum()
        pieces.append(rng.multinomial(k, [1 / k] * k, size=10000))
    return code, np.column_stack(pieces).astype(float)


def bounds(data, valid):
    if not valid:
        return np.nan, np.nan
    return np.quantile(data, [0.025, 0.975])


def policy(cur, prev, backup):
    immediate = np.where(np.isfinite(cur), cur, backup)
    used = ~np.isfinite(cur) & np.isfinite(prev)
    reuse = np.where(used, prev, immediate)
    return immediate, reuse, used


def diff(aa, bb, n):
    return np.sqrt(bb / n) - np.sqrt(aa / n)


def compare(y, cur, prev, alt, mask, plan):
    a, b, use = policy(cur, prev, alt)
    code, w = plan
    blocks = w.shape[1]
    need(np.isfinite(a).all() and np.isfinite(b).all(), "Incomplete service")
    changed = mask & (a != b)
    which = (np.abs(y - b) < np.abs(y - a)) & changed
    worse = (np.abs(y - b) > np.abs(y - a)) & changed
    left = np.abs(y - a) * mask
    right = np.abs(y - b) * mask
    u = left**2
    v = right**2
    n = int(mask.sum())
    m = int(changed.sum())
    a2 = u.sum()
    b2 = v.sum()
    k = np.unique(code[changed]).size
    fixed = dict(
        n=n,
        reused=int((mask & use).sum()),
        changed=m,
        better=int(which.sum()),
        worse=int(worse.sum()),
        tied=int((changed & ~which & ~worse).sum()),
        net_squares=int(b2 - a2),
        net_absolute=int(right.sum() - left.sum()),
        blocks=blocks,
        active=int(k),
    )
    ds = [
        "rmse_immediate",
        "rmse_reuse",
        "rmse_difference",
        "lower",
        "upper",
        "delete_min",
        "delete_max",
        "mae_immediate",
        "mae_reuse",
        "mae_difference",
        "mae_low",
        "mae_high",
        "delete_day_min",
        "delete_day_max",
        "most_influential_removal",
        "max_day_shift",
    ]
    if not n:
        return dict(**fixed, nonempty=0, **{key: np.nan for key in ds})

    def group(q):
        return np.bincount(code, weights=q, minlength=blocks)

    groups = np.array([group(q) for q in (mask, u, v, right - left)]).T
    draws = w @ groups
    nn, sq_a, sq_b, abs_d = draws[draws[:, 0] > 0].T
    valid = m >= 5 and k >= 3 and len(nn) >= 9500
    low, high = bounds(diff(sq_a, sq_b, nn), valid)
    l2, h2 = bounds(abs_d / nn, valid)
    without = groups.sum(axis=0) - groups
    n1, U, V, _ = without[without[:, 0] > 0].T
    dropped = diff(U, V, n1)
    leave = diff(a2 - u[mask], b2 - v[mask], n - 1) if n > 1 else np.array([])
    point = diff(a2, b2, n)
    extreme = leave[np.argmax(np.abs(leave - point))] if n > 1 else np.nan
    return dict(
        **fixed,
        nonempty=len(nn),
        rmse_immediate=np.sqrt(a2 / n),
        rmse_reuse=np.sqrt(b2 / n),
        rmse_difference=point,
        lower=low,
        upper=high,
        delete_min=dropped.min() if len(dropped) else np.nan,
        delete_max=dropped.max() if len(dropped) else np.nan,
        mae_immediate=left.sum() / n,
        mae_reuse=right.sum() / n,
        mae_difference=(right.sum() - left.sum()) / n,
        mae_low=l2,
        mae_high=h2,
        delete_day_min=leave.min() if n > 1 else np.nan,
        delete_day_max=leave.max() if n > 1 else np.nan,
        most_influential_removal=extreme,
        max_day_shift=abs(extreme - point),
    )


def direct(y, a, b):
    common = np.isfinite(a) & np.isfinite(b)
    row = {}
    for src, p in [("au", a), ("us", b)]:
        for how, mask in [("own", np.isfinite(p)), ("common", common)]:
            q = np.abs(y[mask] - p[mask])
            prefix = src + "_" + how
            row.update(
                {
                    prefix + "_n": len(q),
                    prefix + "_rmse": np.sqrt(np.mean(q * q)) if len(q) else np.nan,
                    prefix + "_mae": q.mean() if len(q) else np.nan,
                }
            )
    return row


def schedule(q, minutes):
    # Seconds after 23:30. All later forecasts remain invisible. Day-end is strict.
    nominal = pd.to_datetime(q.nominal, utc=True) + pd.Timedelta(hours=23, minutes=30)

    def current(name):
        dt = pd.to_datetime(q[name + "_stamp"], utc=True)
        time = (dt - nominal).dt.total_seconds().to_numpy()
        ok = (time <= minutes * 60) if minutes < 30 else (time < 1800)
        return time, np.where(ok, q[name].to_numpy(), np.nan)

    t, au = current("au")
    _, us = current("us")
    return t, au, us


def range_for_delays(choices):
    """One unknown arrival at a fixed clock per issue. Older versions are invariant here."""
    by_day = {}
    for day, gap in choices:
        by_day[day] = by_day.get(day, 0) + int(gap)
    lo = sum(min(0, x) for x in by_day.values())
    hi = sum(max(0, x) for x in by_day.values())
    return lo, hi, len(by_day), sum(v != 0 for v in by_day.values())


def timing(y, issues, cache, period, plan):
    ranges = []
    curve = []
    always = np.ones(len(y), dtype=bool)
    horizons = {}
    for j in (3, 2, 1):
        d = issues[j]
        prev = cache[j, "printed", "2345"].au_previous.to_numpy()
        # A copy being considered as a previous bulletin is at least one day old.
        # Verify from the entire source grid that no allowed delay can change that eligibility.
        moments = pd.to_datetime(d.au_stamp, utc=True)
        anchor = pd.to_datetime(d.nominal, utc=True) + pd.Timedelta(hours=23, minutes=30)
        need(
            (
                moments.isna()
                | ((moments + pd.Timedelta(minutes=max(AMOUNTS))) < anchor + pd.Timedelta(days=1))
            ).all(),
            "Need multi-day arrival states",
        )
        for minute in range(31):
            offsets, cur, us = schedule(d, minute)
            if minute in (15, 30):
                name = TIMES[minute == 30]
                original = cache[j, "printed", name]
                for field, col in [(cur, "au_current"), (prev, "au_previous"), (us, "us_current")]:
                    need(
                        np.array_equal(field, original[col].to_numpy(), equal_nan=True),
                        "Minute endpoint",
                    )
                horizons[j, name] = (offsets, cur, prev, us)
            for source, fallback in [
                ("RSGA", np.where(np.isfinite(us), us, 10.0)),
                ("constant10", 10.0),
            ]:
                details = compare(y, cur, prev, fallback, always, plan)
                curve.append(
                    dict(
                        period=period,
                        days=j,
                        minute=minute,
                        backup=source,
                        current=int(np.isfinite(cur).sum()),
                        **details,
                    )
                )
    for deadline in TIMES:
        limit = 900 if deadline == "2345" else 1800
        for backup in ("RSGA", "constant10"):
            for delta in AMOUNTS:
                n = 0
                fixed = 0
                choices = []
                for lead in (1, 2):
                    offsets, cur, prev, us = horizons[lead, deadline]
                    x = np.where(np.isfinite(us) & (backup == "RSGA"), us, 10.0)
                    usable = np.isfinite(cur)
                    unstable = usable & (
                        (offsets + delta * 60 > limit)
                        if deadline == "2345"
                        else (offsets + delta * 60 >= limit)
                    )
                    # When the current forecast arrives in time the contrast is exactly zero.
                    gap = (np.where(np.isfinite(prev), prev, x) - y) ** 2 - (x - y) ** 2
                    fixed += int(gap[~usable].sum())
                    n += len(y)
                    choices.extend(zip(issues[lead].nominal.to_numpy()[unstable], gap[unstable]))
                    lo, hi, slots, active = range_for_delays(choices)
                    independent_l = sum(min(0, float(v)) for _, v in choices)
                    independent_u = sum(max(0, float(v)) for _, v in choices)
                    need(independent_l <= lo <= 0 <= hi <= independent_u, "Attainable envelope")
                    ranges.append(
                        dict(
                            period=period,
                            deadline=deadline,
                            backup=backup,
                            minutes=delta,
                            horizons="24" if lead == 1 else "24+48",
                            n=n,
                            uncertain_edges=len(choices),
                            uncertain_files=slots,
                            active_files=active,
                            base_sum=fixed,
                            minimum_sum=fixed + lo,
                            maximum_sum=fixed + hi,
                            base=fixed / n,
                            lower=(fixed + lo) / n,
                            upper=(fixed + hi) / n,
                            relaxed_lower=(fixed + independent_l) / n,
                            relaxed_upper=(fixed + independent_u) / n,
                        )
                    )
    return curve, ranges


def run(root, folder, out, projected=None):
    source, decisions = sealed(folder)
    obs = observations(root) if projected is None else projected
    coverage = []
    results = []
    clocks = []
    products = []
    ranges = []
    for period, times in PERIODS.items():
        dates = list(days(*map(date.fromisoformat, times)))
        y = np.array([obs[d][0] for d in dates], dtype=float)
        storm = np.array([obs[d][1] for d in dates])
        t = [str(d) for d in dates]
        plan = weights(dates)
        issued = {
            j: r.reset_index(drop=True) for j, r in source[source.period == period].groupby("days")
        }
        cache = {
            p: r.reset_index(drop=True)
            for p, r in decisions[decisions.period == period].groupby(["days", "clock", "deadline"])
        }
        for (j, clock, when), r in sorted(cache.items()):
            d = issued[j]
            need(d.target.tolist() == r.target.tolist() == t, "Target alignment")
            tag = dict(period=period, days=j, clock=clock, deadline=when)
            cur, prev, us, prior, alt = [
                r[v].to_numpy()
                for v in ["au_current", "au_previous", "us_current", "us_previous", "alt_current"]
            ]
            both = np.isfinite(us) & np.isfinite(alt)
            early = np.isfinite(cur)
            missing = ~np.isfinite(d.au.to_numpy())
            available = np.isfinite(us)
            coverage.append(
                dict(
                    **tag,
                    n=len(d),
                    au_absent=int(missing.sum()),
                    au_late=int((~early & ~missing).sum()),
                    au_previous=int(np.isfinite(prev).sum()),
                    us_unavailable=int((~available).sum()),
                    alt_eligible=int(np.isfinite(alt).sum()),
                    paired_products=int(both.sum()),
                    products_differ=int((both & (alt != us)).sum()),
                    storm=int(storm.sum()),
                    **direct(y, cur, us),
                )
            )
            masks = dict(
                all=np.ones(len(y), dtype=bool),
                storm=storm,
                current_us=available,
                documented=~missing,
                january_gap=np.array([(day.month, day.day) > (1, 2) for day in dates]),
            )
            backups = dict(
                RSGA=np.where(available, us, 10),
                RSGA_carry=np.where(available, us, np.where(np.isfinite(prior), prior, 10)),
                constant5=5.0,
                constant10=10.0,
                constant20=20.0,
            )
            for target, mask in masks.items():
                for backup, fall in backups.items():
                    row = compare(y, cur, prev, fall, mask, plan)
                    if j == 3:
                        need(row["reused"] == row["changed"] == 0, "No earlier issue")
                    results.append(dict(**tag, subset=target, backup=backup, **row))
            if period != "early":
                for title, mask in [("all", both), ("storm", both & storm)]:
                    for label, data in [("RSGA", us), ("daypre", alt)]:
                        product = compare(y, cur, prev, np.where(both, data, 10), mask, plan)
                        products.append(dict(**tag, subset=title, backup=label, **product))
        q1, q2 = timing(y, issued, cache, period, plan)
        clocks.extend(q1)
        ranges.extend(q2)
    out.mkdir(exist_ok=False, parents=True)
    for name, rows in dict(
        coverage=coverage, services=results, products=products, minutes=clocks, delays=ranges
    ).items():
        df = pd.DataFrame(rows)
        df.to_csv(
            out / (name + ".csv"), mode="x", index=False, lineterminator="\n", float_format="%.13g"
        )
        print(name, len(df))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("older", "forecasts", "out"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.older, a.forecasts, a.out)
