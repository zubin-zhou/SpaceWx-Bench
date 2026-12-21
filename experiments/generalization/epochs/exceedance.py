"""Train rolling Kp exceedance classifiers and combine on-time predictions, then seal for scoring."""

import argparse
from email.utils import parsedate_to_datetime
import json
from pathlib import Path
import warnings

import numpy as np
import pandas as pd
from scipy.special import logit
from sklearn.linear_model import LogisticRegression
from sklearn.exceptions import ConvergenceWarning
from threadpoolctl import threadpool_limits

from fit import (
    require,
    HERE,
    archives,
    features,
    hour,
    grid,
    infer,
    K,
    stamp,
    hash_array,
    save,
    digest,
)
from evaluate import read
from deadlines import match

PROTOCOL = "2213542c503b259a071c68d2ef384226c5937570f0b1e95f22ad080d91ce67a7"
WIRE = "87c1fbff7821cdf4df550fe78c561e5d369e95f5decf138157abe359d8851c1c"
KP = HERE.parent / "kp"
CUT = "2025-02-01T00:00:00Z"
END = "2025-01-01T00:00:00Z"
ERAS = ("header", "modified", "wmo")


def annual(source, reg, receipts, k, yr):
    origin, raw, kp = source
    close = hour(yr - 1, 12, 5)
    train = np.arange(hour(yr - 11), close - k - 4, 3, dtype=np.int64)
    test = grid("recent", yr, "Kp", k)
    require(train[-1] + k + 4 < close <= test[0] and np.all(train % 3 == 0), "Late label")
    x = features(origin, raw[: close - origin], train)
    y = (kp[train + k - origin] >= 5).astype(np.int64)
    z = features(origin, raw[: test[-1] - origin - 1], test)
    require(np.array_equal(train, train.astype("<i8")), "Issue type")
    expected = [
        r
        for r in reg["folds"]
        if r["era"] == "recent" and r["task"] == "Kp" and r["year"] == yr and r["lead"] == k
    ]
    require(len(expected) == 1, "Missing original fit")
    rec = expected[0]
    require(
        hash_array(train, "<i8") == rec["times"]
        and hash_array(x) == rec["x"]
        and hash_array(z) == rec["z"],
        "Changed features",
    )
    pred, ok = infer("entry", x, y, z)
    require(hash_array(train[ok], "<i8") == rec["complete_times"], "Context shift")
    receipts.append(
        dict(
            lead=k,
            year=yr,
            n=len(train),
            test=len(test),
            positive=int(y.sum()),
            complete=int(ok.sum()),
            positive_complete=int(y[ok].sum()),
            x=rec["x"],
            z=rec["z"],
            y=hash_array(y, "<i8"),
            cutoff=stamp(close),
            last_label=stamp(train[-1] + k + 4),
        )
    )
    return pd.DataFrame(
        dict(
            lead=k,
            issue_utc=[stamp(i) for i in test],
            target_utc=[stamp(i + k) for i in test],
            **pred,
        )
    )


def bulletins(data):
    path = KP / "wire.csv"
    require(digest(path) == WIRE, "Changed IEM archive")
    ncei = read(data / "updates.csv")
    iem = read(path)
    wire = iem[iem.state == "chosen"].set_index("scheduled_utc", verify_integrity=True)
    msg = ncei[["scheduled_utc", "target_utc", "cycle"]].copy()
    fields = [f"day{d}_h{h:02d}" for d in [1, 2] for h in range(0, 24, 3)]
    body = wire.reindex(msg.scheduled_utc)
    val = body[fields].to_numpy()
    ix = 8 * (msg.cycle.to_numpy() < 2) + np.arange(len(msg)) // 4 % 8
    msg["kp_thirds"] = val[np.arange(len(val)), ix]
    msg["issued_utc"] = body.issued_utc.to_numpy()
    msg["modified_utc"] = body.wmo_utc.to_numpy()
    return ncei, msg


