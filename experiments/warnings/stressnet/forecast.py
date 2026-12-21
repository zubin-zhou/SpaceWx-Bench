"""Recreate all checkpoint forecasts on outcome-free grids. No test scoring."""

import os, sys, csv

for var in [
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "BLIS_NUM_THREADS",
]:
    os.environ[var] = "1"
os.environ["HIP_VISIBLE_DEVICES"] = "-1"
os.environ["CUDA_VISIBLE_DEVICES"] = ""
from grid import (
    HERE,
    TASKS,
    SEEDS,
    data,
    periods,
    grid,
    check,
    np,
    Path,
    SimpleNamespace,
    hashlib,
)

sys.path.insert(0, str(HERE.parent / "neural"))
from models import candidates
from spacewx.selection import values
from threadpoolctl import threadpool_limits
import torch, argparse, json


def predict(k, path, compare=None):
    out = {}
    split = data(k)
    ref = [
        r
        for r in csv.DictReader((HERE.parent / "neural/results/cost.csv").open())
        if r["task"] == k
    ]
    for period in periods(k):
        g = grid(k, period)
        out[period + "_pin"] = np.array(g.signature)
    for m in ["ridge", "boost", "mlp", "resnet"]:
        for seed in SEEDS if m in ("mlp", "resnet") else (0,):
            (r,) = [v for v in ref if v["model"] == m and int(v["seed"]) == seed]
            for j, (spec, model) in enumerate(candidates(k, m, split.train, seed)):
                key = f"{m}_{seed}_{j}"
                for period in periods(k):
                    g = grid(k, period)
                    a = model(SimpleNamespace(x=g.x))
                    check(a.shape == (len(g.x),) and np.isfinite(a).all(), "Finite prediction")
                    if k != "D6":
                        check(((a >= 0) & (a <= 1)).all(), "Probability")
                    out[period + "_" + key] = a
                if r["chosen"] == spec:
                    y = values(k, model, split.test)
                    if compare:
                        d = compare / k / "fixed" / f"{m}_{seed}"
                        target = np.load(d / "prediction.npy", allow_pickle=False)
                        check(np.array_equal(target, y), "Previous nominal predictions")
                    diff = max(
                        float(
                            np.max(
                                np.abs(
                                    out[t + "_" + key][grid(k, t).inverse[grid(k, t).starts]]
                                    - y[grid(k, t).idx]
                                )
                            )
                        )
                        for t in periods(k)[1:]
                    )
                    check(diff < 1e-4, "Nominal mismatch")
                    print(k, m, seed, spec, diff, flush=True)
    path.mkdir(parents=True, exist_ok=True)
    with (path / (k + ".npz")).open("xb") as f:
        np.savez_compressed(f, **out)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--previous", type=Path)
    p.add_argument("tasks", nargs="+", choices=TASKS)
    args = p.parse_args()
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    with threadpool_limits(1):
        for task in args.tasks:
            predict(task, args.out, args.previous)
