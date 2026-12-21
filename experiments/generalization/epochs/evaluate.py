"""Score the sealed rolling forecasts, including severity-independent event probabilities."""

import json
from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from weighted import apply_counts
from fit import (
    prior,
    archives,
    cli,
    grid,
    label,
    entry_hours,
    stamp,
    digest,
    require,
    PROTOCOL,
    HERE,
    TASKS,
    K,
    OFFSET,
    save,
)

REFS = {
    "early": "3707eb848516ae00f4c1d951947c273395d7ce95cc2a8a62ba1c9d4cc5939c2b",
    "historical": "88832feb64ca4f10b66dfa2cfdfb1c0dc6370c5051bea911e07e4261646447d6",
    "recent": "5fe845d851480acaa725f758b5c68cb1ca798ea587facd3062702de3b39d669e",
}
N = 10000
BINS = [0, 0.01, 0.025, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.0000001]


def read(path):
    return pd.read_csv(path, float_precision="round_trip")


def historical(d, era, ref):
    require(digest(ref) == REFS[era], "Incorrect reference set")
    old = read(ref)
    x = d[(d.task == "Dst") & (d.lead == 24)].reset_index(drop=True)
    require(
        x[["issue_utc", "target_utc"]].equals(old[["issue_utc", "target_utc"]]),
        "Changed forecast keys",
    )
    cols = {"strict": "strict", "ridge": "linear", "missing_cells": "missing"}
    if era != "early":
        cols.update(native="native", inclusive="inclusive")
    errors = {}
    for a, b in cols.items():
        require(
            np.allclose(old[a], x[b], atol=1.0e-8, rtol=0, equal_nan=True),
            "Historical regression " + a,
        )
        errors[a] = float(np.nanmax(np.abs(old[a] - x[b])))
    return dict(n=len(x), max_abs=errors)


def rates(y, x):
    require(np.all((x >= 0) & (x <= 1)) and np.isin(y, [0, 1]).all(), "Probability range")
    z = np.clip(x, 1.0e-6, 1 - 1.0e-6)
    return dict(
        positive=int(y.sum()),
        base_rate=y.mean(),
        mean_probability=x.mean(),
        log_loss=-np.mean(y * np.log(z) + (1 - y) * np.log(1 - z)),
        average_precision=average_precision_score(y, x) if y.sum() > 0 else None,
    )


def metrics(y, x, event):
    good = np.isfinite(x)
    if not good.any():
        return dict(n=0)
    a, b = y[good], x[good]
    obj = dict(n=len(a))
    sq = (a - b) ** 2
    if event:
        obj.update(brier=sq.mean(), **rates(a, b))
    else:
        obj.update(rmse=np.sqrt(sq.mean()), mae=np.abs(a - b).mean())
    return obj


def policy(g):
    """Build complete services from predictions only. Earlier values cannot cross target keys."""
    q = g[g.lead == 24].copy()
    for k in [48, 72]:
        v = g[g.lead == k][["target_utc", "issue_utc", "strict"]].rename(
            columns={"issue_utc": "t" + str(k), "strict": "v" + str(k)}
        )
        q = q.merge(v, on="target_utc", how="inner", validate="one_to_one")
    require((q.t72 < q.t48).all() and (q.t48 < q.issue_utc).all(), "Update order")
    q["used"] = np.select([q.strict.notna(), q.v48.notna(), q.v72.notna()], [24, 48, 72], default=0)
    q["stale"] = q.strict.fillna(q.v48).fillna(q.v72)
    return q


def pairings(g):
    policies = {}
    bases = ["linear", "climate", "native", "inclusive"]
    if g.task.iloc[0] == "Dst":
        bases.insert(0, "persistence")
    for col in bases:
        policies["reuse_" + col] = g.stale.fillna(g[col]).to_numpy()
        policies["now_" + col] = g.strict.fillna(g[col]).to_numpy()
    for col in bases:
        policies[col] = g[col].to_numpy()
    base = bases[0] if "persistence" in bases else "climate"
    edges = [("reuse_" + b, "now_" + b) for b in bases]
    edges.extend(
        [
            ("reuse_" + base, "native"),
            ("reuse_" + base, "inclusive"),
            ("inclusive", "native"),
            ("native", "linear"),
            ("native", "climate"),
        ]
    )
    return policies, edges


