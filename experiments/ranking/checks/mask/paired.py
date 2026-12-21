"""Paired, within-year calendar blocks. Simultaneous bands conditional on fits."""
import numpy as np

DRAWS = 10000
SPAN = (28, 56)
STORM_SEED = 121693
KP_SEED = 121625


def fmt(x):
    return format(float(x)+0., '.8f')


def draws(year, nb, span, base):
    """All contrasts for a year share the same bootstrap weights, including partial tails."""
    units = span//28
    n = (nb+units-1)//units
    rng = np.random.default_rng(base*10000+year+span*10000)
    x = rng.integers(n, size=(DRAWS, n))
    count = np.stack([(x == j).sum(1) for j in range(n)], 1)
    weights = np.repeat(count, units, 1)[:, :nb]
    return np.r_[np.ones((1, nb), int), weights]


def interval(samples, label, span):
    """Max of absolute centered, bootstrap-SD scaled errors. No zero imputation."""
    matrix = np.column_stack(samples)
    keep = np.isfinite(matrix[1:]).all(1)
    valid = matrix[1:][keep]
    if len(valid) < .99*DRAWS or not np.isfinite(matrix[0]).all():
        raise ValueError('unsupported simultaneous family '+label)
    sd = valid.std(axis=0, ddof=1)
    ok = sd > 1.e-12
    if not ok.all():
        raise ValueError('degenerate contrast in '+label)
    pivots = np.max(np.abs((valid-matrix[0])/sd), axis=1)
    q = np.quantile(pivots, .95)
    return np.column_stack([matrix[0]-q*sd, matrix[0]+q*sd]), dict(
        family=label, span=span, size=len(samples), draws=DRAWS, complete=int(keep.sum()), critical=fmt(q))


def bands(fields, samples, rows, diagnostics):
    for (family, span), series in samples.items():
        ids, values = zip(*series)
        limits, audit = interval(values, family, span)
        diagnostics.append(audit)
        for i, (lo, hi) in zip(ids, limits):
            rows[i]['lo%d' % span] = fmt(lo)
            rows[i]['hi%d' % span] = fmt(hi)
    for row in rows:
        for field in fields:
            row.setdefault(field, '')
