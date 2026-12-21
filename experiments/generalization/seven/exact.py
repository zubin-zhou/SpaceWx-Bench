"""Pair all seven bulletin slots to the fixed D2 decision keys without rounding leads."""

import argparse
from datetime import datetime, timedelta
from pathlib import Path
from hashlib import sha256
import csv
import gzip
import io
import numpy as np
from threadpoolctl import threadpool_limits
from timeline import BINS, DAYS, FIRST, TIMES, TWICE, EVENING, ALL, forecasts, outcomes
from pair import digest, require, csv_rows, bootstrap, uncertainty

NATIVE = "7ba9ffbf948fcff9b220d52a7b61422914cf037b625886115e269bd6e0b358de"
PACKED = "a67f24529ced8ba6ce85af3f4a36d6e77335d7cab06b6da118c6c502acdcf0b2"


def native(source):
    file = source / "recent.csv.gz"
    require(digest(file) == PACKED, "Rolling forecast inventory")
    with gzip.open(file, "rb") as z:
        buf = z.read(32 * 1024**2)
    require(sha256(buf).hexdigest() == NATIVE, "Forecast byte identity")
    data = {}
    for r in csv.DictReader(io.StringIO(buf.decode("utf8")), strict=True):
        if r["task"] != "Kp":
            continue
        h = int(r["lead"])
        issue = datetime.fromisoformat(r["issue_utc"].removesuffix("Z"))
        target = datetime.fromisoformat(r["target_utc"].removesuffix("Z"))
        require(
            r["era"] == "recent" and h in (24, 48, 72) and target == issue + timedelta(hours=h),
            "Prediction key",
        )
        j = (target - FIRST) // timedelta(hours=3)
        require(
            target == FIRST + timedelta(hours=3 * j) and (h, j) not in data, "Prediction lattice"
        )
        data[h, j] = float(r["native"])
    require(len(data) == 26256 and np.isfinite(list(data.values())).all(), "Rolling set")
    return data


def obtain(candidates, kp, ready, day, bin_index, cutoff):
    n = len(cutoff)
    pick = np.full(n, -1)
    valid = np.zeros(n, dtype=bool)
    for j in candidates:
        due = TIMES[j] <= cutoff
        valid |= due
        pick[due & (ready[day, j] <= cutoff)] = j
    which = np.isin(pick, candidates)
    value = np.where(which, kp[day, pick, bin_index] / 3, np.nan)
    lead = np.where(which, (BINS[bin_index] - ready[day, pick]) / 3600, np.nan)
    return pick, value, valid, lead


def measure(y, p, q, design):
    ok = np.isfinite(p) & np.isfinite(q)
    n = int(ok.sum())
    a = np.abs(p - y)
    b = np.abs(q - y)
    changed = ok & (p != q)
    rec = dict(n=n, changed=int(changed.sum()), positive=int((ok & (y >= 5)).sum()))
    for side, x in [("a", p), ("b", q)]:
        for name, mask in (
            ("tp", (x >= 5) & (y >= 5)),
            ("fp", (x >= 5) & (y < 5)),
            ("tn", (x < 5) & (y < 5)),
            ("fn", (x < 5) & (y >= 5)),
        ):
            rec[side + "_" + name] = (ok & mask).sum()
    if n:
        rec.update(a_loss=a[ok].mean(), b_loss=b[ok].mean(), delta=(a - b)[ok].mean())
    rec.update(uncertainty((a - b)[:, None], ok[:, None], changed[:, None], 1, design))
    return rec


def run(source, out):
    x = forecasts()
    values = native(source)
    kp, _ = outcomes()
    summary = []
    metrics = []
    for k in (24, 48, 72):
        index = np.arange(k // 3, 8768)
        day, bin_index = np.divmod(index, 8)
        issue = [
            DAYS[d] + timedelta(hours=3 * int(b) - k) for d, b in zip(day, bin_index, strict=True)
        ]
        cutoff = BINS[bin_index] - 3600 * k
        y = kp[day, bin_index] / 3
        forecast = np.array([values.pop((k, i)) for i in index])
        for clock in ("modified", "header"):
            hits = {
                key: obtain(ids, x["kp"], x[clock], day, bin_index, cutoff)
                for key, ids in [("seven", ALL), ("twice", TWICE), ("evening", EVENING)]
            }
            methods = dict(native=forecast)
            for name, (src, v, due, lead) in hits.items():
                require(np.all(lead[src >= 0] >= k), "Too little lead")
                methods[name] = v
                methods[name + "_2"] = np.where(np.isfinite(v), v, 2)
                methods[name + "_native"] = np.where(np.isfinite(v), v, forecast)
            seven, twice = (hits[name][0] for name in ("seven", "twice"))
            require(np.all(seven >= twice), "New source reduced coverage")
            added = (seven >= 0) & (twice < 0)
            switched = (seven > twice) & (twice >= 0)
            methods["added"] = np.where(added, methods["seven"], np.nan)
            methods["revised"] = np.where(switched, methods["seven"], np.nan)
            for period in ("2023-25", "2023", "2024", "2025"):
                mask = np.array([period == "2023-25" or d.year == int(period) for d in issue])
                design = bootstrap([d for d, use in zip(issue, mask, strict=True) if use])
                meta = dict(period=period, clock=clock, lead=k)
                for name, (src, v, due, lead) in hits.items():
                    good = mask & (src >= 0)
                    row = dict(
                        **meta,
                        source=name,
                        n=int(mask.sum()),
                        too_early=(mask & ~due).sum(),
                        missing=(mask & due & (src < 0)).sum(),
                        covered=good.sum(),
                        **{"from" + str(j): int((mask & (src == j)).sum()) for j in ALL},
                    )
                    if name == "seven":
                        row.update(
                            added=(mask & added).sum(),
                            switched=(mask & switched).sum(),
                            changed=(mask & switched & (v != methods["twice"])).sum(),
                        )
                    if good.any():
                        row.update(
                            mean_hours=lead[good].mean(),
                            min_hours=lead[good].min(),
                            max_hours=lead[good].max(),
                        )
                    summary.append(row)
                for u, v in [
                    ("native", "seven"),
                    ("native", "twice"),
                    ("native", "evening"),
                    ("seven", "twice"),
                    ("seven", "evening"),
                    ("added", "native"),
                    ("revised", "twice"),
                    ("seven_2", "twice_2"),
                    ("seven_native", "twice_native"),
                    ("seven_native", "native"),
                    ("twice_native", "native"),
                ]:
                    metrics.append(
                        dict(
                            **meta,
                            a=u,
                            b=v,
                            **measure(y[mask], methods[u][mask], methods[v][mask], design),
                        )
                    )
    require(not values, "Unused Kp prediction")
    csv_rows(out / "exact.csv", summary)
    csv_rows(out / "comparisons.csv", metrics)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.source, a.out)
