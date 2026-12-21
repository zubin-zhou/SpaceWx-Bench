"""Fit small, fixed bulletin calibrators on earlier labels and predict the public feature rows.

Inputs are two sealed snapshots. This module has no test-label reader. Its
tree export is a numerical description, not a pickled executable object.
"""

import argparse
import json
from pathlib import Path
import warnings
import numpy as np
import pandas as pd
from scipy.special import logit
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LogisticRegression
from threadpoolctl import threadpool_limits
from snapshots import CUT, HERE, KEY, PROTOCOL, VALUES, READY, digest, need, write_json

LOCK = "81d0bec7b4760dc68ed6983c7062272c42bf098c06af5829e9352edeb7d7c494"
METHODS = ["constant", "raw", "latest", "timing", "history", "tree_timing", "tree_history"]
GROUP = ["task", "clock", "cycle"]
SHAPE = ["x", "has_0", "has_1", "has_2", "has_3", "d_0", "d_1", "d_2", "d_3"]


def read(path):
    return pd.read_csv(path, dtype={"period": str}, float_precision="round_trip")


def load(folder):
    need(
        digest(HERE / "protocol.md") == PROTOCOL and digest(folder / "snapshots.json") == LOCK,
        "Feature design",
    )
    meta = json.loads((folder / "snapshots.json").read_bytes())
    need(meta["fit_utc"] == CUT and meta["protocol"] == PROTOCOL, "Wrong cutoff")
    frames = []
    for name in ("train.csv", "test.csv"):
        need(digest(folder / name) == meta["files"][name], "Snapshot hash")
        rows = read(folder / name)
        cols = KEY + VALUES + READY
        if name == "train.csv":
            cols += ["event", "label_copy_utc"]
        need(list(rows) == cols and not rows.duplicated(KEY).any(), "Schema or keys")
        for i, k in enumerate(VALUES):
            mask = rows[k].notna()
            p = rows.loc[mask, READY[i]]
            need(
                (rows[READY[i]].notna() == mask).all()
                and (rows.loc[mask, "cycle"] >= i).all()
                and (p <= rows.loc[mask, "decision_utc"]).all(),
                "Future or absent version",
            )
        frames.append(rows)
    a, b = frames
    need(
        a.decision_utc.max() < CUT <= b.scheduled_utc.min()
        and a.label_copy_utc.max() < CUT
        and set(a.event.dropna()) == {0, 1},
        "Date or event",
    )
    return a, b


def inputs(rows, task):
    v = rows[VALUES].to_numpy()
    flag = np.isfinite(v)
    n = len(rows)
    idx = np.where(flag, np.arange(4), -1).max(axis=1)
    ok = idx >= 0
    raw = v[np.arange(n), idx]
    latest = raw if task == "D4" else logit(np.clip(raw, 0.005, 0.995))
    if task == "D4":
        diff = (np.rint(v * 3) - np.rint(latest[:, None] * 3)) / 3
    else:
        diff = logit(np.clip(v, 0.005, 0.995)) - latest[:, None]
    # Zeros never denote a new measurement. Presence is encoded separately.
    z = np.column_stack([np.where(ok, latest, 0), flag, np.where(flag, diff, 0)])
    need(z.shape == (n, len(SHAPE)) and np.isfinite(z).all(), "Input coding")
    return ok, np.where(raw >= 5, 1.0, 0.0) if task == "D4" else raw, z


def reduced(z, method):
    if method == "latest":
        return z[:, :1]
    if method.endswith("timing"):
        z = z.copy()
        z[:, 5:] = 0
    return z


def describe(est):
    if isinstance(est, LogisticRegression):
        return dict(bias=est.intercept_.item(), coefficients=est.coef_.ravel().tolist())
    trees = []
    for stages in est._predictors:
        need(len(stages) == 1, "Binary learner required")
        nodes = []
        for v in stages[0].nodes:
            if v["is_leaf"]:
                nodes.append([float(v["value"])])
            else:
                need(not v["is_categorical"] and np.isfinite(v["num_threshold"]), "Numerical tree")
                nodes.append(
                    [
                        int(v["feature_idx"]),
                        float(v["num_threshold"]),
                        int(v["left"]),
                        int(v["right"]),
                    ]
                )
        trees.append(nodes)
    return dict(bias=est._baseline_prediction.item(), trees=trees)


