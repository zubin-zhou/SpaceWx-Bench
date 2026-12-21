"""Load numerical predictions, check gates and seal routes before scoring."""

from gzip import GzipFile
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import argparse
import numpy as np
import pandas as pd

from hours import TEST, LAGS, stamp, indices, need, digest, identity, write
from forecast import COLUMNS, SETS, SOURCE, SUPPORT, MIX, PAIR, inputs

BACKUPS = ("native", "inclusive", "mean")


def uncompressed(path, record):
    n = record["uncompressed"]
    need(0 < n < 64 * 1024**2, "Unexpected file size")
    with GzipFile(str(path), "rb") as f:
        b = f.read(n + 1)
    need(len(b) == n and sha256(b).hexdigest() == record["sha256"], "Numerical artifact changed")
    return b


def read(base):
    m = json.loads((base / "seal.json").read_bytes())
    need(
        m["inputs"] == SOURCE and m["support"] == SUPPORT and not m["test_labels_opened"],
        "Forecast seal",
    )
    b = uncompressed(base / "forecast.csv.gz", m["forecasts"])
    data = pd.read_csv(BytesIO(b), float_precision="round_trip")
    need(list(data) == COLUMNS and len(data) == m["rows"] == 58959, "Schedule")
    params = json.loads(uncompressed(base / "models.json.gz", m["models"]))
    need([x["lead"] for x in params] == list(LAGS), "Model order")
    return data, params


def strict(a, ix):
    ok = np.isfinite(a).all(axis=1)
    past = np.r_[0, np.cumsum(ok)]
    return past[ix - 1] - past[ix - 25] == 24


def panels(folder, models):
    raw, labels = inputs(folder)
    forecasts, params = read(models)
    frames = {}
    off = 0
    for entry in params:
        h = entry["lead"]
        training = indices("train_a", h)
        need(entry["mean"] == float(labels[training + h].mean()), "Mean baseline")
        for p in TEST:
            ix = indices(p, h)
            f = forecasts.iloc[off : off + len(ix)].reset_index(drop=True)
            off += len(ix)
            need(
                (f.segment == p).all()
                and (f.lead == h).all()
                and (f["mean"] == entry["mean"]).all(),
                "Calendar columns",
            )
            need(
                f.issue_utc.tolist() == [stamp(p, k) for k in ix]
                and f.target_utc.tolist() == [stamp(p, k + h) for k in ix],
                "Time keys",
            )
            need(np.isfinite(f.iloc[:, 4:].values).all(), "Invalid forecast")
            for s in SETS:
                if s in MIX:
                    gate = strict(raw[p]["M45"], ix) & strict(raw[p]["O"], ix)
                else:
                    gate = strict(raw[p][PAIR.get(s, s)], ix)
                need(np.array_equal(f[s + "_emit"].values, gate), "Forecast gate mismatch")
            frames[p, h] = f
    need(off == len(forecasts), "Extra forecast rows")
    return frames, raw


def align(p, h, frames):
    n = len(indices(p, 72))
    grid = {}
    for k in LAGS:
        if k < h:
            continue
        f = frames[p, k]
        grid[k] = f.tail(n).reset_index(drop=True)
        need(grid[k].target_utc.equals(grid[h].target_utc), "A missing scheduled issue")
    return grid


def choose(grid, h, s):
    lead = np.zeros(len(grid[h]), dtype=np.int8)
    latest = np.empty(len(lead))
    for k in grid:
        keep = (lead == 0) & (grid[k][s + "_emit"].to_numpy() == 1)
        latest[keep] = grid[k][s + "_native"].to_numpy()[keep]
        lead[keep] = k
    latest[lead == 0] = np.nan
    return lead, latest


def policies(grid, h, s):
    lead, earlier = choose(grid, h, s)
    for b in BACKUPS:
        x = grid[h]["mean" if b == "mean" else s + "_" + b].to_numpy()
        new = np.where(lead == h, earlier, x)
        keep = np.where(lead == 0, x, earlier)
        need(np.isfinite(new + keep).all(), "Invalid policy output")
        yield b, lead, new, keep


def freeze(frames, models):
    seals = []
    n = 0
    for p in TEST:
        for h in LAGS:
            grid = align(p, h, frames)
            for s in SETS:
                for b, k, a, c in policies(grid, h, s):
                    n += len(k)
                    seals.append(
                        [
                            p,
                            h,
                            s,
                            b,
                            int((k == 0).sum()),
                            int((k == h).sum()),
                            int((k > h).sum()),
                            identity(k),
                            identity(a),
                            identity(c),
                        ]
                    )
    return dict(forecast=digest(models / "seal.json"), rows=n, policies=seals)


def check(folder, models, record):
    frames, raw = panels(folder, models)
    need(freeze(frames, models) == json.loads(record.read_bytes()), "Changed source choices")
    return frames, raw


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("hours", "models", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    a = p.parse_args()
    f, _ = panels(a.hours, a.models)
    seal = freeze(f, a.models)
    write(a.out, seal)
    print(seal["rows"], "paired decisions", digest(a.out))
