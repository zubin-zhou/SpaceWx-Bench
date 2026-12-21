"""Reproduce exactly the training masks used for trees and refit the other two learners.
No transfer feed or test target is used here. One file per learner, year, mode and seed.
"""

import os

for name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

import sys
import time
from pathlib import Path
import numpy as np

from windows import (
    arguments,
    archive,
    arrays,
    HERE,
    check,
    sha,
    read,
    save,
    hour,
    array_id,
    VIEWS,
    verify,
    SEEDS,
)

PLAN = "67b0f49e8b1a14b064604a6065cab2fb57bf48d3871f492dab730f1ad4ab33eb"
NETWORK = "9cfdc76394de3e0f6323c35f377cb3de663cc61ac84bbc14927fe0d1aaa2f3fe"
RIDGE = "f1b45c09580a118ae890d47a34c985b12f78d9372b6680f756ef273bcefe02cd"
FIRST = "656b793f0eb65bb92edaf73075a1809f2d4962fe163f3e2856b2ec799712bd1f"
YEARS = (2001, 2002, 2003, 2004, 2011, 2012, 2013, 2019, 2020)
W = VIEWS["h48_24W"]
SCHEMES = ("intact", "dispersed")


def make_table(x):
    starts = np.arange(hour(1975) + 2, hour(1985) - 25, 3)
    return np.isfinite(x[starts[:, None] + np.arange(24), 1:]).transpose(0, 2, 1).copy()


def altered(x, bank, year, seed, mode, record):
    rng = np.random.default_rng([year, seed])
    ii = rng.permutation(len(x))[: len(x) // 2]
    jj = rng.integers(len(bank), size=len(ii))
    draw = bank[jj].reshape(len(ii), 96)
    if mode == "dispersed":
        draw = np.column_stack([rng.permutation(v) for v in draw.T])
    out = x.copy()
    out[ii, 1:, 48:] = np.where(draw.reshape(-1, 4, 24), x[ii, 1:, 48:], np.nan)
    check(
        record["positions"] == array_id(ii, "<i8")
        and record["indices"] == array_id(jj, "<i8")
        and record["applied"] == array_id(draw, "u1")
        and record["features"] == array_id(out[:, W]),
        "Match original training",
    )
    check(
        np.array_equal(x[:, :, :48], out[:, :, :48], equal_nan=True)
        and np.array_equal(x[:, 0], out[:, 0]),
        "Allowed changes",
    )
    return out


def version(learner):
    path = HERE / ("attention.py" if learner == "attention" else "tabular.py")
    check(sha(path) == (NETWORK if learner == "attention" else RIDGE), "Original training source")
    check(sha(HERE / "learners.md") == PLAN and sha(HERE / "resilience.md") == FIRST, "Schemes")
    return dict(
        plan=PLAN,
        fit=sha(Path(__file__)),
        learner=learner,
        implementation=sha(path),
        windows=sha(HERE / "windows.py"),
    )


def run(a):
    seedlist = SEEDS if a.seed is None else (a.seed,)
    meta = version(a.learner)
    meta.update(numpy=np.__version__, python=sys.version.split()[0])
    if a.learner == "attention":
        import attention
        from attention import torch

        device = attention.make_device(a.device, a.pci)
        meta.update(torch=str(torch.__version__), device=str(device))
    else:
        check(a.device == "cpu" and not a.pci, "Linear device")
        from tabular import linear
    print(meta, flush=True)
    check(a.last >= 2020, "Annual data")
    raw = archive(a)
    bank = make_table(raw[0][: hour(1985)])
    start = time.monotonic()
    for year in YEARS:
        x, y, _, cal = arrays(raw, year)
        f = a.fitted / str(year) / "sealed.json"
        ref = read(f)
        prior = ref["identity"]
        check(
            prior["protocol"] == FIRST
            and prior["calendar"] == cal
            and prior["pattern_hash"] == array_id(bank, "u1"),
            "Training history",
        )
        for seed in seedlist:
            for method in SCHEMES:
                key = method + str(seed)
                inputs = altered(x, bank, year, seed, method, ref["experiments"][key])
                path = a.out / a.learner / key / str(year)
                receipt = path / "sealed.json"
                identity = dict(
                    meta,
                    source=sha(f),
                    year=year,
                    training=array_id(inputs),
                    labels=array_id(y),
                    seed=seed,
                    method=method,
                )
                if receipt.exists():
                    stored = read(receipt)
                    check(stored["identity"] == identity, "Different prior fit")
                    verify(path, stored["artifacts"])
                    print("Checked", year, key, flush=True)
                    continue
                path.mkdir(parents=True, exist_ok=False)
                params = path / "weights.npz"
                if a.learner == "attention":
                    s = attention.scaling(inputs, y)
                    net, details = attention.fit(inputs, y, s, seed, device)
                    values = {k: v.cpu().numpy() for k, v in net.state_dict().items()}
                    np.savez_compressed(params, **values, **s)
                    check(
                        details["epochs"] == 20 and np.isfinite(details["train_loss"]).all(),
                        "Training",
                    )
                else:
                    answer = linear(inputs[:, W], y)
                    np.savez_compressed(params, **answer)
                    details = dict(observations=len(x), columns=int(W.sum()))
                with np.load(params, allow_pickle=False) as z:
                    check(all(np.isfinite(z[k]).all() for k in z.files), "Parameters")
                save(
                    receipt,
                    dict(identity=identity, report=details, artifacts={"weights.npz": sha(params)}),
                )
                print(
                    a.learner,
                    year,
                    key,
                    "sealed",
                    sha(receipt),
                    "seconds",
                    round(time.monotonic() - start),
                    "peak_MiB",
                    int(torch.cuda.max_memory_allocated() / 2**20) if a.device == "cuda" else 0,
                    flush=True,
                )


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--fitted", type=Path, required=True)
    p.add_argument("--learner", choices=("linear", "attention"), required=True)
    p.add_argument("--device", choices=("cpu", "cuda"), default="cpu")
    p.add_argument("--pci", help="Require a specific visible device on HIP")
    p.add_argument("--seed", type=int, choices=SEEDS)
    run(p.parse_args())
