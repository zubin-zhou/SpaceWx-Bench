"""Generate all W forecasts from sealed attention and linear parameters, without scoring.
The hourly cache is local. Only prediction files and fit receipts need cross-platform comparison.
"""

import os

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"

from pathlib import Path
import numpy as np
from windows import (
    HERE,
    arguments,
    archive,
    history,
    sha,
    read,
    save,
    array_id,
    verify,
    check,
    SEEDS,
    grid,
    NAMES,
    receipt,
)
from train_paired import version, SCHEMES, W, PLAN, YEARS
from transit import BURSTS, INPUTS, PATHS, LAGS, GATES

ORDER = [k + str(j) for k in ("plain", *SCHEMES) for j in SEEDS]


def cache(a):
    from relay import external

    check(a.magnet is not None, "MagNet archive required")
    a.out.mkdir(exist_ok=False, parents=True)
    for tag, box in external(a.magnet):
        np.savez_compressed(a.out / (tag + ".npz"), **{"M" + str(g): m for g, m in box.items()})
    print("Wrote checked hourly inputs")


def load_learner(a, member, y):
    key = member[:-2]
    seed = int(member[-2:])
    base = key == "plain"
    dense = a.job == "linear"
    if base:
        alias = "fitted" if dense else f"trained{seed}"
        path = (a.tabular if dense else a.network) / alias / str(y)
    else:
        path = a.paired / a.job / member / str(y)
    meta = read(path / "sealed.json")
    verify(path, meta["artifacts"])
    pred = None
    if base:
        check(
            sha(path / "sealed.json") == read(a.data / "seals.json")[f"{alias}/{y}"],
            "Original learner",
        )
        pred = np.load(path / "predictions.npy", allow_pickle=False)
        if dense:
            pred = pred[..., 0]
    else:
        identity = meta["identity"]
        check(
            all(identity[k] == v for k, v in version(a.job).items())
            and identity["year"] == y
            and identity["seed"] == seed
            and identity["method"] == key,
            "New learner",
        )
    with np.load(path / "weights.npz", allow_pickle=False) as f:
        stem = "h48_24W_lin_" if base and dense else ""
        params = {k[len(stem) :]: f[k] for k in f.files if k.startswith(stem)}
    return params, pred, sha(path / "sealed.json")


def make_operator(values, device):
    if device is None:
        from tabular import predict

        return lambda panel: predict(values, panel[:, W])
    from attention import Model, normalized, BATCH, torch

    net = Model()
    net.load_state_dict({k: torch.from_numpy(values[k]) for k in net.state_dict()})
    net = net.to(device).eval()
    mask = torch.as_tensor(W[None, :, None, :], device=device)

    def apply(panel):
        with torch.inference_mode():
            x = torch.as_tensor(normalized(panel, values), device=device)
            outputs = torch.cat(
                [net(row, mask.expand(len(row), -1, -1, -1)) for row in x.split(BATCH)]
            )
            outputs[:, 2:] = torch.sigmoid(outputs[:, 2:])
            q = outputs.double().cpu().numpy()
            q[:, :2] = q[:, :2] * values["spread"] + values["center"]
        return q.astype("<f4")

    return apply


