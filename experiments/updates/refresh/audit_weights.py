"""Independent checkpoint evaluation. The readers do not import Torch or scikit-learn."""

import os

for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"
import math

import numpy as np
from scipy.special import erf, expit, softmax
from threadpoolctl import threadpool_limits
from pathlib import Path
from audit_data import (
    HERE,
    REFERENCE,
    args,
    require,
    sha,
    read_originals,
    reconstruct,
    views,
    load,
    put,
    hash_values,
)

TOL = np.array([0.003, 0.0002, 0.00004, 0.00004])
TASKS = ["Dst", "Kp", "entry", "occupancy"]


def inspect(path, cal, member):
    rec = load(path / "sealed.json")
    who = rec["identity"]
    require(who["calendar"] == cal and who["protocol"] == REFERENCE, "Changed view")
    require(who["names"] == list(views()) and who["targets"] == TASKS, "Ordering")
    require(
        who["calendar_code"] == sha(HERE / "windows.py")
        and who["learner"] == sha(HERE / ("tabular.py" if member == "fitted" else "attention.py")),
        "Source",
    )
    require(
        set(rec["artifacts"]) == {"weights.npz", "predictions.npy"}
        and all(sha(path / k) == v for k, v in rec["artifacts"].items()),
        "Artifact identity",
    )
    pred = np.load(path / "predictions.npy", allow_pickle=False)
    shape = (cal["n_test"], 13, 4)
    if member == "fitted":
        require(who["models"] == ["linear", "tree"] and who["ridge"] == 0.01, "Model")
        require(
            who["trees"]
            == dict(
                loss="squared_error",
                learning_rate=0.05,
                min_samples_leaf=20,
                max_bins=64,
                l2_regularization=1.0,
                early_stopping=False,
                random_state=0,
                max_leaf_nodes=15,
                max_iter=80,
            ),
            "Tree settings",
        )
        require(pred.shape == (*shape, 2) and pred.dtype == "<f8", "Tabular format")
    else:
        seed = int(member[7:])
        require(
            who["seed"] == seed and pred.shape == shape and pred.dtype == "<f4", "Attention format"
        )
        rep = rec["report"]
        require(
            rep["steps"] == math.ceil(cal["n_fit"] / 512) * 20
            and rep["epochs"] == 20
            and len(rep["train_loss"]) == 20
            and np.isfinite(rep["train_loss"]).all(),
            "Learning budget",
        )
        rng = np.random.default_rng(seed)
        expected = []
        for _ in range(20):
            rng.permutation(cal["n_fit"])
            expected.append(np.bincount(rng.integers(13, size=cal["n_fit"]), minlength=13).tolist())
        require(rep["examples_per_view"] == expected, "Sampled views")
    require(
        hash_values(pred, pred.dtype.str) == rec["prediction"] and np.isfinite(pred).all(),
        "Prediction ID",
    )
    require(np.min(pred[:, :, 2:]) >= 0 and np.max(pred[:, :, 2:]) <= 1, "Probability")
    return pred.astype(np.float64, copy=False)


def norm(x, pars, key):
    mu = x.mean(axis=-1, keepdims=True)
    sd = np.sqrt(((x - mu) ** 2).mean(axis=-1, keepdims=True) + 1.0e-5)
    return (x - mu) * pars[key + ".weight"] / sd + pars[key + ".bias"]


def affine(x, w, name):
    return x @ w[name + ".weight"].T + w[name + ".bias"]


def batch(z, m, w):
    # Only supplied channels enter this implementation, even before standardization.
    selected = np.zeros((len(z), 5, 216), dtype=np.float64)
    active = m & np.isfinite(z)
    selected[:, :, :72][active] = ((z - w["mean"][None, :, None]) / w["scale"][None, :, None])[
        active
    ]
    selected[:, :, 72:144] = active
    selected[:, :, 144:] = m
    x = affine(selected, w, "proj") + w["sensor"]
    for depth in (0, 1):
        head = f"encode.{depth}."
        y = affine(norm(x, w, head + "pre"), w, head + "qkv")
        q, k, v = [
            u.reshape(len(z), 5, 4, 16).transpose(0, 2, 1, 3) for u in np.split(y, 3, axis=-1)
        ]
        att = softmax(q @ k.swapaxes(-1, -2) * 0.25, axis=-1)
        h = (att @ v).transpose(0, 2, 1, 3).reshape(len(z), 5, 64)
        x += affine(h, w, head + "output")
        y = affine(norm(x, w, head + "ff.0"), w, head + "ff.1")
        x += affine(y * 0.5 * (1 + erf(y / np.sqrt(2.0))), w, head + "ff.3")
    out = affine(norm(x.mean(1), w, "head.0"), w, "head.1")
    out[:, :2] = out[:, :2] * w["spread"] + w["center"]
    out[:, 2:] = expit(out[:, 2:])
    return out


def network(path, x, y, z, pred):
    with np.load(path / "weights.npz", allow_pickle=False) as f:
        vals = {k: f[k].astype(np.float64) for k in f.files}
    for j in range(5):
        train = x[:, j, :][np.isfinite(x[:, j, :])]
        require(
            abs(train.mean() - vals["mean"][j]) < 1.0e-8
            and abs(train.std() - vals["scale"][j]) < 1.0e-8,
            "Scaling",
        )
    require(
        np.allclose(y[:, :2].mean(0), vals["center"], atol=1.0e-10, rtol=1.0e-10)
        and np.allclose(y[:, :2].std(0), vals["spread"], atol=1.0e-10, rtol=1.0e-10),
        "Target scaling",
    )
    err = np.zeros(4)
    for j, m in enumerate(views().values()):
        replacement = np.where(m, z[:5], 12345.0)
        require(np.array_equal(batch(replacement, m, vals), batch(z[:5], m, vals)), "Late input")
        pred2 = np.vstack([batch(z[i : i + 256], m, vals) for i in range(0, len(z), 256)])
        err = np.maximum(err, np.abs(pred2 - pred[:, j, :]).max(axis=0))
    require((err < TOL).all(), str(path.name) + " network discrepancy " + str(err))
    return dict(attention_error=err)


