"""Check historical clocks, paired calibration, optima, predictions and probability scores independently."""

import argparse
from collections import defaultdict
from datetime import datetime
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.special import expit, logit

import audit
from audit import hour, raw, histories, digest, iso, need, number, tab, metric

HERE = Path(__file__).resolve().parent
CUT = "2025-02-01T00:00:00Z"


def exogenous(data, clock):
    # A candidate remains in the inventory even when its archive copy is missing.
    unfiltered = defaultdict(list)
    roster = tab(data / "updates.csv")
    first = tab(HERE.parent / "kp/wire.csv")
    wire = {r.scheduled_utc: r for r in first.itertuples() if r.state == "chosen"}
    for r in roster.itertuples():
        available = None
        val = None
        if clock == "wmo":
            record = wire.get(r.scheduled_utc)
            if record:
                dt = datetime.fromisoformat(r.target_utc)
                delta = dt.date() - datetime.fromisoformat(r.scheduled_utc).date()
                need(delta.days in (1, 2), "Previous-day message")
                val = getattr(record, f"day{delta.days}_h{dt.hour:02d}") / 3
                available = max(record.issued_utc, record.wmo_utc)
        elif pd.notna(r.issued_utc) and not (r.target_utc[:4] < "2025" and r.modified_utc >= CUT):
            val = r.kp_thirds / 3
            available = r.issued_utc if clock == "header" else max(r.issued_utc, r.modified_utc)
        unfiltered[r.target_utc].append((r.scheduled_utc, available, val))
    return unfiltered


def select(rows, index):
    vals = []
    times = []
    missing = []
    for r in rows.itertuples():
        options = [(s, u, v) for s, u, v in index[r.target_utc] if s <= r.issue_utc]
        missing.append(not options)
        choices = [(s, v) for s, u, v in options if u and u <= r.issue_utc]
        slot, value = max(choices, default=("", np.nan))
        times.append(slot)
        vals.append(value)
    return np.asarray(vals), times, np.asarray(missing)


def verify_annual(a, annual, meta, obs, rolling):
    files = json.loads((HERE.parent / "dst-history/lock.json").read_bytes())["years"]
    values, kp, _ = raw(a.recent, files, 2011, 2025)
    start = hour(2011)
    keys = np.arange(hour(2023), hour(2026), 3)
    need(
        [iso(t) for t in keys] == list(obs.index)
        and np.array_equal(kp[keys - start], obs.to_numpy() / 3),
        "Labels",
    )
    for z in meta["annual"]:
        year, k = z["year"], z["lead"]
        cutoff = hour(year - 1, 12, 5)
        train = np.arange(hour(year - 11), cutoff, 3)
        train = train[train + k + 4 < cutoff]
        test = np.arange(hour(year), hour(year + 1), 3)
        test = test[test + k + 3 <= hour(2026)]
        hmask = (annual.lead == k) & annual.issue_utc.str.startswith(str(year))
        current = annual[hmask]
        older = rolling[
            (rolling.lead == k)
            & (rolling.task == "Kp")
            & rolling.issue_utc.str.startswith(str(year))
        ]
        need(
            [iso(t) for t in test] == list(current.issue_utc) == list(older.issue_utc)
            and [iso(t + k) for t in test] == list(current.target_utc),
            "Full annual grid",
        )
        need(np.array_equal(older.native, current.mean_forecast), "Continuous forecasts")
        x, miss = histories(values, train - start)
        zt, gaps = histories(values, test - start)
        y = (kp[train + k - start] >= 5).astype(int)
        need(
            (z["x"], z["z"], z["y"]) == (x, zt, digest(y, "<i8"))
            and iso(cutoff) == z["cutoff"]
            and iso(train[-1] + k + 4) == z["last_label"],
            "Annual data hashes",
        )
        need(
            (len(train), len(test), int(y.sum()), int(y[miss == 0].sum()))
            == (z["n"], z["test"], z["positive"], z["positive_complete"]),
            "Annual support",
        )
        need(
            np.all(current.strict.isna() == (gaps > 0))
            and np.all(current.missing == gaps)
            and np.array_equal(current.strict[gaps == 0], current.native[gaps == 0])
            and np.allclose(current.climate, y.mean(), atol=1e-12, rtol=0),
            "Annual gates",
        )


