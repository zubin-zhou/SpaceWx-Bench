"""Prioritize missing verifications without seeing their values.

The objective is the sum of marginal widths of every paired loss gap
within each fallback policy. One lookup reveals one exact physical target
for all its occurrences. It need not identify the best service.
"""
from itertools import combinations
import math

import numpy as np

try:
    from .absolute_bounds import absolute_bounds
except ImportError:
    from absolute_bounds import absolute_bounds


def _require(test, msg):
    if not test:
        raise ValueError(msg)


def pair_spread(completed, weight):
    """Return weight times sum of pairwise absolute differences per row.

    Axes are issue, policy, model. Sort across entries so the cost is
    O(p k log k) per issue for p policies and k models.
    """
    x = np.asarray(completed, float)
    w = np.asarray(weight, float)
    _require(x.ndim == 3 and x.shape[1] and x.shape[2] >= 2, "Expected [issue, policy, model]")
    _require(np.isfinite(x).all(), "Complete both forecasts and fallbacks")
    _require(w.shape == (len(x),) and np.isfinite(w).all() and (w >= 0).all(), "Invalid weights")
    k = x.shape[2]
    j = np.arange(1,k)
    adjacent = np.diff(np.sort(x, axis=2), axis=2)
    value = w * (adjacent*(j*(k-j))).sum(axis=(1,2))
    _require(np.isfinite(value).all(), "Nonfinite width")
    return value


def priorities(completed, weights, missing, target_ids, loss="mse", limits=None, budget=1):
    """List up to budget missing targets in decreasing marginal value.

    Use the same nonempty string for each occurrence of one physical outcome.
    Ties use lexical order. Canonical UTC times work for a single instrument.
    MSE requires a common finite interval for unobserved outcomes.
    MAE allows arbitrary missing values. All losses use fixed schedule weights.
    Returns no information about outcomes beyond the supplied missingness mask.
    """
    x = np.asarray(completed, float)
    w = np.asarray(weights, float)
    unknown = np.asarray(missing)
    spreads = pair_spread(x,w)
    _require(len(x) and abs(w.sum()-1.) < 1.e-10, "Schedule weights must sum to one")
    _require(unknown.dtype == np.bool_ and unknown.shape == w.shape, "Use a Boolean missingness mask")
    _require(not isinstance(target_ids,(str,bytes)) and len(target_ids) == len(x)
             and all(isinstance(t,str) and t.strip() for t in target_ids), "Invalid IDs")
    _require(isinstance(budget,int) and not isinstance(budget,bool) and budget >= 0, "Invalid budget")
    _require(loss in ("mse", "mae"), "Choose mse or mae")
    scale = 2.
    if loss == "mse":
        _require(limits is not None and len(limits) == 2 and np.isfinite(limits).all()
                 and limits[1] >= limits[0], "Supply a finite MSE outcome interval")
        scale *= float(limits[1]-limits[0])
    else:
        _require(limits is None, "The MAE criterion is unrestricted")
    by_key = {}
    known = set()
    for i,key in enumerate(target_ids):
        if unknown[i]:
            by_key.setdefault(key,[]).append(i)
        else:
            known.add(key)
    _require(not known.intersection(by_key), "Inconsistent status of a shared target")
    values = {}
    for key, ids in by_key.items():
        mass = float(w[ids].sum())
        if len(ids) == 1 or mass == 0:
            value = scale * float(spreads[ids[0]])
        elif loss == "mse":
            # Sum the signed coefficients for a repeated target first.
            average = (x[ids]*w[ids,None,None]).sum(axis=0,keepdims=True)
            value = scale * float(pair_spread(average,[1.])[0])
        else:
            value = 0.
            for policy in range(x.shape[1]):
                for left, right in combinations(range(x.shape[2]), 2):
                    bounds = absolute_bounds(x[ids,policy,left], x[ids,policy,right],
                                             np.full(len(ids), np.nan), w[ids]/mass,
                                             [key]*len(ids))
                    value += mass*(bounds["upper"]-bounds["lower"])
        _require(math.isfinite(value) and value >= 0., "Invalid target value")
        values[key] = value
    ordered = sorted(values, key=values.get, reverse=True)
    start = 0
    selected = []
    while start < len(ordered) and len(selected) < budget:
        end = start+1
        peak = values[ordered[start]]
        while end < len(ordered) and peak-values[ordered[end]] <= 1.e-12*peak:
            end += 1
        selected.extend(sorted(ordered[start:end])[:budget-len(selected)])
        start = end
    total = math.fsum(values.values())
    removed = math.fsum(values[k] for k in selected)
    return dict(loss=loss, objective="sum of marginal gap widths", targets=len(values),
                informative=sum(v>0. for v in values.values()), budget=budget,
                initial_width=total, removed_width=removed,
                removed_fraction=removed/total if total else None,
                order=[dict(target=k, width_removed=values[k]) for k in selected])
