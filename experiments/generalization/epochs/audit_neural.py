"""Verify omitting future inputs, test alignment and arithmetic of exported neural panels.

No torch, forecast generator, lag constructor or policy class is imported here.
This is a receipt-based historical check and cannot certify an arbitrary submitted model.
"""

import argparse
from io import BytesIO
import json
from pathlib import Path
from hashlib import sha256

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

import audit as independent
from audit import hour, iso, raw, PERIODS, digest, number, need, tab, labels, metric

HERE = Path(__file__).resolve().parent
NAMES = ["conv24", "conv72", "convDst", "convSW", "convMask", "convLate", "patch24", "patch72"]
SEEDS = [11, 37, 71]


def ident(path):
    return sha256(path.read_bytes()).hexdigest()


def history(x, origins, method):
    a = np.stack([x[origins - step] for step in range(73, 1, -1)], axis=1)
    if method in ("conv24", "patch24"):
        a[:, :48] = np.nan
    elif method == "convDst":
        a[:, :, 1:] = np.nan
    elif method == "convLate":
        a[:, -5:, :] = np.nan
    elif method == "convSW":
        a[:, :, 0] = np.nan
    return a


def fit_guard(table, train, issued, source, year, first):
    values, kp, entries = source
    t = train - first
    z = issued - first
    y = np.column_stack(
        [
            labels(task, k, t, values[:, 0], kp, entries)
            for task in ("Dst", "Kp", "entry")
            for k in (24, 48, 72)
        ]
    )
    dy = digest(y)
    for method in NAMES:
        x = history(values, t, method)
        future = history(values, z, method)
        hx, hz = digest(x), digest(future)
        mu = np.zeros(5)
        sigma = np.ones(5)
        valid = np.isfinite(x)
        if method != "convMask":
            for j in range(5):
                val = x[:, :, j][valid[:, :, j]]
                if len(val):
                    mu[j] = val.sum(dtype=np.longdouble) / len(val)
                    sigma[j] = np.sqrt(np.mean((val - mu[j]) ** 2))
        enc = None
        for seed in SEEDS:
            r = table[method, seed]
            need(r["x"] == hx and r["z"] == hz and r["y"] == dy, "Observed x, future or label hash")
            need(
                r["times"] == digest(train, "<i8") and r["issues"] == digest(issued, "<i8"), "Times"
            )
            need(
                r["last"] == iso(train[-1])
                and r["available"] == iso(train[-1] + 76)
                and r["cutoff"] == iso(hour(year - 1, 12, 5))
                and r["last_issue"] == iso(issued[-1])
                and r["first_issue"] == iso(issued[0]),
                "Joint guard",
            )
            need(len(train) == r["fit"] and len(issued) == r["test"], "Fit support")
            need(
                np.allclose(mu, r["input_mean"], atol=1.0e-10, rtol=0)
                and np.allclose(sigma, r["input_scale"], atol=1.0e-10, rtol=0),
                "Training moments",
            )
            need(
                np.allclose(y[:, :6].mean(axis=0), r["output_mean"], rtol=0, atol=1.0e-9)
                and np.allclose(y[:, :6].std(axis=0), r["output_scale"], rtol=0, atol=1.0e-9),
                "Label moments",
            )
            if enc is None:
                code = np.zeros((*x.shape[:2], 10), dtype="<f4")
                code[:, :, 5:] = valid
                if method != "convMask":
                    code[:, :, :5] = np.where(valid, (x - r["input_mean"]) / r["input_scale"], 0)
                enc = digest(code, "<f4")
            need(r["encoded"] == enc, "Changed normalized history")


def check_scores(era, first, series, period, cube, dir_, rolling):
    levels = tab(dir_ / "horizons.csv")
    annual = tab(dir_ / "annual.csv")
    deltas = tab(dir_ / "contrasts.csv")
    seeds = tab(dir_ / "seeds.csv")
    need(
        (len(levels), len(annual), len(deltas), len(seeds)) == (972, 4914, 648, 648), "Table sizes"
    )
    base = tab(rolling / (era + ".csv"))
    values, kp, ent = series
    for k, col in enumerate(["Dst", "Kp", "entry"]):
        sel = base[base.task == col]
        event = col == "entry"
        for j, lead in enumerate([24, 48, 72]):
            iv = 3 * k + j
            baseline = sel[sel.lead == lead]
            time = pd.to_datetime(baseline.issue_utc, utc=True)
            t = time.array.as_unit("s").asi8 // 3600
            need(np.array_equal(t, period[: len(t)]), "Model alignment")
            y = labels(col, lead, t - first, values[:, 0], kp, ent)
            data = cube[: len(t), iv].astype(float)
            pred = {name: data[:, i].mean(axis=1) for i, name in enumerate(NAMES)}
            for name in ["climate", "inclusive", "native", "linear"]:
                pred[name] = baseline[name].to_numpy()
            report = levels[(levels.era == era) & (levels.task == col) & (levels.lead == lead)]
            for r in report.itertuples():
                p = (
                    pred[r.method]
                    if r.seed in ("mean", "tabular")
                    else data[:, NAMES.index(r.method), SEEDS.index(int(r.seed))]
                )
                metric(r, y, p, event)
            if lead != 24:
                continue
            usable = baseline.iloc[16:]
            verify = y[16:]
            short = usable.strict.to_numpy()
            current = short.copy()
            for old in (48, 72):
                frame = sel[sel.lead == old]
                old_pred = dict(zip(frame.target_utc, frame.strict))
                p = np.array([old_pred[key] for key in usable.target_utc])
                current = np.where(np.isfinite(current), current, p)
            models = {name: r[16:] for name, r in pred.items()}
            models["earlier_first"] = np.where(np.isfinite(current), current, models["native"])
            for method in ["conv24", "conv72", "patch24", "patch72"]:
                models["carry_" + method] = np.where(np.isfinite(current), current, models[method])
                models["now_" + method] = np.where(np.isfinite(short), short, models[method])
            years = time.dt.year.to_numpy()[16:]
            masks = {
                "aligned": np.ones(len(short), bool),
                "absent": np.isnan(short),
                "replaced": np.isnan(short) & np.isfinite(current),
            }
            selected = lambda frame: frame[(frame.era == era) & (frame.task == col)]
            for r in selected(annual).itertuples():
                good = masks[r.subset] & (years == r.year)
                metric(r, verify[good], models[r.method][good], event)
            for r in selected(seeds).itertuples():
                good = masks[r.subset]
                p = data[16:, NAMES.index(r.method), SEEDS.index(int(r.seed))]
                metric(r, verify[good], p[good], event)
            for r in selected(deltas).itertuples():
                good = masks[r.subset]
                number(good.sum(), r.n)
                score = lambda p: np.mean((p[good] - verify[good]) ** 2) ** (1 if event else 0.5)
                number(score(models[r.a]), r.a_score)
                number(score(models[r.b]), r.b_score)
                number(r.a_score - r.b_score, r.delta)
                number(np.sum(good & (models[r.a] != models[r.b])), r.changed)
            # Independently form paired intervals for all aligned neural contrasts.
            clock = pd.DatetimeIndex(time.iloc[16:])
            independent.intervals(
                clock,
                verify,
                models,
                selected(deltas)[selected(deltas).subset == "aligned"].rename(
                    columns={"deletion_lo": "delete_lo", "deletion_hi": "delete_hi"}
                ),
                event,
            )


