"""Paired Brier losses for Bulletin and History using the SpaceWx-Warnings ZIP."""

from pathlib import Path

import numpy as np


def score(banks):
    """Pool intact forecasts over both leads and resample target days within years."""
    draws = 3000
    block = 27
    resampled = np.zeros(draws)
    total = np.zeros(2)
    targets = 0
    for year in (2025, 2026):
        with np.load(banks / f"storm{year}.npz", allow_pickle=False) as window:
            dates = window["t"].astype("U10")
            labels = window["label"]
            # File choice 0 is intact. Services 0 and 2 are Bulletin and History.
            prob = window["prob"][:, 0].reshape(2, len(dates), 4)[:, :, [0, 2]]
        loss = ((prob - labels[None, :, None]) ** 2).mean(axis=0)
        total += loss.sum(axis=0)
        targets += len(dates)

        days, index = np.unique(dates, return_inverse=True)
        n = len(days)
        if not np.all(np.bincount(index.ravel()) == 8):
            raise ValueError(f"Expected eight three-hour targets per day in {year}")
        daily = np.bincount(
            index.ravel(), weights=loss[:, 1] - loss[:, 0]
        )
        rng = np.random.default_rng(20261219 + year)
        starts = rng.integers(n, size=(draws, (n + block - 1) // block))
        sample = (starts[:, :, None] + np.arange(block)) % n
        resampled += daily[sample.reshape(draws, -1)[:, :n]].sum(axis=1)

    scale = 1000 / targets
    low, high = np.quantile(resampled * scale, [0.025, 0.975])
    bulletin, history = total * scale
    return targets, bulletin, history, history - bulletin, low, high


if __name__ == "__main__":
    targets, bulletin, history, delta, low, high = score(Path(__file__).parent / "banks")
    print(f"{targets} targets, Brier loss x 1000")
    print(f"Bulletin {bulletin:.3f}, History {history:.3f}")
    print(f"History - Bulletin {delta:+.3f}, 95% interval [{low:.3f}, {high:.3f}]")
