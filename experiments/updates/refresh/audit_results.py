"""Independent accounting from provider records and the frozen forecasts.
No assumptions about the scoring program's internal row order, forecasts or labels.
"""

import csv
import hashlib
from pathlib import Path

import numpy as np

from audit_data import (
    args,
    read_originals,
    lattice,
    put,
    sha,
    load,
    hour,
    outcomes,
    hash_values,
    require,
    views,
    construct,
    REFERENCE,
)

GOALS = ["Dst", "Kp", "entry", "occupancy"]
BASES = ["tree", "linear", "attention", "seed11", "seed37", "seed71"]
FLOWS = [(72, 48), (48, 24), (72, 24)]


def close(x, y, name):
    require(np.shape(x) == np.shape(y) and np.allclose(x, y, atol=1e-10, rtol=1e-11), name)


def column(v, a, b):
    return [list(v).index(k) for k in [f"h{a}", f"h{a}_{b}D", f"h{a}_{b}W", f"h{a}_{b}B"]]


def audit(a):
    summary = load(a.data / "summary.json")
    require(
        sha(a.clocks) == summary["clocks"] == sha(a.data / "clocks.json")
        and summary["protocol"] == REFERENCE,
        "Unexpected schedule",
    )
    clocks = load(a.clocks)
    seen = load(a.data / "seals.json")
    cp = load(a.tabular_checks)
    nn = load(a.network_checks)
    require(
        seen == {**cp["seals"], **nn["seals"]} and len(seen) == 4 * (a.last - 1974),
        "Missing verification",
    )
    vsets = views()
    require(
        summary["models"] == BASES
        and summary["targets"] == GOALS
        and summary["names"] == list(vsets),
        "Layout",
    )
    raw = read_originals(a)
    with np.load(a.data / "losses.npz", allow_pickle=False) as f:
        stats = {k: f[k] for k in f.files}
    require(
        {k: hash_values(v, v.dtype.str) for k, v in stats.items()} == summary["entries"],
        "Changed summary",
    )
    require(sha(a.data / "cells.csv") == summary["cells"], "Cell identity")
    extra = {}
    digest = hashlib.sha256()
    with (a.data / "cells.csv").open(encoding="ascii", newline="") as f:
        rows = csv.DictReader(f, strict=True)
        for r in rows:
            key = tuple(int(r[q]) for q in ("year", "old", "new", "complete", "block", "early")) + (
                r["learner"],
                r["task"],
            )
            require(key not in extra, "Repeated row")
            extra[key] = [int(r["n"]), *[float(r[q]) for q in ("base", "D", "W", "B")]]
    size = len(extra)
    n_verified = 0
    matches = 0
    n_sums = 0
    for i, year in enumerate(range(1975, a.last + 1)):
        groups = []
        fit, v, cut = lattice(year)
        raw_x = construct(raw, v)
        for sub in ("trained11", "trained37", "trained71", "fitted"):
            root = a.tabular if sub == "fitted" else a.network
            folder = root / sub / str(year)
            file = folder / "sealed.json"
            lock = load(file)
            require(
                sha(file) == seen[f"{sub}/{year}"]
                and lock["identity"]["calendar"] == clocks[str(year)]
                and sha(folder / "predictions.npy") == lock["artifacts"]["predictions.npy"],
                "Prediction mismatch",
            )
            groups.append(
                np.load(folder / "predictions.npy", allow_pickle=False).astype(np.float64)
            )
        truth = outcomes(raw, v)
        # Independent evaluation of index-entry labels by *every* 25-hour stencil.
        active = (raw[:, 0] <= -50).astype(int)
        count = np.convolve(active, np.ones(25, dtype=int), mode="valid")
        starts = (active[24:] == 1) & (count == 1)
        unique = starts[v[:, None] + np.arange(-48, -24)].any(axis=1)
        require(np.array_equal(truth[:, 2], unique), "Invalid index entry")
        digest.update(truth.astype("<f8").tobytes())
        tab = groups[-1]
        learners = [tab[..., 1], tab[..., 0], np.mean(groups[:3], axis=0), *groups[:3]]
        loss = (np.stack(learners, axis=1) - truth[:, None, None, :]) ** 2
        n_verified += int(loss.size)
        base = (truth - outcomes(raw[:cut], fit).mean(0)) ** 2
        baseline = np.column_stack(
            (base, *[(truth[:, 0] - raw[v - h - 2, 0]) ** 2 for h in (72, 48, 24)])
        )
        verified = {h: np.isfinite(raw_x[:, vsets[f"h{h}"]]).all(1) for h in (24, 48, 72)}
        # Count the blocked future hours directly from the observed tail.
        excluded = np.zeros(len(v), dtype=int)
        for lag in range(24):
            known = raw[v[:, None] - 24 + np.arange(lag - 24, -1), 0]
            excluded += (known <= -50).any(1)
        require(
            np.array_equal(stats["excluded"][i], np.bincount(excluded, minlength=24)), "Exclusion"
        )
        gates = []
        for flag in range(8):
            valid = np.ones(len(v), dtype=bool)
            for index, h in enumerate((24, 48, 72)):
                valid &= verified[h] == bool(flag & (1 << index))
            gates.append(valid)
        gates.extend((v % 24 == 0, excluded < 1, excluded >= 1))
        blocks = []
        for b in range(14):
            start = hour(year) + b * 28 * 24
            blocks.append((v >= start) & (v < start + 28 * 24))
        for indices, tags in [
            (gates, ("subset_n", "subset_sq", "subset_controls", "subset_events")),
            (blocks, ("n", "squares", "controls", "events")),
        ]:
            for j, filter_by in enumerate(indices):
                nz = filter_by.sum()
                require(int(stats[tags[0]][i, j]) == nz, "Count mismatch")
                values = (
                    loss[filter_by].sum(axis=0),
                    baseline[filter_by].sum(0),
                    truth[filter_by, 2:].sum(0),
                )
                for tag, val in zip(tags[1:], values):
                    close(stats[tag][i, j], val, tag)
                    n_sums += val.size
        early = v + 4 < hour(year, 12, 5)
        for o, h in FLOWS:
            alternatives = column(vsets, o, h)
            for c in (0, 1):
                for j, keep in enumerate(blocks):
                    for e in (0, 1):
                        mask = keep & (verified[o] == bool(c)) & (early == bool(e))
                        n = int(mask.sum())
                        if n == 0:
                            continue
                        matrix = loss[mask, :3].sum(0)
                        for m, name in enumerate(BASES[:3]):
                            for t, target in enumerate(GOALS):
                                vals = extra.pop((year, o, h, c, j, e, name, target))
                                close(vals, [n, *matrix[m, alternatives, t]], "Action cell")
        matches += len(v)
    require(not extra and matches == summary["keys"], "Unused cells")
    result = dict(
        program=sha(Path(__file__)),
        dataset=sha(a.data / "summary.json"),
        clocks=sha(a.clocks),
        rows=matches,
        squared_errors=n_verified,
        cell_rows=size,
        checked_sums=n_sums,
        verification_hash=digest.hexdigest(),
        predictions=cp["predictions"] + nn["predictions"],
        checks=len(seen),
        first=a.first,
        last=a.last,
    )
    put(a.out, result)
    print(result)


if __name__ == "__main__":
    p = args(__doc__)
    for k in ("tabular", "network", "data", "tabular-checks", "network-checks"):
        p.add_argument("--" + k, type=Path, required=True)
    a = p.parse_args()
    require(a.first == 1975 and a.last in (2025, 2026), "Range")
    audit(a)