def main(args):
    d = json.loads((args.network / "manifest.json").read_bytes())
    need(
        d["methods"] == NAMES
        and d["seeds"] == SEEDS
        and d["design"] == ident(HERE / "neural.md")
        and d["implementation"] == ident(HERE / "neural.py"),
        "Manifest",
    )
    need(set(d["panels"]) == set(args.eras), "Period set")
    cases = 0
    fits = 0
    for era, folder in zip(PERIODS, [args.cache, args.history, args.recent]):
        if era not in args.eras:
            continue
        begin, a, b = PERIODS[era]
        conf = (
            HERE.parent / "dst-history" / ("decision/lock.json" if era == "early" else "lock.json")
        )
        source = raw(folder, json.loads(conf.read_bytes())["years"], begin, b)
        path = args.network / (era + ".npy")
        need(ident(path) == d["panels"][era]["sha256"], "Raw prediction integrity")
        cube = np.load(path, allow_pickle=False)
        total = 0
        origin = hour(begin)
        stop = hour(b + 1)
        calendar = np.arange(hour(a), stop - 23, 3, dtype=np.int64)
        need(
            cube.shape == (len(calendar), 9, 8, 3) and cube.dtype == np.dtype("<f4"), "Array layout"
        )
        for year in range(a, b + 1):
            cutoff = hour(year - 1, 12, 5)
            train = np.arange(hour(year - 11), cutoff, 3, dtype=np.int64)
            train = train[train + 76 < cutoff]
            test = calendar[(calendar >= hour(year)) & (calendar < hour(year + 1))]
            valid = np.column_stack(
                [test + k + span <= stop for span in (1, 3, 0) for k in (24, 48, 72)]
            )
            arr = cube[total : total + len(test)]
            need(
                np.all(np.isfinite(arr[valid])) and np.all(np.isnan(arr[~valid])),
                "Scheduled values",
            )
            need(np.nanmin(arr[:, 6:]) >= 0 and np.nanmax(arr[:, 6:]) <= 1, "Probabilities")
            table = {}
            for r in d["folds"]:
                if r["year"] != year or r["era"] != era:
                    continue
                key = r["method"], r["seed"]
                need(
                    key not in table
                    and r["epochs"] == 16
                    and r["steps"] == 16 * ((len(train) + 511) // 512)
                    and r["targets"] == valid.sum()
                    and len(r["fit_losses"]) == 16,
                    "Seed integrity",
                )
                table[key] = r
                i, j = NAMES.index(key[0]), SEEDS.index(key[1])
                buf = BytesIO()
                np.save(buf, np.ascontiguousarray(arr[:, :, i, j]), allow_pickle=False)
                need(sha256(buf.getvalue()).hexdigest() == r["prediction"], "Prediction slice")
            need(len(table) == 24, "Missing seed")
            fit_guard(table, train, test, source, year, origin)
            total += len(test)
            fits += len(table)
            cases += int(valid.sum())
        need(total == len(cube), "Unconsumed rows")
        if args.tables:
            check_scores(era, origin, source, calendar, cube, args.tables, args.out)
    need(len(d["folds"]) == fits, "Foreign or missing fold")
    report = dict(
        status="passed",
        fits=fits,
        targets=cases,
        forecasts=cases * 24,
        verified_scores=bool(args.tables),
        numeric_checks=independent.SCORES,
        scope="Raw histories, masks, fitted moments, joint embargo, forecast arrays. Optional point scores and aligned contrasts with intervals.",
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["cache", "history", "recent", "network", "out", "tables"]:
        p.add_argument("--" + key, type=Path, required=key not in ("out", "tables"))
    p.add_argument("--eras", nargs="+", choices=tuple(PERIODS), default=list(PERIODS))
    a = p.parse_args()
    need(a.out is not None or not a.tables, "Supply rolling arrays with --out")
    with threadpool_limits(limits=1):
        main(a)
