"""Interleave daily and twice-daily products without changing the target or the deadline."""

import argparse
from pathlib import Path
from collections import defaultdict
import numpy as np
from threadpoolctl import threadpool_limits
from timeline import (
    DAYS,
    PERIODS,
    EVENING,
    TWICE,
    ALL,
    BINS,
    choose,
    thresholds,
    forecasts,
    outcomes,
)
from pair import require, contrast, bootstrap, csv_rows


def discrepancy(ref, calc, obs, coarse, blocks, meta):
    matched = (ref >= 0) & (calc >= 0) & (coarse >= 0)
    error = np.abs(ref[matched] - calc[matched])
    record = dict(
        **meta,
        within_half=int((error <= 4).sum()),
        identical=int((error == 0).sum()),
        within_coarse=int((np.abs(ref[matched] - coarse[matched]) <= 4).sum()),
    )
    if len(error):
        record.update(
            abs_mismatch=error.mean() / 8,
            max_mismatch=error.max() / 8,
            bias=(calc[matched] - ref[matched]).mean() / 8,
            coarsened_mismatch=np.abs(ref[matched] - coarse[matched]).mean() / 8,
        )
    raw = contrast("Ap", obs, calc, ref, blocks)
    alt = contrast("Ap", obs, coarse, ref, blocks)
    for key in ("a_loss", "delta", "low", "high", "better", "worse"):
        record["coarse_" + key] = alt.get(key)
    return dict(**record, **raw)


def analyze(panel, x, y, days, blocks, clock, minute, out):
    times = thresholds(minute)
    ready = x[clock]
    for task, z, truth, backup in (("Kp", x["kp"], y[0], 6), ("Ap", x["derived"], y[1], 80)):
        for k, deadline in enumerate(times):
            info = dict(period=panel, clock=clock, evening=minute, task=task, cycle=k)
            now = choose(z, ready, deadline, range(k + 1), backup)
            step = choose(z, ready, deadline, [j for j in TWICE if j <= k], backup)
            once = choose(z, ready, deadline, [j for j in EVENING if j <= k], backup)
            direct = choose(z, ready, deadline, [k], -1)
            src = now[1]
            lead = (BINS[None, :] - ready[np.arange(len(days)), src, None])[src >= 0]
            require((lead > 0).all(), "Nonpositive effective lead")
            found = z[:, k, 0] >= 0
            usage = dict(
                **info,
                days=len(days),
                available=found.sum(),
                on_time=(src == k).sum(),
                fallback=(src < 0).sum(),
                **{"from" + str(j): int((src == j).sum()) for j in ALL},
            )
            if lead.size:
                # Ap is a day. Its lead is measured to midnight.
                if task == "Ap":
                    lead = lead[:, 0]
                usage.update(
                    min_hours=lead.min() / 3600,
                    max_hours=lead.max() / 3600,
                    mean_hours=lead.mean() / 3600,
                )
            out["coverage"].append(usage)

            def add(name, a, b, group="changes"):
                score = contrast(task, truth, a[0], b[0], blocks, a[1], b[1])
                out[group].append(dict(**info, effect=name, **score))
                return score["numerator"]

            add("all_minus_twice", now, step)
            add("all_minus_evening", now, once)
            if k:
                earlier = choose(z, ready, times[k - 1], range(k), backup)
                middle = choose(z, ready, deadline, range(k), backup)
                add("direct", direct, choose(z, ready, times[k - 1], [k - 1], -1))
                total = add("total", now, earlier)
                late = add("late", middle, earlier)
                scheduled = add("scheduled", now, middle)
                require(total == late + scheduled, "Exact update identity")
            if task == "Ap":
                # Do not use a direct Ap fallback inherited from a different product.
                stated = choose(x["ap"], ready, deadline, range(k + 1), backup)
                coarse = choose(x["coarse"], ready, deadline, range(k + 1), backup)
                require(
                    np.array_equal(stated[1], once[1]) and np.array_equal(coarse[1], src),
                    "Availability",
                )
                a = add("latest_path_minus_direct", now, stated, "ap")
                b = add("evening_path_minus_direct", once, stated, "ap")
                c = add("latest_path_minus_evening_path", now, once, "ap")
                require(a == b + c, "Separate information age and transformation")
                add("coarsened_latest_minus_latest", coarse, now, "ap")
                if k in EVENING:
                    raw = choose(x["ap"], ready, deadline, [k], -1)[0]
                    rounded = choose(x["coarse"], ready, deadline, [k], -1)[0]
                    out["same_file"].append(
                        discrepancy(raw, direct[0], truth, rounded, blocks, info)
                    )


def run(dest):
    values = forecasts()
    kp, ap = outcomes()
    out = defaultdict(list)
    for period, idx in PERIODS.items():
        days = tuple(DAYS[i] for i in idx)
        x = {k: v[idx] for k, v in values.items()}
        y = kp[idx], ap[idx]
        blocks = bootstrap(days)
        # All forecast copies, regardless of deadline. This never routes a late copy.
        for j in EVENING:
            meta = dict(period=period, clock="archive", evening=None, task="Ap", cycle=j)
            out["same_file"].append(
                discrepancy(
                    x["ap"][:, j], x["derived"][:, j], y[1], x["coarse"][:, j], blocks, meta
                )
            )
        for clock in ("modified", "header"):
            for minute in (30, 5, 119):
                analyze(period, x, y, days, blocks, clock, minute, out)
        print(period, len(days), flush=True)
    dest.mkdir(exist_ok=False, parents=True)
    for name, records in out.items():
        csv_rows(dest / (name + ".csv"), records)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dest", type=Path)
    with threadpool_limits(limits=1):
        run(p.parse_args().dest)
