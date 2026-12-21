"""Freeze forecasts on a paired grid, before scoring and without a test-label argument."""

import argparse
import csv
from gzip import GzipFile
from hashlib import sha256
import io
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits
from hours import HERE, FEEDS, LAGS, N, TEST, identity, indices, write, digest, need, design, stamp

SUPPORT = "019dce4ad55434df77571ea3d5983f2a221f982fdd14ab4a18130eb53f079679"
SOURCE = "71d3a4a03ded8d21ffa601211ad9b01355a68c35c126a1d44f019d6748cd8e59"
SINGLE = ("M45", "O", "M1")
PAIR = {"PM": "M45", "PO": "O"}
MIX = {"MM": ("M45", "M45"), "MO": ("M45", "O"), "OM": ("O", "M45"), "OO": ("O", "O")}
SETS = (*SINGLE, *PAIR, *MIX)
COLUMNS = ["segment", "lead", "issue_utc", "target_utc", "mean"] + [
    s + "_" + k for s in SETS for k in ("emit", "native", "inclusive")
]


def inputs(folder):
    need(
        digest(folder / "hours.json") == SOURCE and digest(HERE / "support.md") == SUPPORT,
        "Source or support lock",
    )
    receipt = json.loads((folder / "hours.json").read_bytes())
    values = {}
    for p in N:
        with np.load(folder / (p + ".npz"), allow_pickle=False) as f:
            need(
                set(f.files) == set(FEEDS) | ({"labels"} if p == "train_a" else set()),
                "Input scope",
            )
            values[p] = {k: f[k] for k in FEEDS}
            for k, x in values[p].items():
                info = receipt["segments"][p]["inputs"][k]
                valid = np.isfinite(x)
                need(
                    x.shape == (N[p], 4)
                    and identity(x) == info["sha256"]
                    and (valid.all(axis=1) == valid.any(axis=1)).all()
                    and valid.all(axis=1).sum() == info["complete"],
                    "Feature hash or scope",
                )
            if p == "train_a":
                y = f["labels"]
                need(
                    y.shape == (N[p],) and np.isfinite(y).all() and (y == np.rint(y)).all(),
                    "Training labels",
                )
                b = "".join(
                    stamp(p, i).replace("Z", "+00:00") + f",{int(v)}\n" for i, v in enumerate(y)
                )
                need(
                    sha256(b.encode()).hexdigest() == receipt["training_values"],
                    "Training values changed",
                )
    return values, y


def window(x, ix):
    # Feature order: variable, then ascending lag-bin time.
    need(ix.min() >= 25 and ix.max() - 2 < len(x), "Hours before issue")
    return x[ix[:, None] + np.arange(-25, -1)].transpose(0, 2, 1).reshape(len(ix), 96).copy()


def master(est):
    trees = []
    for group in est._predictors:
        need(len(group) == 1, "Unexpected tree count")
        nodes = []
        for node in group[0].nodes:
            if node["is_leaf"]:
                nodes.append([float(node["value"])])
            else:
                # A split solely on missingness sends every finite value left.
                # Write a symbolic value rather than a non-standard JSON Infinity.
                threshold = float(node["num_threshold"])
                need(
                    not node["is_categorical"]
                    and not np.isnan(threshold)
                    and not np.isneginf(threshold),
                    "Numerical split",
                )
                if np.isposinf(threshold):
                    need(not node["missing_go_to_left"], "Empty child at missing-only split")
                nodes.append(
                    [
                        int(node["feature_idx"]),
                        "finite" if np.isposinf(threshold) else threshold,
                        int(node["missing_go_to_left"]),
                        int(node["left"]),
                        int(node["right"]),
                    ]
                )
        need(len(nodes) <= 29, "Tree size")
        trees.append(nodes)
    need(len(trees) == 80, "Tree stages")
    return dict(bias=est._baseline_prediction.item(), trees=trees)


