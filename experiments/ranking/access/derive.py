"""Optional rebuild from pinned OMNI2, submitted forecasts and frozen tree packs."""

import csv, sys, argparse
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "refresh"))
import entrant as e
from windows import (
    grid,
    hour,
    stamp,
    labels,
    history,
    VIEWS,
    check,
    read,
    sha,
    NAMES,
    array_id,
)

W, D, O = "h48_24W", "h48_24D", "h48"


def raw(cache, year):
    return e.unpack(e.yearly(cache, year), year, True)


def flags(old):
    return (
        (old[:, 0] <= -50).any(1),
        (old[:, 3] <= -10).any(1),
        np.isnan(old[:, 1:]).any((1, 2)),
    )


def inputs(cache, year):
    a = np.vstack([raw(cache, year - 1), raw(cache, year)])
    v = grid(year)[1] - hour(year - 1)
    t = history(a[:, :5], v)
    check(array_id(t) == e.clock(year)["test_inputs"], "Panel inputs")
    return t, labels(a[:, :5], a[:, 5], v)


def reference(models, year, x):
    from forecast import Trained

    model = Trained(models, year)
    return np.array(
        [model.predict(np.where(VIEWS[k], x, np.nan), k, "tree") for k in (O, W, D)]
    )


def daily(cache, models, out, predict=reference):
    with out.open("x", newline="") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(
            [
                "date",
                "dst",
                "bz",
                "old_gap",
                "fresh_gap",
                "W_D_entry",
                "W_D_occupancy",
                "O_W_entry",
                "O_W_occupancy",
            ]
        )
        for year in range(1975, 2026):
            x, y = inputs(cache, year)
            v = grid(year)[1][::8]
            x = x[::8]
            check((v % 24 == 0).all() and (np.diff(v) == 24).all(), "Midnight")
            # No part of the new window participates in assignment.
            signals = np.column_stack(
                [*flags(x[:, :, 24:48]), np.isnan(x[:, 1:, 48:]).any((1, 2))]
            ).astype(int)
            pred = predict(models, year, x)
            o, w, d = (pred[:, :, 2:] - y[None, ::8, 2:]) ** 2
            for t, s, c, b in zip(v, signals, w - d, o - w):
                wr.writerow([stamp(t)[:10], *s, *c, *b])


def blocks(cache, trained, out):
    with out.open("x", newline="") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(["year", "block", "model", "n", "Dst", "Kp", "entry", "occupancy"])
        for year in range(2022, 2026):
            folder = trained / f"fit{year}"
            seal = read(folder / "sealed.json")
            files = [folder / (str(k) + ".csv") for k in (11, 37, 71, "mean")]
            check(
                [sha(f) for f in files]
                == [s["digest"] for s in seal["members"]] + [seal["mean"]],
                "Predictions",
            )
            preds = []
            for file in files:
                with file.open() as inp:
                    preds.append(e.read_submission(inp, year, W))
            check(np.array_equal(np.mean(preds[:3], axis=0), preds[3]), "Ensemble")
            _, y = inputs(cache, year)
            block = (grid(year)[1] - hour(year)) // 672
            for b in np.unique(block):
                take = block == b
                for file, p in zip(files, preds):
                    wr.writerow(
                        [
                            year,
                            b,
                            file.stem,
                            int(take.sum()),
                            *((p[take] - y[take]) ** 2).sum(0),
                        ]
                    )


if __name__ == "__main__":
    q = argparse.ArgumentParser(description=__doc__)
    for k in ("cache", "models", "trained", "out"):
        q.add_argument("--" + k, type=Path, required=True)
    a = q.parse_args()
    a.out.mkdir(parents=True, exist_ok=False)
    daily(a.cache, a.models, a.out / "days.csv")
    blocks(a.cache, a.trained, a.out / "patch.csv")
