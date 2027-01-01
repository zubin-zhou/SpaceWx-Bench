"""Sharp marginal bounds on a paired MAE gap, including shared missing targets.

Input vectors describe the *completed forecasts* under a single policy.
Use NaN only for a missing verification. Weights are fixed on the schedule.
"""
import math

import numpy as np


TOL = 1.e-9


def _require(test, message):
    if not test:
        raise ValueError(message)


def _difference(a, b, y):
    # The gap is constant outside the segment joining the predictions.
    # This also avoids subtracting two enormous errors in the tails.
    z = np.clip(y, np.minimum(a, b), np.maximum(a, b))
    return np.abs(a - z) - np.abs(b - z)


def _range(limits):
    if limits is None:
        return -np.inf, np.inf
    low, high = limits
    low = -np.inf if low is None else float(low)
    high = np.inf if high is None else float(high)
    _require(low <= high and low < np.inf and high > -np.inf, "Invalid outcome interval")
    return low, high


def order(lower, upper):
    """A strict winner needs a gap beyond the tolerance for all completions."""
    if upper < -TOL:
        return "A"
    if lower > TOL:
        return "B"
    return "?"


def absolute_bounds(a, b, y, weights, target_ids=None, limits=None):
    """Return the attainable min and max of weighted MAE(A) minus MAE(B).

    Unknown real-valued outcomes are unrestricted by default. Use (0, None)
    for a nonnegative variable. Limits apply only to unknowns. If rows share
    an outcome, give the same hashable ID to each such row. A physical target
    must have one observation status and value. Identical timestamps at
    different spacecraft need separate IDs.
    """
    a, b, y, w = (np.asarray(v, dtype=float) for v in (a, b, y, weights))
    _require(a.ndim == 1 and len(a) and a.shape == b.shape == y.shape == w.shape, "Shape mismatch")
    _require(np.isfinite(a).all() and np.isfinite(b).all(), "Require two complete policies")
    _require(not np.isinf(y).any(), "Use NaN for an unknown value")
    _require(np.isfinite(w).all() and (w >= 0).all() and abs(float(w.sum())-1.) < 1.e-10,
             "Use finite nonnegative schedule weights summing to one")
    lo, hi = _range(limits)
    missing = np.isnan(y)
    shared = {}
    if target_ids is not None:
        _require(len(target_ids) == len(y), "Target ID length")
        first = {}
        for i, key in enumerate(target_ids):
            _require(key is not None and key != "" and key == key, "Invalid target ID")
            j = first.setdefault(key, i)
            if i == j:
                continue
            _require(missing[i] == missing[j] and (missing[i] or y[i] == y[j]),
                     "Inconsistent shared verification")
            if missing[i]:
                shared.setdefault(key, [j]).append(i)
    unique = missing.copy()
    for ids in shared.values():
        unique[ids] = False
    observed = ~missing
    base = float(w[observed] @ _difference(a[observed], b[observed], y[observed]))
    # For a single pair, projected forecast endpoints attain both extremes.
    x, z, mass = a[unique], b[unique], w[unique]
    bottom = [base, float(mass @ _difference(x, z, np.clip(x, lo, hi)))]
    top = [base, float(mass @ _difference(x, z, np.clip(z, lo, hi)))]
    for ids in shared.values():
        # A weighted sum of gaps is piecewise linear with constant tails.
        # Evaluate all breakpoints and each finite edge once per target.
        x, z = a[ids], b[ids]
        edges = [v for v in (lo, hi) if math.isfinite(v)]
        points = np.unique(np.clip(np.concatenate([x, z, edges]), lo, hi))
        values = [float(w[ids] @ _difference(x, z, point)) for point in points]
        bottom.append(min(values))
        top.append(max(values))
    lower, upper = math.fsum(bottom), math.fsum(top)
    _require(math.isfinite(lower) and math.isfinite(upper) and lower <= upper, "Invalid MAE range")
    return dict(lower=lower, upper=upper, winner=order(lower, upper),
                missing_targets=int(unique.sum()) + len(shared),
                missing_rows_different=int(np.sum(missing & (a != b))),
                shared_unknowns=len(shared), observed_contribution=base)