def models(train, labels, lead, config):
    ix = indices("train_a", lead)
    y = labels[ix + lead]
    x = {s: window(train[s], ix) for s in FEEDS}
    ready = {s: np.isfinite(v).all(axis=1) for s, v in x.items()}
    sizes = {s: int(m.sum()) for s, m in ready.items()}
    need(sizes["M60"] == 0 and all(sizes[s] >= 500 for s in SINGLE), "Changed feed eligibility")
    same = ready["M45"] & ready["O"]
    need(same.sum() >= 500, "Common training size")
    estimators = {}
    info = {}
    for source in (*SINGLE, *PAIR):
        z = x[PAIR.get(source, source)]
        for kind in ("native", "inclusive"):
            q = source + "_" + kind
            if source in PAIR and kind == "inclusive":
                estimators[q] = estimators[PAIR[source] + "_" + kind]
                continue
            if kind == "inclusive":
                keep = np.ones(len(ix), bool)
            elif source in PAIR:
                keep = same
            else:
                keep = ready[source]
            est = HistGradientBoostingRegressor(**config).fit(z[keep], y[keep])
            info[q] = dict(
                issues=int(keep.sum()),
                first=stamp("train_a", ix[keep][0]),
                last=stamp("train_a", ix[keep][-1]),
                last_key=stamp("train_a", ix[keep][-1] + lead),
                membership=identity(ix[keep]),
                x=identity(z[keep]),
                y=identity(y[keep]),
                **master(est),
            )
            estimators[q] = est
    return estimators, dict(
        lead=lead, mean=float(y.mean()), eligible=sizes, paired=int(same.sum()), models=info
    )


def predict(data, p, lead, fits, mean):
    ix = indices(p, lead)
    x = {k: window(data[p][k], ix) for k in SINGLE}
    joint = np.isfinite(x["O"]) & np.isfinite(x["M45"])
    cols = []
    for source in SETS:
        if source in MIX:
            model, channel = MIX[source]
            values = np.where(joint, x[channel], np.nan)
        else:
            model = source
            values = x[PAIR.get(source, source)]
        emit = np.isfinite(values).all(axis=1)
        cols.append(emit.astype(np.int8))
        for name in ["native", "inclusive"]:
            v = fits[model + "_" + name].predict(values)
            need(np.isfinite(v).all(), "Invalid output")
            cols.append(v)
    for i, t in enumerate(ix):
        yield [p, lead, stamp(p, t), stamp(p, t + lead), mean, *[z[i] for z in cols]]


def compress(buf, path):
    with GzipFile(filename=str(path), mode="xb", mtime=0, compresslevel=6) as f:
        f.write(buf)
    return dict(sha256=sha256(buf).hexdigest(), uncompressed=len(buf))


def run(folder, out):
    cfg = design()
    data, y = inputs(folder)
    out.mkdir(parents=True, exist_ok=False)
    f = io.StringIO(newline="")
    writer = csv.writer(f, lineterminator="\n")
    writer.writerow(COLUMNS)
    result = []
    for lead in LAGS:
        trees, meta = models(data["train_a"], y, lead, cfg["tree"])
        result.append(meta)
        for p in TEST:
            writer.writerows(predict(data, p, lead, trees, meta["mean"]))
        print("Frozen", lead, "hours", meta["eligible"], "matched", meta["paired"], flush=True)
    pred = compress(f.getvalue().encode("ascii"), out / "forecast.csv.gz")
    weights = compress(
        (json.dumps(result, separators=(",", ":"), allow_nan=False) + "\n").encode(),
        out / "models.json.gz",
    )
    n = sum(len(indices(p, h)) for p in TEST for h in LAGS)
    need(len(f.getvalue().splitlines()) == n + 1, "Forecast count")
    write(
        out / "seal.json",
        dict(
            inputs=SOURCE,
            support=SUPPORT,
            forecasts=pred,
            models=weights,
            rows=n,
            configurations=list(SETS),
            test_labels_opened=False,
            ineligible={"M60": "zero complete training hours"},
        ),
    )
    print("Forecasts", n, "seal", digest(out / "seal.json"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    a = parser.parse_args()
    with threadpool_limits(limits=1):
        run(a.hours, a.out)