def uncertainty(y, pred, time, event):
    names = list(pred)
    loss = (np.column_stack(list(pred.values())) - y[:, None]) ** 2
    require(np.isfinite(loss).all(), "Nonfinite service")

    def scale(z):
        return z if event else np.sqrt(z)

    out = {}
    for name, bucket in [
        ("block", time.year * 100 + (time.dayofyear - 1) // 28),
        ("year", time.year),
    ]:
        codes, inv = np.unique(bucket, return_inverse=True)
        totals = np.zeros((len(codes), loss.shape[1] + 1))
        np.add.at(totals, inv, np.column_stack([loss, np.ones(len(y))]))
        rng = np.random.default_rng(140727)
        design = codes // 100 if name == "block" else np.zeros(len(codes))
        mult = []
        for year in np.unique(design):
            size = int((design == year).sum())
            mult.append(rng.multinomial(size, np.full(size, 1 / size), size=N))
        draw = apply_counts(np.column_stack(mult), totals)
        vals = scale(draw[:, :-1] / draw[:, -1:])
        out[name] = dict(zip(names, vals.T))
        if name == "year":
            r = totals.sum(axis=0) - totals
            out["delete"] = dict(zip(names, scale(r[:, :-1] / r[:, -1:]).T))
    out["est"] = dict(zip(names, scale(loss.mean(axis=0))))
    return out


def evaluate(args):
    manifest = json.loads((args.out / "forecast.json").read_bytes())
    require(
        digest(HERE / "protocol.md") == manifest["protocol"] == PROTOCOL
        and len(manifest["folds"]) == 234,
        "Fit seal",
    )
    for era in prior.BENCH:
        require(
            digest(args.out / (era + ".csv")) == manifest["files"][era], "Changed forecast " + era
        )
    args.tables.mkdir(exist_ok=False, parents=True)
    horizons, coverage, contrasts, calibration, annual = [], [], [], [], []
    refs = {}
    for era, (a, b) in prior.BENCH.items():
        d = read(args.out / (era + ".csv"))
        require(
            d.era.eq(era).all()
            and set(d.task) == set(TASKS)
            and set(d.lead) == set(K)
            and (d.strict.isna() == (d.missing > 0)).all()
            and (d.strict.isna() | (d.native == d.strict)).all(),
            "Gates",
        )
        require(not d.duplicated(["task", "issue_utc", "lead"]).any(), "Duplicate issue")
        if args.references:
            ref = (
                args.references
                / ("decision" if era == "early" else "dst-history")
                / (era + "-models.csv")
            )
            refs[era] = historical(d, era, ref)
        first, x, kp = archives(args, era)
        entries = entry_hours(x[:, 0])
        for task, panel in d.groupby("task"):
            event = task == "entry"
            prefix = dict(era=era, task=task)
            q = policy(panel)
            for k, z in panel.groupby("lead"):
                t = np.concatenate([grid(era, year, task, k) for year in range(a, b + 1)])
                require(
                    z.issue_utc.tolist() == [stamp(t0) for t0 in t]
                    and z.target_utc.tolist() == [stamp(t0 + k - OFFSET[task]) for t0 in t],
                    "Grid or lead",
                )
                truth = label(task, t - first, k, x[:, 0], kp)
                if event:
                    # Count each episode just once, including the final issue window.
                    distinct = int(entries[t[0] - first + k - 24 : t[-1] - first + k].sum())
                else:
                    distinct = None
                for name in ("strict", "native", "inclusive", "linear", "climate"):
                    pred = z[name].to_numpy()
                    info = dict(
                        **prefix, lead=k, method=name, scheduled=len(z), unique_entries=distinct
                    )
                    horizons.append(dict(**info, **metrics(truth, pred, event)))
                    if event:
                        for left, right in zip(BINS, BINS[1:]):
                            use = (pred >= left) & (pred < right)
                            calibration.append(
                                dict(
                                    **info,
                                    lo=left,
                                    hi=min(right, 1),
                                    n=int(use.sum()),
                                    mean=float(pred[use].mean()) if use.any() else None,
                                    frequency=float(truth[use].mean()) if use.any() else None,
                                )
                            )
                if k == 24:
                    truth24 = dict(zip(z.target_utc, truth))
                    persistence = dict(zip(z.target_utc, x[t - first - 2, 0]))
            time = pd.DatetimeIndex(pd.to_datetime(q.issue_utc, utc=True))
            q["persistence"] = q.target_utc.map(persistence)
            y = q.target_utc.map(truth24).to_numpy()
            require(len(q) == len(truth24) - 16 and np.isfinite(y).all(), "Alignment support")
            coverage.append(
                dict(
                    **prefix,
                    aligned=len(q),
                    absent=int(q.strict.isna().sum()),
                    from48=int((q.used == 48).sum()),
                    from72=int((q.used == 72).sum()),
                    unresolved=int((q.used == 0).sum()),
                    changed_positive=int(y[q.used.isin([48, 72])].sum()) if event else None,
                    positives=int(y.sum()) if event else None,
                )
            )
            pred, edges = pairings(q)
            stat = uncertainty(y, pred, time, event)
            for i, j in edges:
                info = dict(
                    **prefix,
                    a=i,
                    b=j,
                    metric="Brier" if event else "RMSE",
                    a_score=stat["est"][i],
                    b_score=stat["est"][j],
                    delta=stat["est"][i] - stat["est"][j],
                    changed=int(np.count_nonzero(pred[i] != pred[j])),
                )
                for scheme in ("block", "year", "delete"):
                    dif = stat[scheme][i] - stat[scheme][j]
                    info[scheme + "_lo"], info[scheme + "_hi"] = np.quantile(
                        dif, [0, 1] if scheme == "delete" else [0.025, 0.975]
                    )
                contrasts.append(info)
            for year in np.unique(time.year):
                mask = time.year == year
                for name, fc in pred.items():
                    annual.append(
                        dict(**prefix, year=year, method=name, **metrics(y[mask], fc[mask], event))
                    )
        print("Scored", era, flush=True)
    for name, rows in [
        ("horizons", horizons),
        ("coverage", coverage),
        ("contrasts", contrasts),
        ("calibration", calibration),
        ("annual", annual),
    ]:
        pd.DataFrame(rows).to_csv(
            args.tables / (name + ".csv"),
            mode="x",
            index=False,
            lineterminator="\n",
            float_format="%.12g",
        )
    save(args.tables / "regression.json", {"source_checks": refs, "verified": bool(refs)})


if __name__ == "__main__":
    p = cli()
    p.add_argument("--tables", type=Path, required=True)
    p.add_argument("--references", type=Path, help="Original time-transfer/outputs directory")
    with threadpool_limits(limits=1):
        evaluate(p.parse_args())