def fit(a, b, task):
    ok, _, train = inputs(a, task)
    valid = a.event.notna().to_numpy()
    use = ok & valid
    y = a.event.to_numpy()
    default = float(y[valid].mean())
    ready, raw, test = inputs(b, task)
    need(use.sum() > 100 and min(y[use].sum(), (1 - y[use]).sum()) > 10, "Insufficient examples")
    predictions = b[KEY].copy()
    predictions["available"] = test[:, 1:5].sum(axis=1).astype(int)
    predictions["revised"] = (test[:, 5:] != 0).any(axis=1).astype(int)
    predictions["constant"] = default
    predictions["raw"] = np.where(ready, raw, default)
    models = {}
    for method in METHODS[2:]:
        x = reduced(train[use], method)
        z = reduced(test[ready], method)
        if method.startswith("tree"):
            est = HistGradientBoostingClassifier(
                loss="log_loss",
                max_iter=60,
                learning_rate=0.05,
                max_leaf_nodes=7,
                min_samples_leaf=30,
                l2_regularization=1.0,
                early_stopping=False,
                random_state=4177,
            )
        else:
            est = LogisticRegression(
                solver="lbfgs", fit_intercept=True, C=1.0, max_iter=1000, tol=1.0e-9
            )
        est.fit(x, y[use])
        p = np.full(len(b), default)
        p[ready] = est.predict_proba(z)[:, 1]
        predictions[method] = p
        models[method] = describe(est)
    v = predictions[METHODS].to_numpy()
    need(np.isfinite(v).all() and v.min() >= 0 and v.max() <= 1, "Probability range")
    if a.cycle.iloc[0] == 0:
        need(
            np.array_equal(predictions.timing, predictions.history)
            and np.array_equal(predictions.tree_timing, predictions.tree_history),
            "Negative control",
        )
    info = dict(
        total=len(a),
        labeled=int(valid.sum()),
        available=int(ok.sum()),
        fit=int(use.sum()),
        positive=int(y[use].sum()),
        rate=default,
        max_label_copy=a.label_copy_utc.max(),
        last_decision=a.decision_utc.max(),
        test=len(b),
        models=models,
    )
    return predictions, info


def forecast(source, out):
    a, b = load(source)
    out.mkdir(exist_ok=False, parents=True)
    parts = []
    receipt = []
    with threadpool_limits(limits=1), warnings.catch_warnings():
        warnings.filterwarnings("error", category=ConvergenceWarning)
        for (task, clock, j), train in a.groupby(GROUP, sort=False):
            test = b[(b.task == task) & (b.clock == clock) & (b.cycle == j)]
            p, meta = fit(train, test, task)
            parts.append(p)
            receipt.append(dict(task=task, clock=clock, cycle=int(j), **meta))
    result = pd.concat(parts).sort_index()
    need(len(receipt) == 16 and result[KEY].equals(b[KEY]), "Incomplete issue calendar")
    result.to_csv(out / "probabilities.csv", index=False, mode="x", lineterminator="\n")
    write_json(
        out / "models.json", dict(protocol=PROTOCOL, clock=CUT, columns=SHAPE, groups=receipt)
    )
    write_json(
        out / "seal.json",
        dict(
            protocol=PROTOCOL,
            features=LOCK,
            rows=len(result),
            files={k: digest(out / k) for k in ["models.json", "probabilities.csv"]},
        ),
    )
    print(
        len(receipt) * 5,
        "fits,",
        len(result),
        "decisions. Sealed probabilities",
        digest(out / "probabilities.csv"),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rows", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    forecast(a.rows, a.out)
