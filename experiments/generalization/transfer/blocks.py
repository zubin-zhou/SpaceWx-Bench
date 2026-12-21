"""Synchronized calendar-block perturbations conditional on fixed forecasts."""

from collections import defaultdict

import numpy as np
from association import complete, gain, grid, rearrange, triple
from forecast import VERSIONS, read_panel
from versions import load_versions
from wxio import PAIRS, PANELS, check, put

REPS = 10000
FIRST = 1995
MONTHS = (2026 - FIRST + 1) * 12


def mid(d):
    return 12 * (int(d[:4]) - FIRST) + int(d[5:7]) - 1


def weights(size):
    gen = np.random.Generator(np.random.PCG64(61600 + size))
    m = 12 // size
    # Each of the 32 years contributes m draws, even across partial years.
    draws = gen.integers(m, size=(REPS, MONTHS // 12, m))
    w = np.zeros((REPS, MONTHS // 12, m), dtype=np.int16)
    np.add.at(w, (np.arange(REPS)[:, None, None], np.arange(MONTHS // 12)[None, :, None], draws), 1)
    check(np.all(w.sum(axis=2) == m), "block count")
    return w.reshape(REPS, -1).repeat(size, axis=1).astype(np.float64)


def gain_stats(rows, control=None):
    terms = np.zeros((MONTHS, 1 + len(PAIRS)))
    for i, r in enumerate(rows):
        if r["y"] is None:
            continue
        v = terms[mid(r["day"])]
        v[0] += 2
        for j, (a, b) in enumerate(PAIRS.values(), start=1):
            v[j] += gain(r, a, b) - (gain(control[i], a, b) if control is not None else 0)
    return terms


def band(cases, w, size):
    labels = []
    points = []
    replicates = []
    for panel, matrix in cases.items():
        mean = matrix.sum(axis=0)
        estimates = w @ matrix
        check(np.min(estimates[:, 0]) > 0, "empty bootstrap")
        points.extend(mean[1:] / mean[0])
        replicates.append(estimates[:, 1:] / estimates[:, :1])
        labels.extend((panel, k) for k in PAIRS)
    point = np.asarray(points)
    estimates = np.concatenate(replicates, axis=1)
    sd = np.std(estimates, axis=0, ddof=1)
    valid = sd > 1e-13
    norm = np.abs((estimates[:, valid] - point[valid]) / sd[valid])
    q = np.quantile(norm.max(axis=1), 0.95, method="higher")
    for j, (panel, key) in enumerate(labels):
        v = point[j]
        lo, hi = v - q * sd[j], v + q * sd[j]
        yield dict(
            panel=panel,
            pair=key,
            months=size,
            reps=len(w),
            family=int(valid.sum()),
            estimate=f"{v:.8f}",
            sd=f"{sd[j]:.8f}",
            q=f"{q:.8f}",
            low=f"{lo:.8f}",
            high=f"{hi:.8f}",
            constant=int(not valid[j]),
        )


def removals(rows, w, totals):
    # Use the exact empirical frequency of each *positive* joint gain in each
    # month. Repeating a month repeats each rank equally often in that month.
    levels = np.array(sorted({v for _, v in rows if v > 0}, reverse=True), dtype=np.int64)
    positions = {a: i for i, a in enumerate(levels)}
    bins = np.zeros((MONTHS, len(levels)))
    for d, g in rows:
        if g > 0:
            bins[mid(d), positions[g]] += 1
    amounts = (w @ bins).astype(np.int64)
    prefix = np.cumsum(amounts * levels, axis=1)
    hits = prefix >= totals[:, None]
    check(hits.any(axis=1).all(), "all crossing counts exist")
    ix = hits.argmax(axis=1)
    line = np.arange(len(w)), ix
    extra = (prefix[line] - totals) // levels[ix]
    return np.where(totals > 0, np.cumsum(amounts, axis=1)[line] - extra, 0)


def stability(docs, w, size):
    groups = defaultdict(dict)
    stats = np.zeros((MONTHS, 2))
    for d, g in docs.items():
        groups[d[:7]][d] = g
        stats[mid(d)] += [1, sum(g)]
    counts, totals = (w @ stats).astype(np.int64).T
    actual = [(d, sum(g)) for d, g in docs.items()]
    shuffled = [(m, sum(v)) for m, block in groups.items() for v in rearrange(block)]
    linked = removals(actual, w, totals)
    anon = removals(shuffled, w, totals)
    check((linked >= anon).all() and counts.min() > 0, "bad bootstrap crossing")
    delta = linked - anon
    positive = int(np.sum(totals > 0))
    earlier = int(np.sum(delta > 0))
    width = delta / counts
    return dict(
        months=size,
        reps=len(w),
        positive=positive,
        separated=earlier,
        tied=positive - earlier,
        nonpositive=len(w) - positive,
        **{
            label: f"{np.quantile(width, p, method='higher'):.8f}"
            for label, p in [("q025", 0.025), ("median", 0.5), ("q975", 0.975)]
        },
    )


def run_bands(z, y, root):
    sets = {}
    docs = {}
    for p in PANELS:
        rows = grid(list(read_panel(z[p + "-base.csv"])), p, y)
        sets[p] = gain_stats(rows)
        docs[p] = triple(complete(rows), "direction")
    versions = load_versions(z, y, "last")
    channels = {k: gain_stats(versions[k], versions["original"]) for k in VERSIONS[1:]}
    primary = []
    product = []
    records = []
    for size in [1, 3]:
        w = weights(size)
        primary.extend(band(sets, w, size))
        product.extend(band(channels, w, size))
        for panel, roster in docs.items():
            records.append(dict(panel=panel, **stability(roster, w, size)))
    put(root / "means.csv", primary)
    put(root / "bias.csv", product)
    put(root / "stability.csv", records)
    return records
