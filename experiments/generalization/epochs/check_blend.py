"""Rebuild the mixtures from positional UTC offsets and verify every result without the scorer."""

import argparse
from hashlib import sha256
from pathlib import Path
import json
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits
from audit import PERIODS, hour, raw, labels, tab, need, number, HERE
import audit


def sample(time, sums):
    """Aggregate consecutive rows by each calendar cut, then resample additive components."""
    for unit, key in (("block", time.year * 100 + (time.dayofyear - 1) // 28), ("year", time.year)):
        unique, starts = np.unique(key, return_index=True)
        need(np.all(np.diff(starts) > 0), "Order")
        sections = np.add.reduceat(sums, starts, axis=0)
        rng = np.random.default_rng(140727)
        if unit == "block":
            draws = 0
            for yr in np.unique(time.year):
                rows = sections[unique // 100 == yr]
                m = len(rows)
                draws = draws + rng.multinomial(m, [1 / m] * m, 10000) @ rows
        else:
            yield "delete", sections.sum(axis=0) - sections
            n = len(unique)
            draws = rng.multinomial(n, [1 / n] * n, 10000) @ sections
        yield unit, draws


def check(seq, key, actual):
    row = seq.pop(key)
    for k, v in actual.items():
        if k == "metric":
            need(row.metric == v, "Metric")
        elif v is None:
            need(pd.isna(getattr(row, k)), "Missing value")
        else:
            number(getattr(row, k), v)
    return row


def inspect(facts, prefix, t, lead, y, forecasts, old):
    era, task, base = prefix
    binary = task == "entry"

    def scale(v):
        return v if binary else np.sqrt(v)

    metric = "Brier" if binary else "RMSE"
    ref = forecasts["now"]
    years = np.unique(t.year)
    names = ["now", "aligned", "shifted", "mean"]
    pieces = [np.ones(len(y)), (ref - y) ** 2]
    for k in names:
        pred = forecasts[k]
        half = (pred + ref) * 0.5
        loss = (y - pred) ** 2
        mid = (y - half) ** 2
        step = (pred - ref) ** 2
        # The derivative uses the immediate residual, not a difference of panel means.
        deriv = 2 * (ref - y) * (pred - ref)
        pieces.extend([deriv, step])
        for yr in years:
            sel = t.year == yr
            check(
                facts["annual"],
                (*prefix, yr, k),
                dict(
                    metric=metric,
                    n=sel.sum(),
                    from48=((lead == 48) & sel).sum(),
                    from72=((lead == 72) & sel).sum(),
                    full=scale(loss[sel].mean()),
                    half=scale(mid[sel].mean()),
                    sum_sq=loss[sel].sum(),
                    sum_sq_half=mid[sel].sum(),
                    sum_q=step[sel].sum(),
                ),
            )
        for v in (48, 72):
            z = lead == v
            check(
                facts["donors"],
                (*prefix, v, k),
                dict(
                    metric=metric,
                    n=z.sum(),
                    changed=(pred[z] != ref[z]).sum(),
                    improved=(mid[z] < pieces[1][z]).sum(),
                    worse=(mid[z] > pieces[1][z]).sum(),
                    positives=y[z].sum() if binary else None,
                    sum_sq=loss[z].sum(),
                    sum_sq_half=mid[z].sum(),
                    sum_q=step[z].sum(),
                ),
            )
    mat = np.column_stack(pieces)
    sampled = dict(sample(t, mat))
    sampled["point"] = mat.sum(axis=0, keepdims=True)
    for a, b in (
        ("aligned", "now"),
        ("aligned", "mean"),
        ("aligned", "shifted"),
        ("mean", "now"),
        ("shifted", "now"),
    ):
        i = 2 + 2 * names.index(a)
        j = 2 + 2 * names.index(b)
        shared = dict(
            metric=metric,
            n=len(y),
            eligible=np.count_nonzero(lead > 24),
            different=(forecasts[a] != forecasts[b]).sum(),
        )
        curve = dict(shared)
        mixtures = {0.5: dict(shared), 1: dict(shared)}
        for unit in ("point", "block", "year", "delete"):
            table = sampled[unit]
            avg = table / table[:, [0]]
            left = avg[:, i] - avg[:, j]
            qdiff = avg[:, i + 1] - avg[:, j + 1]
            full = left + qdiff
            pct = (0, 100) if unit == "delete" else (2.5, 97.5)
            if unit == "point":
                curve.update(
                    d=full[0],
                    left_limit=left[0],
                    q_diff=qdiff[0],
                    q_a=avg[0, i + 1],
                    q_b=avg[0, j + 1],
                )
                for fraction in (0.07, 0.33, 0.73, 0.99):
                    la = np.square(y - (ref + fraction * (forecasts[a] - ref)))
                    lb = np.square(y - (ref + fraction * (forecasts[b] - ref)))
                    number((la - lb).mean(), fraction * (left[0] + fraction * qdiff[0]))
            else:
                for label, value in [("left", left), ("d", full)]:
                    curve[unit + "_" + label + "_lo"], curve[unit + "_" + label + "_hi"] = (
                        np.percentile(value, pct)
                    )
                if unit == "block":
                    e = np.array([left - curve["left_limit"], full - curve["d"]])
                    r = np.percentile(np.abs(e).max(axis=0), 95)
                    curve.update(
                        radius95=r,
                        min_lower=min(curve["left_limit"], curve["d"]) - r,
                        max_upper=max(curve["left_limit"], curve["d"]) + r,
                    )
            for weight, row in mixtures.items():

                def squared(index):
                    return avg[:, 1] + weight * (avg[:, index] + weight * avg[:, index + 1])

                u, v = squared(i), squared(j)
                delta = scale(u) - scale(v)
                if unit == "point":
                    row.update(
                        a_score=scale(u[0]),
                        b_score=scale(v[0]),
                        delta=delta[0],
                        sum_a=len(y) * u[0],
                        sum_b=len(y) * v[0],
                    )
                else:
                    row[unit + "_lo"], row[unit + "_hi"] = np.percentile(delta, pct)
        check(facts["curves"], (*prefix, a, b), curve)
        for weight, data in mixtures.items():
            r = check(facts["mixtures"], (*prefix, a, b, weight), data)
            if weight == 1 and a == "aligned" and b == "now":
                for field in "a_score b_score delta block_lo block_hi year_lo year_hi delete_lo delete_hi".split():
                    number(getattr(r, field), getattr(old, field))


def run(args):
    tables = {}
    sizes = {}
    for name, fields, count in [
        ("annual", "year candidate", 1352),
        ("donors", "lead candidate", 312),
        ("curves", "a b", 195),
        ("mixtures", "a b weight", 390),
    ]:
        key = ["era", "task", "base"] + fields.split()
        records = tab(args.tables / (name + ".csv"))
        tables[name] = {tuple(getattr(r, x) for x in key): r for r in records.itertuples()}
        need(len(records) == len(tables[name]) == count, "Key set")
        sizes[name] = count
    ref = tab(args.rolling / "contrasts.csv")
    meta = json.loads((args.out / "forecast.json").read_bytes())
    n = 0
    reused = 0
    for era, folder in zip(PERIODS, [args.cache, args.history, args.recent], strict=True):
        year, start, stop = PERIODS[era]
        source = (
            HERE.parent / "dst-history" / ("decision/lock.json" if era == "early" else "lock.json")
        )
        lock = json.loads(source.read_bytes())
        x, kp, entries = raw(folder, lock["years"], year, stop)
        path = args.out / (era + ".csv")
        need(sha256(path.read_bytes()).hexdigest() == meta["files"][era], "Model file")
        frame = tab(path)
        for task in ("Dst", "Kp", "entry"):
            z = frame[frame.task == task]
            panels = {k: z[z.lead == k].reset_index(drop=True) for k in [24, 48, 72]}
            length = len(panels[72])
            current = panels[24].iloc[16:]
            ids = np.arange(length)
            need(length == len(current), "Grid size")
            t = pd.DatetimeIndex(current.issue_utc)
            idx = t.as_unit("s").asi8 // 3600 - hour(year)
            need(
                np.all(np.diff(idx) == 3) and idx[0] == hour(start) + 48 - hour(year),
                "UTC alignment",
            )
            lead = np.where(current.missing.to_numpy() == 0, 24, 0)
            for k in (48, 72):
                earlier = panels[k].iloc[ids + (72 - k) // 3]
                need(np.array_equal(current.target_utc, earlier.target_utc), "Target shift")
                lead[(lead == 0) & (earlier.missing.to_numpy() == 0)] = k
            n += length
            reused += int((lead >= 48).sum())
            donors = {}
            for k in (48, 72):
                ix = np.flatnonzero(lead == k) + (72 - k) // 3
                donor, shift = panels[k].iloc[ix], panels[k - 24].iloc[ix]
                need(
                    np.array_equal(donor.issue_utc, shift.issue_utc)
                    and (pd.DatetimeIndex(shift.target_utc) + pd.Timedelta(days=1)).equals(
                        pd.DatetimeIndex(donor.target_utc)
                    ),
                    "Shifted donor",
                )
                donors[k] = (
                    donor.native.to_numpy(),
                    donor.climate.to_numpy(),
                    shift.native.to_numpy(),
                )
            y = labels(task, 24, idx, x[:, 0], kp, entries)
            back = {c: current[c].to_numpy() for c in ["native", "climate", "inclusive", "linear"]}
            if task == "Dst":
                back["persistence"] = x[idx - 2, 0]
            for name, base in back.items():
                b = np.where(lead == 24, current.native, base)
                models = {"now": b}
                for j, c in enumerate(("aligned", "mean", "shifted")):
                    v = b.copy()
                    for k, values in donors.items():
                        v[lead == k] = values[j]
                    models[c] = v
                (old,) = ref[
                    (ref.era == era)
                    & (ref.task == task)
                    & (ref.a == "reuse_" + name)
                    & (ref.b == "now_" + name)
                ].itertuples()
                inspect(tables, (era, task, name), t, lead, y, models, old)
    need(not any(tables.values()), "Unused rows")
    receipt = dict(
        status="passed",
        aligned=n,
        reusable=reused,
        rows=sizes,
        numeric_checks=audit.SCORES,
        scope="Independent position-based forecast keys, donor controls, losses, derivative, intervals, deletion and 39 endpoint cross-checks. No fits.",
    )
    content = json.dumps(receipt, indent=2) + "\n"
    if args.report:
        with args.report.open("x", encoding="utf8", newline="") as f:
            f.write(content)
    print(content, end="")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "history", "recent", "out", "tables", "rolling"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--report", type=Path)
    with threadpool_limits(limits=1):
        run(p.parse_args())
