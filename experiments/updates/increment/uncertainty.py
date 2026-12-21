"""Paired resampling on loss sums and counts. The unit is never a model or a lead."""
import numpy as np

from locked import must

DRAWS = 10000


def weights(blocks_per_year, seed):
    rng = np.random.default_rng(seed)
    draws = []
    for n in blocks_per_year:
        must(n > 1, "Insufficient blocks")
        draws.append(rng.multinomial(n, [1/n]*n, size=DRAWS))
    return np.column_stack(draws).astype("float64")


def bands(family, ids, observed, boot, width, unit="day"):
    obs = np.asarray(observed, dtype=float)
    x = np.asarray(boot, dtype=float)
    must(x.shape == (DRAWS, len(ids)) and np.isfinite(x).all() and np.isfinite(obs).all(),
         "Incomplete draws or empty stratum")
    sd = x.std(0, ddof=1)
    keep = sd > 1e-12
    low, high = np.quantile(x, [0.025, 0.975], axis=0)
    if keep.any():
        z = np.abs(x[:, keep]-obs[keep])/sd[keep]
        crit = float(np.quantile(z.max(1), .95))
    else:
        crit = 0.
    for j, tag in enumerate(ids):
        r = dict(family=family, size=len(ids), included=int(keep.sum()), unit=unit, width=width,
                 contrast=tag, estimate=float(obs[j]), sd=float(sd[j]), critical=crit)
        if keep[j]:
            r.update(point_lo=float(low[j]), point_hi=float(high[j]),
                     joint_lo=float(obs[j]-crit*sd[j]), joint_hi=float(obs[j]+crit*sd[j]))
        else:
            r.update(point_lo="", point_hi="", joint_lo="", joint_hi="")
        yield r