def line_test(par, x, y, z, pred):
    x = np.ascontiguousarray(x)
    good = np.isfinite(x)
    n = good.sum(0)
    avg = np.nansum(x, axis=0) / np.maximum(1, n)
    sig = np.sqrt(np.nansum((x - avg) ** 2, axis=0) / np.maximum(1, n))
    sig[sig == 0] = 1
    freq = n / len(x)
    require(
        np.allclose(par["mean"], avg, rtol=1.0e-10, atol=1.0e-9)
        and np.allclose(par["scale"], sig, rtol=1.0e-10, atol=1.0e-9)
        and np.array_equal(par["freq"], freq),
        "Linear scaling",
    )

    def apply(a):
        return np.column_stack((np.nan_to_num((a - avg) / sig), np.isfinite(a) - freq))

    mat = apply(x)
    coeff = par["coeff"]
    base = par["intercept"]
    residual = mat @ coeff + base - y
    grad = np.max(np.abs(mat.T @ residual / len(x) + 0.01 * coeff))
    avg_err = np.max(np.abs(residual.mean(0)))
    out = apply(z) @ coeff + base
    out[:, 2:] = np.clip(out[:, 2:], 0.0, 1.0)
    dev = np.max(np.abs(out - pred), axis=0)
    require(max(grad, avg_err) < 2.0e-8 and (dev < 2.0e-8).all(), "Linear solution")
    return dev, max(grad, avg_err)


def traverse(par, z):
    boundaries = par["offsets"]
    require(
        len(boundaries) == 81
        and boundaries[0] == 0
        and boundaries[-1] == len(par["left"])
        and (np.diff(boundaries) > 0).all(),
        "Offsets",
    )
    idx = np.broadcast_to(boundaries[:-1], (len(z), 80)).copy()
    # The stored child indexes are local to their tree. Iterate levels, not samples.
    row = np.arange(len(z))[:, None]
    for _ in range(15):
        leaf = par["is_leaf"][idx] != 0
        if leaf.all():
            break
        vals = z[row, par["feature_idx"][idx]]
        left = np.where(
            np.isfinite(vals), vals <= par["num_threshold"][idx], par["missing_go_to_left"][idx]
        )
        child = np.where(left, par["left"][idx], par["right"][idx])
        idx = np.where(leaf, idx, boundaries[:-1] + child)
    require(np.all(idx < boundaries[1:]) and np.all(par["is_leaf"][idx] == 1), "Traversal")
    return par["base"] + par["value"][idx].sum(1)


def classic(path, x, y, z, pred):
    err = np.zeros((2, 4))
    grad = 0.0
    with np.load(path / "weights.npz", allow_pickle=False) as f:
        index = set(f.files)

        def params(prefix):
            return {k[len(prefix) :]: f[k] for k in index if k.startswith(prefix)}

        for i, (key, mask) in enumerate(views().items()):
            block = z[:, mask]
            dev, loss = line_test(params(key + "_lin_"), x[:, mask], y, block, pred[:, i, :, 0])
            grad = max(grad, loss)
            err[0] = np.maximum(err[0], dev)
            for j, target in enumerate(TASKS):
                raw = traverse(params(key + "_" + target + "_"), block)
                fits = expit(raw) if j >= 2 else raw
                err[1, j] = max(err[1, j], np.max(np.abs(fits - pred[:, i, j, 1])))
    require((err[1] < 1.0e-10).all(), "Tree outputs")
    return dict(linear_error=err[0], gradient=np.array(grad), tree_error=err[1])


def run(a):
    require(1975 <= a.first <= a.last <= 2026, "Years")
    clocks = load(a.clocks)
    raw = read_originals(a)
    section = ["fitted"] if a.models == "tabular" else ["trained11", "trained37", "trained71"]
    errors = {}
    n = 0
    checks = {}
    for yr in range(a.first, a.last + 1):
        cal, x, y, z = reconstruct(raw, yr)
        require(cal == clocks[str(yr)], "Reconstruction")
        for member in section:
            path = a.root / member / str(yr)
            pred = inspect(path, cal, member)
            audit = classic if member == "fitted" else network
            estimates = audit(path, x, y, z, pred)
            for k, v in estimates.items():
                errors[k] = np.maximum(errors.get(k, 0.0), v)
            checks[f"{member}/{yr}"] = sha(path / "sealed.json")
            n += pred.size
        print(yr, n, "verified", flush=True)
    result = dict(
        start=a.first,
        stop=a.last,
        models=section,
        predictions=n,
        errors={k: v.tolist() for k, v in errors.items()},
        seals=checks,
        procedure=REFERENCE,
        clocks=sha(a.clocks),
        test_targets_used=False,
    )
    put(a.out, result)
    print(n, sha(a.out), result["errors"])


if __name__ == "__main__":
    p = args(__doc__)
    p.add_argument("--root", type=Path, required=True)
    p.add_argument("--models", choices=("tabular", "attention"), required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