def calibration(rec, annual, f, panel, obs):
    k, mode = rec["lead"], rec["clock"]
    tr = annual[(annual.lead == k) & (annual.target_utc.str[:4] < "2025")]
    te = annual[(annual.lead == k) & (annual.issue_utc >= CUT)]
    train, _, _ = select(tr, panel[mode])
    test, sources, structural = select(te, panel[mode])
    need(
        list(te.issue_utc) == list(f.issue_utc)
        and list(te.target_utc) == list(f.target_utc)
        and list(f.source_utc.fillna("")) == sources
        and np.array_equal(f.structural, structural),
        "Contemporaneous clock",
    )
    for key in ["linear", "climate", "native", "inclusive"]:
        need(np.array_equal(te[key], f[key]), "Raw model")
    train_y = (obs.reindex(tr.target_utc).to_numpy() >= 15).astype(int)
    fit = np.isfinite(train)
    open_ = np.isfinite(test)
    need(
        (len(tr), fit.sum(), train_y.sum(), train_y[fit].sum(), len(te), open_.sum())
        == tuple(
            rec[k]
            for k in ["calibration", "paired", "positive", "paired_positive", "test", "usable"]
        ),
        "Fit counts",
    )
    design = {
        "cal_native": ["logit"],
        "cal_mean": ["mean_forecast"],
        "matched": ["logit"],
        "bulletin_only": ["bulletin"],
        "joint": ["logit", "bulletin"],
    }

    def features(rows, values, keys):
        d = dict(
            logit=logit(np.clip(rows.native.to_numpy(), 1e-6, 1 - 1e-6)),
            bulletin=values,
            mean_forecast=rows.mean_forecast.to_numpy(),
        )
        return np.column_stack([d[x] for x in keys])

    resid = []
    for name, columns in design.items():
        paired = not name.startswith("cal_")
        eligible = fit if paired else np.ones(len(tr), bool)
        mask = open_ if paired else np.ones(len(te), bool)
        expected = f.cal_native.to_numpy().copy()
        if eligible.any():
            model = rec["models"][name]
            need(model["inputs"] == columns and model["n"] == eligible.sum(), "Predictor set")
            xx = features(tr, train, columns)[eligible]
            theta = np.array(model["coef"])
            mu = model["intercept"]
            diff = expit(xx @ theta + mu) - train_y[eligible]
            norm = np.max(np.abs(np.r_[diff.sum(), xx.T @ diff + theta])) / len(xx)
            need(norm < 1e-5, f"Convex calibration stationarity {norm}")
            resid.append(norm)
            expected[mask] = expit(features(te, test, columns)[mask] @ theta + mu)
        need(np.allclose(expected, f[name], rtol=0, atol=2e-12), "Calibrated probability " + name)
    need(
        np.array_equal(np.where(open_, test >= 5, f.cal_native), f.binary) and (f.zero == 0).all(),
        "Binary control",
    )
    return resid


