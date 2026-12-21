"""Apply earlier availability patterns to already fitted, later-year predictions.
Only eligibility bits cross years. This program does not calculate test losses.
"""

import os

for variable in (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[variable] = "1"
from pathlib import Path

import numpy as np
from scipy.special import expit
from sklearn.ensemble._hist_gradient_boosting.common import PREDICTOR_RECORD_DTYPE
from sklearn.ensemble._hist_gradient_boosting._predictor import _predict_from_raw_data
from threadpoolctl import threadpool_limits
from windows import (
    HERE,
    PLAN,
    archive,
    arguments,
    GROUPS,
    VIEWS,
    NAMES,
    sha,
    save,
    check,
    hour,
    grid,
    history,
    read,
    array_id,
    receipt,
    verify,
)

DIAGNOSTICS = "46bf0141d5ede8af270def66dd6c9a37089744a6b8595029c3559f2e1e05ce86"
DONORS = tuple(range(1975, 1997))
VIEW = "h48_24W"


def original(source, y, view):
    folder = source / "fitted" / str(y)
    status = read(folder / "sealed.json")
    require = status["identity"]
    check(
        require["learner"] == sha(HERE / "tabular.py") and require["protocol"] == PLAN,
        "Tree experiment",
    )
    cal = require["calendar"]
    check(cal["year"] == y and cal["test_views"][VIEW] == array_id(view), "Original features")
    verify(folder, status["artifacts"])
    pred = np.load(folder / "predictions.npy", allow_pickle=False)
    check(
        pred.shape == (len(view), 13, 4, 2) and array_id(pred) == status["prediction"],
        "Baseline shape",
    )
    return folder, pred[:, NAMES.index(VIEW), :, 1]


def convert(params, features):
    # The pinned sklearn 1.7.2 numeric reader needs only these node fields.
    # Validate all children and feature indices before passing arrays to Cython.
    offsets = params["offsets"]
    check(
        len(offsets) == 81 and offsets[0] == 0 and offsets[-1] == len(params["is_leaf"]),
        "Tree count",
    )
    trees = []
    for a, b in zip(offsets[:-1], offsets[1:]):
        check(0 < b - a <= 29, "Leaf budget")
        nodes = np.zeros(int(b - a), dtype=PREDICTOR_RECORD_DTYPE)
        for key in (
            "value",
            "feature_idx",
            "num_threshold",
            "missing_go_to_left",
            "left",
            "right",
            "is_leaf",
        ):
            nodes[key] = params[key][a:b]
        check(
            (nodes["feature_idx"] >= 0).all() and (nodes["feature_idx"] < features).all(),
            "Split dimension",
        )
        check(
            np.isfinite(nodes["value"]).all() and not np.isnan(nodes["num_threshold"]).any(),
            "Non-finite tree",
        )
        for i, node in enumerate(nodes):
            if not node["is_leaf"]:
                check(
                    i < int(node["left"]) < len(nodes) and i < int(node["right"]) < len(nodes),
                    "Tree edges",
                )
        trees.append(nodes)
    return float(params["base"][0]), trees


def models(path, features):
    result = []
    with np.load(path / "weights.npz", allow_pickle=False) as file:
        for target in GROUPS:
            label = f"{VIEW}_{target}_"
            result.append(
                convert(
                    {k[len(label) :]: file[k] for k in file.files if k.startswith(label)}, features
                )
            )
    return result


def predict(estimators, design):
    x = np.ascontiguousarray(design, dtype=np.float64)
    pred = np.empty((len(x), 4), dtype="<f8")
    cat = np.empty((0, 8), np.uint32)
    idx = np.zeros(x.shape[1], np.uint32)
    for j, (base, trees) in enumerate(estimators):
        raw = np.full(len(x), base)
        one = np.empty_like(raw)
        for tree in trees:
            _predict_from_raw_data(tree, x, cat, cat, idx, 1, one)
            raw += one
        pred[:, j] = raw if j < 2 else expit(raw)
    check(np.isfinite(pred).all(), "Nonfinite prediction")
    return pred


def visibility(x, v, y, donor):
    check(donor in DONORS and donor < y, "Donor year")
    newer = v - hour(y) + hour(donor)
    indices = newer[:, None] - np.arange(49, 25, -1)
    check(
        indices.min() >= hour(donor)
        and indices.max() < hour(donor + 1)
        and indices.max() < hour(y)
        and indices.max() - hour(donor) < 365 * 24,
        "Donor clock",
    )
    return np.isfinite(x[indices, 1:]).transpose(0, 2, 1)


def run(a):
    check(
        a.first == 1975 and a.last in (2025, 2026) and sha(HERE / "diagnostics.md") == DIAGNOSTICS,
        "Scope",
    )
    x, _ = archive(a)
    a.out.mkdir(exist_ok=False, parents=True)
    entries = {}
    for y in range(1997, a.last + 1):
        v = grid(y)[1]
        values = history(x, v)
        truthfree = values[:, VIEWS[VIEW]]
        folder, base = original(a.tabular, y, truthfree)
        trees = models(folder, truthfree.shape[1])
        present = np.isfinite(values[:, 1:, -24:])
        output = np.empty((len(v), 23, 4), dtype="<f8")
        changes = np.zeros((len(v), 23), dtype=np.uint8)
        for j in range(23):
            allowed = np.ones_like(present) if not j else visibility(x, v, y, DONORS[j - 1])
            snapshot = values.copy()
            snapshot[:, 1:, -24:][~allowed] = np.nan
            modified = snapshot[:, VIEWS[VIEW]]
            check(
                np.array_equal(snapshot[:, :, :48], values[:, :, :48], equal_nan=True)
                and np.array_equal(snapshot[:, 0], values[:, 0], equal_nan=True),
                "Unexpected mask location",
            )
            extra = (present & ~allowed).sum(axis=(1, 2))
            changes[:, j] = extra
            check(
                np.array_equal(np.isnan(modified).sum(1) - np.isnan(truthfree).sum(1), extra),
                "Count mismatch",
            )
            out = predict(trees, modified)
            check(
                np.allclose(out[extra == 0], base[extra == 0], atol=1e-12, rtol=0.0),
                "Changed no-op",
            )
            output[:, j] = out
        file = a.out / f"{y}.npz"
        np.savez_compressed(file, predictions=output, additional=changes)
        entries[y] = dict(
            predictions=array_id(output),
            counts=array_id(changes, "u1"),
            n=len(v),
            fit=sha(folder / "sealed.json"),
        )
        print(y, entries[y]["predictions"][:16], flush=True)
    paths = [a.out / f"{y}.npz" for y in entries]
    save(
        a.out / "sealed.json",
        dict(
            years=entries,
            reference=DIAGNOSTICS,
            program=sha(Path(__file__)),
            donors=DONORS,
            artifacts=receipt(a.out, paths),
        ),
    )


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--tabular", type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