def one(a, x, tag, src, y, device):
    start, end, _, _ = BURSTS[tag]
    annual = grid(y)[1]
    good = (annual - 73 >= start) & (annual + 3 <= end)
    v = annual[good]
    z = history(x, v)
    natural = np.where(W, z, np.nan)
    update = natural[:, 1:, 48:].copy()
    coverage = np.empty((len(v), 3, 2, 4), dtype="u1")
    dtype = "<f8" if device is None else "<f4"
    computed = np.empty((len(v), 3, 2, 4, 9, 4), dtype=dtype)
    bases = []
    names = {}
    models = []
    for member in ORDER:
        params, pred, mark = load_learner(a, member, y)
        names[member] = mark
        if pred is not None:
            bases.append(pred[good].astype("<f8"))
        models.append(make_operator(params, device))
    result = {}
    for g, gate in enumerate(GATES):
        for q, lag in enumerate(LAGS):
            idx = v[:, None] - start - lag + np.arange(-49, -25)
            check(idx.min() >= 0 and (idx[:, -1] + start + 2 <= v - 24).all(), "Disclosure")
            feed = src["M" + str(gate)][idx].transpose(0, 2, 1)
            common = np.isfinite(feed) & np.isfinite(update)
            for r, values in enumerate(
                [update, np.where(common, update, np.nan), np.where(common, feed, np.nan), feed]
            ):
                coverage[:, g, q, r] = np.isfinite(values).sum((1, 2))
                panel = natural.copy()
                panel[:, 1:, 48:] = values
                check(not np.isfinite(panel[:, ~W]).any(), "Denied view")
                tag_id = array_id(panel[:, W])
                if tag_id not in result:
                    result[tag_id] = np.stack([apply(panel) for apply in models], axis=1)
                computed[:, g, q, r] = result[tag_id]
    err = np.max(
        np.abs(
            computed[:, 0, 0, 0, :3]
            - np.stack([b[:, NAMES.index("h48_24W")] for b in bases], axis=1)
        ),
        axis=(0, 1),
    )
    tol = np.array([0.003, 0.0002, 0.00004, 0.00004]) if device is not None else np.full(4, 1.0e-9)
    check(
        (err < tol).all()
        and np.isfinite(computed).all()
        and (computed[..., 2:] >= 0).all()
        and (computed[..., 2:] <= 1).all(),
        "Prediction values " + str(err),
    )
    old, dst = [sum(b[:, NAMES.index(k)] for b in bases) / 3.0 for k in ("h48", "h48_24D")]
    payload = dict(keys=v, coverage=coverage, forecasts=computed, old=old, D=dst)
    meta = dict(
        parameters=names,
        plain_errors=err.tolist(),
        arrays={k: array_id(v, v.dtype.str) for k, v in payload.items()},
    )
    return payload, meta


def run(a):
    if a.job == "cache":
        cache(a)
        return
    check(a.last >= 2020 and sha(HERE / "streams-inputs.json") == INPUTS, "Transfer")
    if a.job == "linear":
        check(a.device == "cpu" and a.pci is None, "Linear device")
        dev = None
    else:
        from attention import make_device

        dev = make_device(a.device, a.pci)
    x, _ = archive(a)
    specs = read(HERE / "streams-inputs.json")["segments"]
    a.out.mkdir(exist_ok=False, parents=True)
    targets = {}
    for tag, (_, _, begin, end) in BURSTS.items():
        with np.load(a.hours / (tag + ".npz"), allow_pickle=False) as f:
            src = {"M" + str(g): f["M" + str(g)] for g in GATES}
        check(
            all(array_id(q) == specs[tag]["inputs"][k]["sha256"] for k, q in src.items()),
            "Input recovery",
        )
        for y in range(begin, end + 1):
            payload, meta = one(a, x, tag, src, y, dev)
            path = a.out / (tag + "_" + str(y) + ".npz")
            np.savez_compressed(path, **payload)
            targets[path.name] = meta
            print(
                a.job,
                path.name,
                payload["forecasts"].size,
                "ordinary check",
                meta["plain_errors"],
                flush=True,
            )
    check(len(targets) == len(YEARS), "Years")
    save(
        a.out / "learners.json",
        dict(
            plan=PLAN,
            algorithm=a.job,
            order=ORDER,
            paths=PATHS,
            folds=targets,
            program=sha(Path(__file__)),
            files=receipt(a.out, [a.out / k for k in targets]),
        ),
    )


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("job", choices=("cache", "linear", "attention"))
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--pci")
    for k in ("magnet", "tabular", "network", "paired", "data", "hours"):
        p.add_argument("--" + k, type=Path)
    run(p.parse_args())