def scores(root, k, mode, f, obs):
    def info(name):
        d = tab(root / (name + ".csv"))
        return d[(d.clock == mode) & (d.lead == k)]

    truth = (obs.reindex(f.target_utc).to_numpy() >= 15).astype(float)
    tm = pd.DatetimeIndex(pd.to_datetime(f.issue_utc, utc=True))
    block = (tm.dayofyear.to_numpy() - 1) // 28
    ids = np.unique(block)
    rng = np.random.default_rng(140727)
    w = rng.multinomial(len(ids), np.ones(len(ids)) / len(ids), 10000)

    def mask(r):
        return f.source_utc.notna().to_numpy() if r.scope == "paired" else np.ones(len(f), bool)

    for r in info("scores").itertuples():
        use = mask(r)
        metric(r, truth[use], f[r.method].to_numpy()[use], True)
    for r in info("costs").itertuples():
        use = mask(r)
        decision = f[r.method].to_numpy()[use] >= 1 / (1 + r.miss_cost)
        y = truth[use].astype(bool)
        fp = (decision & ~y).sum()
        fn = (~decision & y).sum()
        need(
            (r.n, r.hits, r.false_alarms, r.misses, r.correct_negatives)
            == (len(y), (decision & y).sum(), fp, fn, (~decision & ~y).sum()),
            "Action counts",
        )
        if len(y):
            number((fp + r.miss_cost * fn) / len(y), r.cost_per_bin)
    for r in info("calibration").itertuples():
        p = f[r.method].to_numpy()
        select = mask(r) & (p >= r.low) & ((p < r.high) | (r.high == 1))
        need(select.sum() == r.n, "Calibration bin")
        if r.n:
            number(p[select].mean(), r.mean)
            number(truth[select].mean(), r.frequency)
    for r in info("gaps").itertuples():
        use = mask(r)
        if not use.any():
            need(r.n == 0 and pd.isna(r.delta), "Empty comparison")
            continue
        a, b = f[r.a].to_numpy(), f[r.b].to_numpy()
        loss = (a - b) * (a + b - 2 * truth)
        number(loss[use].mean(), r.delta)
        if pd.isna(r.low):
            need(np.array_equal(a[use], b[use]), "Missing interval")
            continue
        n = np.array([(use & (block == j)).sum() for j in ids])
        sums = np.array([loss[use & (block == j)].sum() for j in ids])
        good = (w @ n) > 0
        ci = np.quantile((w[good] @ sums) / (w[good] @ n), [0.025, 0.975])
        number(ci[0], r.low)
        number(ci[1], r.high)
        delete = (sums.sum() - sums) / (n.sum() - n)
        number(delete.min(), r.delete_min)
        number(delete.max(), r.delete_max)


def run(a):
    meta = json.loads((a.run / "seal.json").read_bytes())
    need(
        meta["cutoff"] == CUT and len(meta["annual"]) == len(meta["parameters"]) == 9,
        "Receipt counts",
    )
    for name, hh in meta["files"].items():
        need(sha256((a.run / name).read_bytes()).hexdigest() == hh, "Identity")
    modified = json.loads((HERE.parent / "kp/sources.json").read_bytes())["modified"]
    for year in (2023, 2024):
        need(
            parsedate_to_datetime(modified[f"Kp_def{year}.wdc"]) < pd.Timestamp(CUT),
            "Label eligibility",
        )
    obs = tab(a.data / "observations.csv").set_index("target_utc", verify_integrity=True).kp_thirds
    annual = tab(a.run / "annual.csv")
    f = tab(a.run / "forecast.csv")
    verify_annual(a, annual, meta, obs, tab(a.rolling / "recent.csv"))
    rates = tab(a.tables / "annual.csv")
    for r in rates.itertuples():
        sel = annual[annual.lead == r.lead]
        if r.issue_year != "all":
            sel = sel[sel.issue_utc.str.startswith(str(r.issue_year))]
        metric(
            r,
            (obs.reindex(sel.target_utc).to_numpy() >= 15).astype(float),
            sel[r.method].to_numpy(),
            True,
        )
    archive = {m: exogenous(a.data, m) for m in ("wmo", "header", "modified")}
    gradients = []
    for rec in meta["parameters"]:
        k, mode = rec["lead"], rec["clock"]
        v = f[(f.lead == k) & (f.clock == mode)]
        gradients.extend(calibration(rec, annual, v, archive, obs))
        scores(a.tables, k, mode, v, obs)
    need(len(gradients) == 36, "Expected logistic fits")
    print(
        json.dumps(
            dict(
                status="passed",
                annual_rows=len(annual),
                combined_rows=len(f),
                logistic_optima=len(gradients),
                max_normalized_gradient=max(gradients),
                numeric_checks=audit.SCORES,
                scope="Separate raw features, labels, clocks, model receipts, calibration predictions, losses, cost counts and intervals",
            ),
            indent=2,
        )
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for n in ["recent", "data", "rolling", "run", "tables"]:
        p.add_argument("--" + n, required=True, type=Path)
    run(p.parse_args())
