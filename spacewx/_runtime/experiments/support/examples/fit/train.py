"""A fitted submission for every core task. Replace fit() with your model."""
import argparse
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
from folds import TASKS, Train, Issue, predict


def fit(train: Train):
    """Reconstruct three existing linear baselines using only training rows."""
    transfer = train.fold == "transfer"

    def features(history):
        # history has axes [sample, oldest to newest hour, channel].
        if transfer:
            return history[:, -1, :1]             # last local speed
        if train.task == "dst-grid":
            return history[:, :, 0]               # 24 Dst lags
        return history.reshape(len(history), -1)   # all 96 Wind features

    x = features(train.x).astype(float)
    w, y = train.weight, train.y
    center = w @ x
    scale = np.sqrt(w @ ((x-center)**2))
    scale[scale == 0] = 1.
    z = (x-center)/scale
    intercept = w @ y
    # D1 and D2 penalize the sum of losses. D3 penalizes their orbit-weighted mean.
    penalty = .01 if transfer else 1./len(y)
    coef = np.linalg.solve(z.T @ (w[:, None]*z) + penalty*np.eye(z.shape[1]),
                           z.T @ (w*(y-intercept)))

    def forecast(case: Issue):
        row = features(case.x[None, :, :])[0]
        if transfer and np.isnan(row[0]):
            return None                           # abstain, leaving fallback to the scorer
        row = np.where(np.isnan(row), center, row)
        return float(intercept + ((row-center)/scale) @ coef)

    return forecast


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folds", required=True, type=Path)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--task", choices=TASKS, help="Omit to train on each core task")
    args = p.parse_args()
    for name in ([args.task] if args.task else TASKS):
        print(predict(args.folds, name, fit, args.out / (name+".csv")))
