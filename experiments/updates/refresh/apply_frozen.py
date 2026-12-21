"""Apply the released attention parameters to the crossing study on CPU without PyTorch."""

import os

for k in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits

from apply_paired import ORDER
from train_paired import W, PLAN
from transit import GATES, PATHS, LAGS, BURSTS, INPUTS
from forecast import Trained, DEFAULT
from windows import (
    HERE,
    history,
    arguments,
    archive,
    array_id,
    check,
    save,
    read,
    grid,
    NAMES,
    sha,
    receipt,
)
from restore import destination


def issue(a, y, bounds, raw, feed):
    left, right = bounds[:2]
    annual = grid(y)[1]
    take = (annual >= left + 73) & (annual < right)
    dates = annual[take]
    model = Trained(a.weights, y)
    sources = {}
    original = []
    for tag in ORDER:
        label = "network" + tag[-2:] if tag.startswith("plain") else "attention-" + tag
        p = destination(a.fits, y, label)
        model.load(label)
        require = read(p / "sealed.json")
        check(
            model.receipts[label] == sha(p / "source.json") == require["source_receipt"],
            "Source checkpoint",
        )
        check(sha(p / "weights.npz") == require["artifacts"]["weights.npz"], "Local checkpoint")
        sources[tag] = sha(p / "sealed.json")
        if tag.startswith("plain"):
            check(
                sha(p / "predictions.npy") == require["artifacts"]["predictions.npy"],
                "Original forecast",
            )
            original.append(np.load(p / "predictions.npy", allow_pickle=False)[take].astype(float))
    before = history(raw, dates)
    visible = np.where(W, before, np.nan)
    wind = visible[:, 1:, 48:].copy()
    count = np.empty((len(dates), 3, 2, 4), dtype="u1")
    pred = np.empty((*count.shape, 9, 4), dtype="<f4")
    memory = {}
    for i, g in enumerate(GATES):
        for j, lag in enumerate(LAGS):
            idx = dates[:, None] - left - lag - np.arange(49, 25, -1)
            check(idx.min() >= 0 and np.all(idx.max(1) + left <= dates - 26), "Date")
            new = feed["M" + str(g)][idx].transpose(0, 2, 1)
            both = np.isfinite(wind) & np.isfinite(new)
            types = [wind, np.where(both, wind, np.nan), np.where(both, new, np.nan), new]
            for q, obs in enumerate(types):
                count[:, i, j, q] = np.isfinite(obs).sum((1, 2))
                x = visible.copy()
                x[:, 1:, 48:] = obs
                mark = array_id(x)
                if mark not in memory:
                    memory[mark] = np.stack(
                        [
                            model.predict(x, DEFAULT, "attention", tag[:-2], int(tag[-2:]))
                            for tag in ORDER
                        ],
                        axis=1,
                    )
                pred[:, i, j, q] = memory[mark]
    err = np.abs(
        np.stack([p[:, NAMES.index(DEFAULT)] for p in original], axis=1) - pred[:, 0, 0, 0, :3]
    ).max((0, 1))
    check((err < np.array([0.003, 0.0002, 0.00004, 0.00004])).all(), "Original attention")
    old, dst = [
        np.mean([p[:, NAMES.index(k)] for p in original], axis=0) for k in ("h48", "h48_24D")
    ]
    payload = dict(coverage=count, forecasts=pred, keys=dates, old=old, D=dst)
    return payload, dict(
        parameters=sources,
        plain_errors=err.tolist(),
        arrays={k: array_id(v, v.dtype.str) for k, v in payload.items()},
    )


def run(a):
    x, _ = archive(a)
    check(sha(HERE / "streams-inputs.json") == INPUTS, "Input manifest")
    layout = read(HERE / "streams-inputs.json")["segments"]
    a.out.mkdir(parents=True, exist_ok=False)
    records = {}
    for tag, bounds in BURSTS.items():
        with np.load(a.hours / (tag + ".npz"), allow_pickle=False) as f:
            feed = {k: f[k] for k in ("M1", "M45", "M60")}
        check(
            all(array_id(v) == layout[tag]["inputs"][k]["sha256"] for k, v in feed.items()),
            "MagNet",
        )
        for y in range(bounds[2], bounds[3] + 1):
            vals, info = issue(a, y, bounds, x, feed)
            key = f"{tag}_{y}.npz"
            np.savez_compressed(a.out / key, **vals)
            records[key] = info
            print(key, info["plain_errors"], flush=True)
    save(
        a.out / "learners.json",
        dict(
            plan=PLAN,
            algorithm="attention",
            order=ORDER,
            paths=PATHS,
            folds=records,
            program=sha(Path(__file__)),
            files=receipt(a.out, [a.out / k for k in records]),
        ),
    )


if __name__ == "__main__":
    p = arguments(__doc__)
    for name in ("weights", "fits", "hours"):
        p.add_argument("--" + name, type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
