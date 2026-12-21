"""Fit the 13 information sets on the same yearly calendar. Nothing is scored here."""

import os

for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"

from pathlib import Path
import sys
import time
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor, HistGradientBoostingClassifier
import sklearn
from threadpoolctl import threadpool_limits

from windows import (
    HERE,
    PLAN,
    archive,
    arrays,
    arguments,
    sha,
    array_id,
    NAMES,
    GROUPS,
    VIEWS,
    check,
    save,
    read,
    verify,
    receipt,
)

TREE = dict(
    loss="squared_error",
    learning_rate=0.05,
    min_samples_leaf=20,
    max_bins=64,
    l2_regularization=1.0,
    early_stopping=False,
    random_state=0,
    max_leaf_nodes=15,
    max_iter=80,
)
L2 = 0.01


def linear(x, y):
    flag = np.isfinite(x)
    n = np.maximum(1, flag.sum(axis=0))
    mean = np.where(flag, x, 0).sum(axis=0) / n
    freq = flag.mean(axis=0)
    centered = np.where(flag, x - mean, 0)
    scale = np.sqrt(np.einsum("ij,ij->j", centered, centered) / n)
    scale[scale == 0] = 1
    design = np.hstack((centered / scale, flag - freq))
    intercept = y.mean(axis=0)
    coeff = np.linalg.solve(
        design.T @ design + len(x) * L2 * np.eye(design.shape[1]), design.T @ (y - intercept)
    )
    return dict(mean=mean, scale=scale, freq=freq, intercept=intercept, coeff=coeff)


def predict(line, z):
    ok = np.isfinite(z)
    x = np.hstack((np.where(ok, (z - line["mean"]) / line["scale"], 0), ok - line["freq"]))
    p = line["intercept"] + x @ line["coeff"]
    p[:, 2:] = np.clip(p[:, 2:], 0, 1)
    return p


def forest(x, y, j):
    if j < 2:
        est = HistGradientBoostingRegressor(**TREE)
    else:
        check(set(np.unique(y)) == {0, 1}, "Class absent")
        est = HistGradientBoostingClassifier(**{**TREE, "loss": "log_loss"})
    est.fit(x, y)
    return est


def parameters(est):
    check(len(est._predictors) == 80 and all(len(a) == 1 for a in est._predictors), "Fitted trees")
    nodes = [group[0].nodes for group in est._predictors]
    check(all(not x["is_categorical"].any() for x in nodes), "Unexpected split")
    offsets = np.cumsum([0] + [len(x) for x in nodes], dtype=np.int32)
    data = np.concatenate(nodes)
    ans = {
        k: data[k]
        for k in (
            "value",
            "feature_idx",
            "num_threshold",
            "missing_go_to_left",
            "left",
            "right",
            "is_leaf",
        )
    }
    ans.update(offsets=offsets, base=est._baseline_prediction.reshape(1))
    return ans


def run_fold(raw, year, folder, meta):
    x, y, z, info = arrays(raw, year)
    identity = {**meta, "calendar": info}
    status = folder / "sealed.json"
    if status.exists():
        old = read(status)
        check(old["identity"] == identity, "Refuse to modify existing fold")
        verify(folder, old["artifacts"])
        print("Checked sealed year", year, flush=True)
        return
    folder.mkdir(exist_ok=False)
    pred = np.empty((len(z), len(VIEWS), 4, 2), dtype="<f8")
    weights = {}
    start = time.monotonic()
    for i, (view, mask) in enumerate(VIEWS.items()):
        fit = x[:, mask]
        test = z[:, mask]
        check(array_id(test) == info["test_views"][view], "View")
        model = linear(fit, y)
        pred[:, i, :, 0] = predict(model, test)
        weights.update({f"{view}_lin_{k}": v for k, v in model.items()})
        for j, target in enumerate(GROUPS):
            tree = forest(fit, y[:, j], j)
            pred[:, i, j, 1] = tree.predict(test) if j < 2 else tree.predict_proba(test)[:, 1]
            weights.update({f"{view}_{target}_{k}": v for k, v in parameters(tree).items()})
        print(
            year,
            view,
            "fits",
            4 * (i + 1),
            "elapsed",
            round(time.monotonic() - start, 1),
            flush=True,
        )
    check(
        np.isfinite(pred).all() and ((pred[:, :, 2:] >= 0) & (pred[:, :, 2:] <= 1)).all(),
        "Prediction",
    )
    p = folder / "predictions.npy"
    q = folder / "weights.npz"
    np.save(p, pred, allow_pickle=False)
    np.savez_compressed(q, **weights)
    save(
        status,
        dict(identity=identity, artifacts=receipt(folder, [p, q]), prediction=array_id(pred)),
    )
    print(year, "sealed", sha(status), flush=True)


def run(a):
    root = a.out.resolve()
    root.mkdir(exist_ok=True, parents=True)
    raw = archive(a)
    meta = dict(
        learner=sha(Path(__file__)),
        calendar_code=sha(HERE / "windows.py"),
        protocol=PLAN,
        sklearn=sklearn.__version__,
        numpy=np.__version__,
        python=sys.version.split()[0],
        ridge=L2,
        trees=TREE,
        names=list(NAMES),
        targets=list(GROUPS),
        models=["linear", "tree"],
    )
    print(meta, flush=True)
    with threadpool_limits(limits=1):
        for year in range(a.first, a.last + 1):
            run_fold(raw, year, root / str(year), meta)
    files = [root / str(i) / "sealed.json" for i in range(a.first, a.last + 1)]
    print("Verified", len(files), "annual seals", flush=True)


if __name__ == "__main__":
    run(arguments(__doc__).parse_args())
