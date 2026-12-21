"""Check M on CPU from published weights and pinned local observations."""

import csv
import json
import sys
from pathlib import Path

import numpy as np

from lock import EVENTS, targets
from storm import SEEDS, YEARS, sha, require
from verify_heads import history, features, conv


def run(cache):
    data = Path(__file__).resolve().parent / "data"
    records = json.loads((data / "receipts.json").read_bytes())
    with (data / "blocks.csv").open() as file:
        blocks = list(csv.DictReader(file))
    largest = 0.0
    for year in YEARS:
        raw, _, test = history(cache, year)
        z, state = features(test, "S", np.nanmean(raw, (0, 1)), np.nanstd(raw, (0, 1)))
        z[:, -1, [5, 10]] = 1
        predictions = []
        for seed in SEEDS:
            key = f"{year}_tcn_M_{seed}"
            path = data / "weights" / (key + ".npz")
            require(sha(path) == records[key]["weights"], "checkpoint")
            with np.load(path, allow_pickle=False) as weights:
                require("p" not in weights, "unexpected predictions")
                predictions.append(conv(weights, (z, state), "O"))
        mean = np.mean(predictions, axis=0)
        _, _, truth, valid, _ = targets(cache, year)
        for i, event in enumerate(EVENTS):
            rows = [r for r in blocks if r["year"] == str(year) and r["event"] == event]
            mask = valid[:, i]
            require(mask.sum() == sum(int(r["n"]) for r in rows), "coverage")
            estimate = np.mean((mean[mask, i] - truth[mask, i]) ** 2)
            archived = sum(float(r["M"]) for r in rows) / mask.sum()
            largest = max(largest, abs(estimate - archived))
            require(abs(estimate - archived) < 3e-6, "annual Brier")
        print(year, "verified", flush=True)
    print("Largest absolute annual Brier difference", largest)


if __name__ == "__main__":
    run(Path(sys.argv[1]))