def calibrate(k, mode, table, y, msg, params):
    # A subsequently modified NCEI file cannot be selected even for retrospective calibration.
    train = table[table.target_utc < END].copy()
    test = table[table.issue_utc >= CUT].copy()
    require(
        train.issue_utc.max() < END < CUT <= test.issue_utc.min() and train.target_utc.max() < END,
        "Calibration/test boundary",
    )
    cases = msg[msg.modified_utc.notna() & (msg.modified_utc < CUT)]
    kind = "header" if mode == "header" else "modified"
    tr = match(train, cases, kind)
    te = match(test, msg, kind)
    require(tr.target_utc.isin(y.index).all(), "Missing calibration label")
    yt = y.reindex(tr.target_utc).to_numpy().astype(int)
    base = tr.bulletin.notna().to_numpy()
    use = te.bulletin.notna().to_numpy()
    require(not np.any(use) or base.sum() > 50, "No paired calibration sample")
    record = dict(
        lead=k,
        clock=mode,
        calibration=len(tr),
        positive=int(yt.sum()),
        paired=int(base.sum()),
        paired_positive=int(yt[base].sum()),
        test=len(te),
        usable=int(use.sum()),
        models={},
    )
    tr["logit"] = logit(np.clip(tr.native, 1e-6, 1 - 1e-6))
    te["logit"] = logit(np.clip(te.native, 1e-6, 1 - 1e-6))

    def fit(name, cols, paired=False, fallback=None):
        mask = base if paired else np.ones(len(yt), bool)
        valid = use if paired else np.ones(len(te), bool)
        out = fallback.copy() if paired else np.full(len(te), np.nan)
        if np.any(mask):
            require(set(yt[mask]) == {0, 1}, "Degenerate probability calibration")
            model = LogisticRegression(C=1, solver="lbfgs", tol=1e-9, max_iter=4000)
            model.fit(tr.loc[mask, cols], yt[mask])
            if valid.any():
                out[valid] = model.predict_proba(te.loc[valid, cols])[:, 1]
            record["models"][name] = dict(
                inputs=cols,
                n=int(mask.sum()),
                coef=model.coef_.reshape(-1).tolist(),
                intercept=model.intercept_.item(),
            )
        require(np.isfinite(out).all(), "Calibration score")
        return out

    current = fit("cal_native", ["logit"])
    result = te[
        ["issue_utc", "target_utc", "lead", "native", "inclusive", "linear", "climate"]
    ].copy()
    result["clock"] = mode
    result["source_utc"] = te.scheduled_utc.fillna("")
    result["structural"] = te.structural.astype(int)
    result["zero"] = 0.0
    result["cal_native"] = current
    result["cal_mean"] = fit("cal_mean", ["mean_forecast"])
    result["matched"] = fit("matched", ["logit"], True, current)
    result["bulletin_only"] = fit("bulletin_only", ["bulletin"], True, current)
    result["joint"] = fit("joint", ["logit", "bulletin"], True, current)
    result["binary"] = np.where(use, te.bulletin >= 5, current)
    params.append(record)
    return result


def predict(a):
    require(digest(HERE / "exceedance.md") == PROTOCOL, "Study protocol")
    for name, h in json.loads((KP / "panel.json").read_bytes()).items():
        require(digest(a.data / name) == h, "Kp panel")
    meta = json.loads((KP / "sources.json").read_bytes())
    for yr in [2023, 2024]:
        require(
            parsedate_to_datetime(meta["modified"][f"Kp_def{yr}.wdc"]) < pd.Timestamp(CUT),
            "Annual calibration label unavailable",
        )
    obs = pd.read_csv(a.data / "observations.csv", nrows=(365 + 366) * 8)
    require(
        obs.target_utc.max() == "2024-12-31T21:00:00Z" and obs.target_utc.is_unique, "Annual labels"
    )
    y = obs.set_index("target_utc")["kp_thirds"] >= 15
    base = a.rolling / "recent.csv"
    reg = json.loads((a.rolling / "forecast.json").read_bytes())
    require(digest(base) == reg["files"]["recent"], "Changed rolling predictions")
    rolling = read(base)
    rolling = rolling[rolling.task == "Kp"].rename(columns={"native": "mean_forecast"})
    src = archives(a, "recent")
    ncei, iem = bulletins(a.data)
    estimates = []
    full = []
    records = []
    fits = []
    for k in K:
        data = pd.concat(
            [annual(src, reg, records, k, y0) for y0 in [2023, 2024, 2025]], ignore_index=True
        )
        keys = ["issue_utc", "target_utc", "lead"]
        f = data.merge(
            rolling[keys + ["mean_forecast"]], on=keys, how="left", validate="one_to_one"
        )
        require(np.isfinite(f.mean_forecast).all(), "Missing companion")
        full.append(f)
        for mode in ERAS:
            estimates.append(calibrate(k, mode, f, y, iem if mode == "wmo" else ncei, fits))
        print("Kp exceedance", k, "ready", flush=True)
    a.out.mkdir(parents=True, exist_ok=False)
    files = {}
    for name, rows in [("annual.csv", full), ("forecast.csv", estimates)]:
        file = a.out / name
        pd.concat(rows, ignore_index=True).to_csv(file, index=False, lineterminator="\n", mode="x")
        files[name] = digest(file)
    save(
        a.out / "seal.json",
        dict(protocol=PROTOCOL, annual=records, parameters=fits, files=files, cutoff=CUT),
    )
    print(
        "Sealed",
        sum(map(len, full)),
        "annual and",
        sum(map(len, estimates)),
        "combined rows",
        flush=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("recent", "data", "rolling", "out"):
        p.add_argument("--" + key, type=Path, required=True)
    p.add_argument("--cache", type=Path)
    p.add_argument("--history", type=Path)
    warnings.filterwarnings("error", category=ConvergenceWarning)
    with threadpool_limits(limits=1):
        predict(p.parse_args())
