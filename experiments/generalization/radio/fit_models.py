"""Fit one isolated annual forecast problem, or replay the frozen 24 folds.

Only a folder of train.csv, test.csv and fold.json is needed by --fold.
No DSD file or test label is read. Use one thread per process.
"""

from argparse import ArgumentParser
import csv
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys

for var in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[var] = "1"

VIEWS = "530a229f9f6232f7a58d3fee4939b209ecb887868ab1aafd452f36f7f9a9cee4"
KEY = ("target_utc", "lead", "decision_utc")
INPUTS = ("obs", "weekly", "daily", "both")
ALG = ("ridge", "tree")
SEED = 202612


def check(ok, label):
    if not ok:
        raise ValueError(label)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def load(path):
    return json.loads(path.read_bytes())


def read(path):
    with path.open(encoding="ascii", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def write(path, rows):
    with path.open("x", encoding="ascii", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def save(path, obj):
    raw = (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
    with path.open("xb") as f:
        if path.suffix == ".gz":
            with gzip.GzipFile(mode="wb", filename="", mtime=0, fileobj=f) as g:
                g.write(raw)
        else:
            f.write(raw)


def prepared(folder):
    cfg = load(folder / "fold.json")
    year = cfg["year"]
    lead = cfg["lead"]
    check(2019 <= year <= 2026 and lead in (24, 48, 72), "Fold")
    stop = cfg["cutoff"]
    check(stop == f"{year - 1}-12-05T00:00:00Z", "Cutoff")
    training, test = [], []
    for group, rows in (("train", training), ("test", test)):
        path = folder / (group + ".csv")
        check(sha(path) == cfg[group], group + " digest")
        rows.extend(read(path))
        check(len(rows) == cfg[group + "_count"], group + " coverage")
        when = ""
        for r in rows:
            target = r["target_utc"]
            issue = r["decision_utc"]
            check(target > when and int(r["lead"]) == lead, "Order or lead")
            when = target
            check(
                datetime.fromisoformat(target) - datetime.fromisoformat(issue)
                == timedelta(hours=lead),
                "Target",
            )
            check(r["latest_release"] <= issue, "Late input")
            if group == "test":
                check(
                    target[:4] == str(year)
                    and issue > stop
                    and "observed" not in r
                    and "label_release" not in r,
                    "No test outcomes",
                )
            else:
                check(target < r["label_release"] < stop, "Late label")
    check(list(test[0]) + ["label_release", "observed"] == list(training[0]), "Schema")
    check(list(test[0])[:4] == [*KEY, "latest_release"], "Keys")
    return cfg, training, test


def export_tree(model):
    forest = []
    for predictors in model._predictors:
        check(len(predictors) == 1, "Expected scalar loss")
        rows = []
        for v in predictors[0].nodes:
            check(not v["is_categorical"], "Unexpected split")
            if v["is_leaf"]:
                rows.append(float(v["value"]))
            else:
                rows.append(
                    [
                        int(v["feature_idx"]),
                        float(v["num_threshold"]),
                        int(v["left"]),
                        int(v["right"]),
                    ]
                )
        forest.append(rows)
    return dict(intercept=float(model._baseline_prediction[0, 0]), trees=forest)


def fit(folder, dest):
    import numpy as np
    import sklearn
    from sklearn.ensemble import HistGradientBoostingRegressor
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler
    from threadpoolctl import threadpool_limits

    cfg, train, test = prepared(folder)
    y = np.asarray([int(r["observed"]) - int(r["persistence"]) for r in train], dtype=np.float64)
    offset = np.asarray([int(r["persistence"]) for r in test], dtype=np.float64)

    def matrix(rows, names):
        return np.asarray([[int(r[k]) for k in names] for r in rows], dtype=np.float64)

    dest.mkdir(parents=True, exist_ok=False)
    preds = [{k: r[k] for k in KEY} for r in test]
    specs = {}
    with threadpool_limits(limits=1):
        for kind in INPUTS:
            cols = [
                k
                for k in list(test[0])[4:]
                if (
                    not k.startswith(("weekly_", "daily_"))
                    or kind == "both"
                    or k.startswith(kind + "_")
                )
            ]
            X = matrix(train, cols)
            # Select columns on the training fold alone.
            ok = np.ptp(X, axis=0) > 0
            names = [k for k, m in zip(cols, ok, strict=True) if m]
            X = np.ascontiguousarray(X[:, ok])
            Z = matrix(test, names)
            scaler = StandardScaler()
            ridge = Ridge(alpha=10, solver="cholesky").fit(scaler.fit_transform(X), y)
            a = offset + ridge.predict(scaler.transform(Z))
            tree = HistGradientBoostingRegressor(
                loss="absolute_error",
                learning_rate=0.05,
                max_iter=100,
                max_leaf_nodes=7,
                min_samples_leaf=30,
                l2_regularization=1,
                early_stopping=False,
                random_state=SEED,
            ).fit(X, y)
            b = offset + tree.predict(Z)
            check(
                np.isfinite(a).all() and np.isfinite(b).all() and tree.n_iter_ == 100, "Regression"
            )
            for r, u, v in zip(preds, a, b, strict=True):
                r["ridge_" + kind] = float(u)
                r["tree_" + kind] = float(v)
            specs[kind] = dict(
                columns=names,
                ridge=dict(
                    mean=scaler.mean_.tolist(),
                    scale=scaler.scale_.tolist(),
                    intercept=float(ridge.intercept_),
                    coef=ridge.coef_.tolist(),
                ),
                tree=export_tree(tree),
            )
    save(dest / "models.json.gz", specs)
    write(dest / "prediction.csv", preds)
    report = dict(
        fold=sha(folder / "fold.json"),
        prediction=sha(dest / "prediction.csv"),
        model=sha(dest / "models.json.gz"),
        numpy=np.__version__,
        sklearn=sklearn.__version__,
        python=sys.version.split()[0],
        rows=len(test),
        train=len(train),
        last_label=cfg["last_label"],
        cutoff=cfg["cutoff"],
        lead=cfg["lead"],
        year=cfg["year"],
    )
    save(dest / "receipt.json", report)
    print(folder.name, report["train"], report["rows"], report["prediction"], flush=True)


def whole(root, dest, jobs):
    from concurrent.futures import ThreadPoolExecutor

    check(sha(root / "views.json") == VIEWS, "Unexpected study")
    files = load(root / "views.json")["files"]
    order = [f"{year}-{k}" for year in range(2019, 2027) for k in (72, 48, 24)]
    check(set(files) == set(order), "Folds")
    dest.mkdir(parents=True, exist_ok=False)

    def one(key):
        check(sha(root / key / "fold.json") == files[key], "Different split")
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(Path(__file__).resolve()),
                "--fold",
                str(root / key),
                "--out",
                str(dest / key),
            ],
            check=True,
        )
        return load(dest / key / "receipt.json")

    with ThreadPoolExecutor(max_workers=jobs) as pool:
        checked = dict(zip(order, pool.map(one, order), strict=True))
    combined = []
    models = {}
    for k, v in checked.items():
        check(
            v["fold"] == files[k]
            and sha(dest / k / "prediction.csv") == v["prediction"]
            and sha(dest / k / "models.json.gz") == v["model"],
            "Fold output",
        )
        combined.extend(read(dest / k / "prediction.csv"))
        with gzip.open(dest / k / "models.json.gz", "rb") as f:
            models[k] = json.load(f)
    combined.sort(key=lambda r: (r["target_utc"], -int(r["lead"])))
    write(dest / "predictions.csv", combined)
    save(dest / "models.json.gz", models)
    receipt = dict(
        views=VIEWS,
        folds=checked,
        rows=len(combined),
        models=sha(dest / "models.json.gz"),
        predictions=sha(dest / "predictions.csv"),
        script=sha(Path(__file__)),
    )
    save(dest / "seal.json", receipt)
    print("Sealed", receipt["rows"], sha(dest / "seal.json"), flush=True)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    a = p.add_mutually_exclusive_group(required=True)
    a.add_argument("--fold", type=Path)
    a.add_argument("--views", type=Path)
    p.add_argument("--jobs", type=int, default=1, choices=[1, 2])
    p.add_argument("--out", type=Path, required=True)
    opt = p.parse_args()
    if opt.fold:
        fit(opt.fold, opt.out)
    else:
        whole(opt.views, opt.out, opt.jobs)
