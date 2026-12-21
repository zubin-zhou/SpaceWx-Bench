"""Optional PyTorch adapter for earlier D1/D2/D3 scalar folds, separate from W."""

import sys
from pathlib import Path
import numpy as np
import torch
from torch.utils.data import TensorDataset, DataLoader


def loaders(train, batch=128, seed=11):
    """Development split. Keep a gap before the validation input window.
    Example weights are carried through, never treated as test frequencies.
    """
    t = train.issue_utc
    first = t[int(0.8 * len(t))]
    dev = t >= first
    fit = t + np.timedelta64(train.lead_hours + 2, "h") < first - np.timedelta64(
        25, "h"
    )
    if not (fit.any() and dev.any() and (t[1:] > t[:-1]).all()):
        raise ValueError("Unusable chronological split")
    raw = train.x[fit]
    mu = np.nanmean(raw, axis=(0, 1))
    sd = np.nanstd(raw, axis=(0, 1))
    if not (np.isfinite(mu).all() and (sd > 0).all()):
        raise ValueError("Empty or constant channel")

    def encode(a):
        z = np.where(np.isfinite(a), (a - mu) / sd, 0.0)
        return torch.tensor(
            np.concatenate([z, np.isfinite(a)], axis=-1), dtype=torch.float32
        )

    def part(mask, shuffle):
        w = train.weight[mask].copy()
        w = w / w.sum()
        data = TensorDataset(
            encode(train.x[mask]),
            torch.tensor(train.y[mask], dtype=torch.float32),
            torch.tensor(w, dtype=torch.float64),
        )
        return DataLoader(
            data,
            batch_size=batch,
            shuffle=shuffle,
            generator=torch.Generator().manual_seed(seed),
        )

    return part(fit, True), part(dev, False), encode


def sessions(directory, task):
    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
    from folds import folds

    for train, issues in folds(directory, task):
        fit, val, encode = loaders(train)
        yield (
            train.fold,
            fit,
            val,
            map(lambda one, f=encode: (one.issue_utc, f(one.x)), issues),
        )
