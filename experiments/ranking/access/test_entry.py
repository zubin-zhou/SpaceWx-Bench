"""Negative tests and a second model factory. No archive access unless --cache is supplied."""

import sys, argparse
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
import torch
import patch as p
import scalar
from types import SimpleNamespace
from windows import grid, hour, check


def invalid(fn):
    try:
        fn()
    except ValueError:
        return
    raise RuntimeError("invalid submission accepted")


def main():
    q = argparse.ArgumentParser(description=__doc__)
    q.add_argument("--cache", type=Path)
    args = q.parse_args()
    p.configure()
    p.smoke()
    for y in range(1975, 2026):
        keys, test, cut = grid(y)
        tr, dev = p.split(y)
        check(
            keys[tr][-1] + 4 < keys[dev][0] - 97
            and keys[dev][-1] + 4 < cut < test[0] - 97,
            "time",
        )
    rng = np.random.default_rng(44)
    for channels in [4, 5, 1]:
        a = SimpleNamespace(
            x=rng.normal(size=(600, 24, channels)),
            weight=np.ones(600),
            y=rng.normal(size=600),
            lead_hours=72,
            issue_utc=np.arange(600).astype("datetime64[h]"),
        )
        a.x[1, 2] = np.nan
        fit, dev, encode = scalar.loaders(a)
        snap = encode(a.x[9])
        a.x[-1] = 1000
        check(
            torch.equal(snap, scalar.loaders(a)[2](a.x[9]))
            and len(dev.dataset) == 120
            and len(fit.dataset) == 381,
            "scalar embargo",
        )
        check(next(iter(fit))[0].shape == (128, 24, 2 * channels), "scalar batch")
    x = rng.normal(size=(104, 5, 72))
    x[:, ~p.VIEWS[p.VIEW]] = np.nan
    y = rng.normal(size=(104, 4))
    y[:, 2:] = y[:, 2:] > 0
    alt = lambda: torch.nn.Sequential(torch.nn.Flatten(), torch.nn.Linear(480, 4))
    one, _ = p.fit(x[:96], y[:96], 37, 1, model=alt)
    p.e.valid(one(x[96]))
    for i, j in [(0, 48), (0, 71), (2, 23)]:
        bad = x[96].copy()
        bad[i, j] = 1
        invalid(lambda: one(bad))
    invalid(lambda: p.e.valid([0, 1, 1.1, 0.2]))
    invalid(lambda: p.e.valid([0, np.nan, 0.1, 0.2]))
    if args.cache:
        fit, dev, _ = p.development(args.cache, 2024)
        check(
            (len(fit), len(dev)) == tuple(int(q.sum()) for q in p.split(2024)),
            "provider split",
        )
        print("train validation", len(fit), len(dev))
    print(
        "PASS | 51 annual embargoes | 3 scalar shapes | alternate network | 5 invalid inputs"
    )


if __name__ == "__main__":
    main()
