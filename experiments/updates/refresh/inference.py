"""Paired within-year blocks, resampled years, and simultaneous sensitivity intervals."""

import csv
from pathlib import Path
import math

import numpy as np

DRAWS = 10000
SEED = 141323


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def periods(start, stop):
    check(start in (1975, 1980) and stop in (2025, 2026), "Calendar")
    out = [
        (f"{a}-{b}", a, b)
        for a, b in [
            (start, 2025),
            (start, 1984),
            (1985, 1996),
            (1997, 2009),
            (2010, 2022),
            (2023, 2025),
        ]
    ]
    return [*out, *[(str(y), y, y) for y in range(start, stop + 1)]]


def cleaned(x):
    if isinstance(x, (np.float64, float, np.float32)):
        check(math.isfinite(x), "Only finite entries or explicit blanks")
        return format(float(x), ".11g") if abs(x) > 1.0e-14 else "0"
    return x


def dump(out, name, rows):
    path = Path(out) / (name + ".csv")
    keys = list(rows[0])
    with path.open("x", encoding="ascii", newline="") as f:
        signed = csv.writer(f, lineterminator="\n")
        signed.writerow(keys)
        for row in rows:
            check(list(row) == keys, "Header for " + name)
            signed.writerow([cleaned(row[k]) for k in keys])


def draw_counts(rng, n):
    sample = rng.integers(n, size=(DRAWS, n))
    return np.bincount(
        (sample + n * np.arange(DRAWS)[:, None]).ravel(), minlength=n * DRAWS
    ).reshape(DRAWS, n)


def group(x, span):
    check(x.shape[1] == 14 and span in (28, 56), "Weeks")
    if span == 28:
        return x
    return x[:, ::2] + x[:, 1::2]


def generate(n, sums, span=28, seed=SEED):
    """Rows are years then blocks. Denominators travel with sums under every draw."""
    check(sums.shape[:2] == n.shape and (n >= 0).all(), "Block shape")
    n = group(n, span)
    s = group(sums, span)
    keep = n > 0
    check(keep.any(1).all() and not np.any(s[~keep]), "Empty block")
    count = n[keep]
    block = s[keep].reshape(len(count), -1)
    yearly = s.sum(1).reshape(len(n), -1)
    totals = n.sum(1)
    rng = np.random.default_rng(seed)
    w = np.hstack([draw_counts(rng, int(b)) for b in keep.sum(1)]).astype(np.float64)
    full = yearly.sum(0)
    denom = totals.sum()

    def means(p, x, size):
        # Evaluate one block order on every host, including systems with different BLAS kernels.
        numer = np.einsum("ib,bc->ic", p, np.ascontiguousarray(x), optimize=False)
        return numer / (p @ size)[:, None]

    samples = [(full / denom)[None, :], means(w, block, count)]
    if len(n) > 1:
        w = draw_counts(np.random.default_rng(seed + 1), len(n)).astype(np.float64)
        samples.extend([means(w, yearly, totals), (full - yearly) / (denom - totals)[:, None]])
    draws = np.vstack(samples).reshape((-1, *s.shape[2:]))
    return draws, s[keep], s.sum(1)


def ranges(values, blocks, years):
    """One column per paired contrast. First row is the observed value."""
    v = values.reshape((len(values), -1))
    active = lambda m: (np.abs(m.reshape(len(m), -1)) > 1e-13).sum(0)
    nb, ny = active(blocks), active(years)
    lo, hi = np.percentile(v[1 : 1 + DRAWS], [2.5, 97.5], axis=0)
    if len(years) > 1:
        yl, yh = np.percentile(v[1 + DRAWS : 1 + 2 * DRAWS], [2.5, 97.5], axis=0)
        dl, dh = v[-len(years) :].min(0), v[-len(years) :].max(0)
    rows = []
    for i in range(v.shape[1]):
        row = dict(
            delta=v[0, i],
            blocks=int(nb[i]),
            low="",
            high="",
            annual=int(ny[i]),
            year_low="",
            year_high="",
            delete_min="",
            delete_max="",
        )
        if nb[i] >= 2:
            row.update(low=lo[i], high=hi[i])
        if ny[i] >= 2:
            row.update(year_low=yl[i], year_high=yh[i])
        if len(years) > 1:
            row.update(delete_min=dl[i], delete_max=dh[i])
        rows.append(row)
    return rows


def family(contrast):
    x = contrast[1 : 1 + DRAWS]
    sd = x.std(0, ddof=1)
    check(np.all(sd > 0), "Missing variability")
    critical = np.percentile((np.abs(x - contrast[0]) / sd).reshape(len(x), -1).max(1), 95)
    return critical, sd, contrast[0] - critical * sd, contrast[0] + critical * sd


def scales(loss):
    # The four tasks are always on the last axis. Only two use RMSE.
    check(
        loss.shape[-1] == 4 and np.isfinite(loss).all() and np.all(loss >= 0),
        "Negative squared loss",
    )
    scores = loss.copy()
    scores[..., :2] = np.sqrt(scores[..., :2])
    return scores
