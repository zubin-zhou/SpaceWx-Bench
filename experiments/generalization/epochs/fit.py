"""Three disjoint OMNI2 panels. Generate forecasts and seal them before evaluation."""

import argparse
from pathlib import Path
import sys
import warnings

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
HISTORY = HERE.parent / "dst-history"
sys.path.insert(0, str(HISTORY / "decision"))
import prepare as prior
from archives import hour, stamp, digest, design, save, require
from train import features, hash_array

PROTOCOL = "d3d25e9a223c71554256e24da7748c26f7f9e9f30ee585382a2b84b8a04ddea9"
TASKS = ("Dst", "Kp", "entry")
K = (24, 48, 72)
EXTRA = {"Dst": 2, "Kp": 4, "entry": 1}
OFFSET = {"Dst": 0, "Kp": 0, "entry": 24}
START = {"early": 1963, "historical": 1985, "recent": 2011}


def archives(args, era):
    """Original scalar reader and an independently decoded outcome-only Kp array."""
    first, x = prior.archive(era, args)
    folder = {"early": args.cache, "historical": args.history, "recent": args.recent}[era]
    cfg = prior.manifest() if era == "early" else design()
    kp = []
    for y in range(START[era], prior.BENCH[era][1] + 1):
        path = folder / f"omni2_{y}.dat"
        require(digest(path) == cfg["years"][str(y)]["sha256"], "Annual file changed")
        raw = np.loadtxt(path, usecols=[38])
        thirds = np.rint(raw * 0.3)
        require(
            np.array_equal(raw, np.rint(thirds * 10 / 3))
            and (thirds >= 0).all()
            and (thirds <= 27).all()
            and not np.ptp(raw.reshape(-1, 3), axis=1).any(),
            "Invalid Kp",
        )
        kp.append(thirds / 3)
    kp = np.concatenate(kp)
    require(len(x) == len(kp) and np.isfinite(x[:, 0]).all(), "Missing Dst or Kp")
    return first, x, kp


def entry_hours(dst):
    # Each element is an entry at the start of its hour. First day has no prior window.
    storms = dst <= -50
    active = np.r_[0, np.cumsum(storms)]
    return np.r_[np.zeros(24, dtype=bool), storms[24:] & (active[24:-1] == active[:-25])]


def label(task, ix, k, dst, kp):
    require(
        ix.min() >= 25 and ix.max() + k + EXTRA[task] - 1 <= len(dst), "Missing outcome interval"
    )
    if task == "Dst":
        return dst[ix + k]
    if task == "Kp":
        require(not np.any(ix % 3), "Kp must start at a UTC bin")
        return kp[ix + k]
    events = entry_hours(dst)
    count = np.r_[0, np.cumsum(events)]
    n = count[ix + k] - count[ix + k - 24]
    require(n.max() <= 1, "Two new entries in the same 24 hours")
    return n


def grid(era, year, task, k):
    stop = hour(prior.BENCH[era][1] + 1)
    return np.arange(hour(year), min(hour(year + 1), stop - k - EXTRA[task] + 2), 3, dtype="int64")


def infer(task, x, y, z):
    """The only inputs are eligible training rows and 24 lagged hours per issue."""
    ok = np.isfinite(x).all(axis=1)
    ready = np.isfinite(z).all(axis=1)
    require(
        ok.sum() > 500 and np.isfinite(x[:, :24]).all() and np.isfinite(z[:, :24]).all(), "History"
    )
    binary = task == "entry"
    if binary:
        require(set(np.unique(y[ok])) == {0, 1}, "No observed positive or negative")
    config = design()["tree"]
    if binary:
        config["loss"] = "log_loss"

    def predict(model, inputs):
        return model.predict_proba(inputs)[:, 1] if binary else model.predict(inputs)

    def tree(train, target):
        estimator = HistGradientBoostingClassifier if binary else HistGradientBoostingRegressor
        return predict(estimator(**config).fit(train, target), z)

    native = tree(x[ok], y[ok])
    inclusive = tree(x, y)
    small = x[ok, :24]
    center, scale = small.mean(axis=0), small.std(axis=0)
    require(np.min(scale) > 0, "Constant Dst channel")
    if binary:
        linear = LogisticRegression(C=1.0, solver="lbfgs", max_iter=2000, tol=1.0e-7)
    else:
        linear = Ridge(alpha=1.0, solver="cholesky")
    linear.fit((small - center) / scale, y[ok])
    current = predict(linear, (z[:, :24] - center) / scale)
    require(np.isfinite([native, inclusive, current]).all(), "Nonfinite forecast")
    return dict(
        native=native,
        inclusive=inclusive,
        linear=current,
        climate=y.mean(),
        strict=np.where(ready, native, np.nan),
        missing=np.isnan(z).sum(axis=1),
    ), ok


def fit_year(era, year, task, k, first, raw, kp):
    cutoff = hour(year - 1, 12, 5)
    bound = cutoff - first
    fit = np.arange(
        hour(year - 11), cutoff - k - EXTRA[task], 1 if task == "Dst" else 3, dtype="int64"
    )
    test = grid(era, year, task, k)
    require(fit[-1] + k + EXTRA[task] < cutoff <= test[0], "Forecast leakage")
    x = features(first, raw[:bound], fit)
    y = label(task, fit - first, k, raw[:bound, 0], kp[:bound])
    z = features(first, raw[: test[-1] - first - 1], test)
    pred, ok = infer(task, x, y, z)
    meta = dict(
        era=era,
        task=task,
        year=year,
        lead=k,
        cutoff=stamp(cutoff),
        last_available=stamp(fit[-1] + k + EXTRA[task]),
        n=len(fit),
        complete=int(ok.sum()),
        valid=len(test),
        first_issue=stamp(test[0]),
        last_issue=stamp(test[-1]),
        times=hash_array(fit, "<i8"),
        complete_times=hash_array(fit[ok], "<i8"),
        x=hash_array(x),
        y=hash_array(y),
        z=hash_array(z),
    )
    frame = pd.DataFrame(
        dict(
            era=era,
            task=task,
            lead=k,
            issue_utc=[stamp(i) for i in test],
            target_utc=[stamp(i + k - OFFSET[task]) for i in test],
            **pred,
        )
    )
    return frame, meta


def forecast(args):
    warnings.filterwarnings("error", category=ConvergenceWarning)
    require(digest(HERE / "protocol.md") == PROTOCOL, "Protocol changed")
    args.out.mkdir(exist_ok=False, parents=True)
    receipts = []
    with threadpool_limits(limits=1):
        for era, (a, b) in prior.BENCH.items():
            first, raw, kp = archives(args, era)
            chunks = []
            for year in range(a, b + 1):
                for task in TASKS:
                    for k in K:
                        df, meta = fit_year(era, year, task, k, first, raw, kp)
                        chunks.append(df)
                        receipts.append(meta)
                print(era, year, len(receipts), "completed folds", flush=True)
            path = args.out / (era + ".csv")
            pd.concat(chunks, ignore_index=True).to_csv(
                path, index=False, lineterminator="\n", mode="x"
            )
    require(len(receipts) == 234, "Number of fits")
    save(
        args.out / "forecast.json",
        dict(
            protocol=PROTOCOL,
            folds=receipts,
            files={e: digest(args.out / (e + ".csv")) for e in prior.BENCH},
        ),
    )


def cli():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("cache", "history", "recent", "out"):
        p.add_argument("--" + key, required=True, type=Path)
    return p


if __name__ == "__main__":
    forecast(cli().parse_args())
