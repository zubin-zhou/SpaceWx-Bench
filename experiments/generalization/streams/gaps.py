"""Count the effects of unavailable hours without forecasts or labels."""

from pathlib import Path
import argparse
import csv
import numpy as np
from hours import TEST, FEEDS, N, indices, digest, need, HERE
from kyoto import GUIDE


def issued(a, t):
    need(int(np.min(t)) >= 25 and int(np.max(t)) < len(a), "Input boundary")
    return np.column_stack([a[t - j] for j in range(2, 26)]).all(axis=1)


def outages(ok, ix):
    # Invalid hour u blocks the grid points from u+2 through u+25, inclusive.
    u = np.flatnonzero(~ok)
    lo = np.searchsorted(ix, u + 2, side="left")
    hi = np.searchsorted(ix, u + 25, side="right")
    include = lo < hi
    covered = 0
    end = 0
    for i, j in zip(lo[include], hi[include]):
        covered += max(0, j - max(i, end))
        end = max(j, end)
    need(covered == len(ix) - issued(ok, ix).sum(), "Union of exclusions")
    missed = np.diff(np.r_[0, (~ok[ix[0] - 25 : ix[-1] - 1]).astype(int), 0])
    lengths = np.flatnonzero(missed == -1) - np.flatnonzero(missed == 1)
    need(lengths.sum() == int(include.sum()), "Run sum")
    separate = (hi - lo).sum()
    return dict(
        hours=len(ok),
        missing=len(u),
        affect=int(include.sum()),
        runs=len(lengths),
        singleton=int((lengths == 1).sum()),
        longest=int(max(lengths, default=0)),
        decisions=len(ix),
        lost=covered,
        separate=separate,
        overlap=separate - covered,
        complete=len(ix) - covered,
    )


def flags(a, t):
    now = issued(a, t)
    older = np.logical_or(issued(a, t - 24), issued(a, t - 48))
    return {"missed": ~now, "recoverable": (~now) & older}


def table(file, rows):
    with file.open("x", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(root, out):
    need(digest(HERE / "diagnostics.md") == GUIDE, "Diagnostic protocol")
    series = []
    offsets = []
    for p in TEST:
        with np.load(root / (p + ".npz"), allow_pickle=False) as f:
            masks = {s: np.isfinite(f[s]).all(axis=1) for s in FEEDS}
        for s, a in masks.items():
            for name, idx in [("aligned", indices(p, 72) + 48), ("full", indices(p, 24))]:
                series.append(dict(segment=p, feed=s, grid=name, **outages(a, idx)))
            if s == "O":
                continue
            for phase in range(3):
                # Allow three earlier input hours at all leads. The last target
                # closes 30 seconds after the start of the hour following its key.
                ix = np.arange(25 + 48 + 3, N[p] - 24 - 1, dtype=int)
                ix = ix[ix % 3 == phase]
                other = flags(masks["O"], ix)
                for shift in range(4):
                    for key, left in flags(a, ix - shift).items():
                        right = other[key]
                        n = int((left | right).sum())
                        both = int((left & right).sum())
                        offsets.append(
                            dict(
                                segment=p,
                                feed=s,
                                phase=phase,
                                delay_h=shift,
                                group=key,
                                decisions=len(ix),
                                rtsw=int(left.sum()),
                                omni=int(right.sum()),
                                both=both,
                                either=n,
                                jaccard=format(both / n, ".12g") if n else "",
                            )
                        )
    table(out / "gaps.csv", series)
    table(out / "offsets.csv", offsets)
    return len(series) + len(offsets)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--hours", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(exist_ok=False, parents=True)
    print("Rows", run(args.hours, args.out))
