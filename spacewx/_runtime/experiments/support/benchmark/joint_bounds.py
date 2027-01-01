"""Which two rankings can hold with the same missing observations?

Input: two complete services A and B under two fallback policies (n by 2),
one outcome per row (NaN when missing), and nonnegative calendar weights.
For repeated measurements of a single physical target, pass the same target ID.
No distributional assumptions are made inside the specified closed interval.
"""
from itertools import product
import math
import numpy as np

TOL = 1.e-9


def coefficients(a, b, truth, weights, limits, target_ids=None):
    """Return c, V for the paired MSE gaps c + z @ V, each z in [-1,1]."""
    a, b, y, w = [np.asarray(x, dtype=np.float64) for x in (a, b, truth, weights)]
    if y.ndim != 1 or w.shape != y.shape or a.shape != (len(y), 2) or b.shape != a.shape:
        raise ValueError("Need two n-by-2 forecasts, n outcomes and n weights")
    if not (np.isfinite(a).all() and np.isfinite(b).all() and not np.isinf(y).any()):
        raise ValueError("Require complete finite forecasts and use NaN for unknown outcomes")
    if not (np.isfinite(w).all() and np.all(w >= 0) and 0 < w.sum() < np.inf):
        raise ValueError("Weights must be finite and nonnegative with positive total")
    low, high = (float(x) for x in limits)
    if not math.isfinite(low) or not math.isfinite(high) or low > high:
        raise ValueError("Invalid limits")
    unknown = np.isnan(y)
    wt = (w / w.sum())[:, None]
    mid = np.where(unknown, (low+high)/2, y)
    # (a-y)^2 - (b-y)^2 = (a-b)(a+b-2y)
    c = np.sum((a-b)*(a+b-2*mid[:, None])*wt, axis=0)
    v = ((b-a)*wt)[unknown]*(high-low)
    if target_ids is not None:
        if len(target_ids) != len(y):
            raise ValueError("Expected one physical target key per row")
        ids, seen = {}, {}
        combined = np.zeros_like(v)
        j = 0
        for i, key in enumerate(target_ids):
            if key is None or (isinstance(key, str) and not key.strip()) or (
                    isinstance(key, (float, np.floating)) and not np.isfinite(key)):
                raise ValueError("Missing target ID")
            value = None if unknown[i] else y[i]
            if seen.setdefault(key, value) != value:
                raise ValueError("Inconsistent outcomes for the same physical target")
            if unknown[i]:
                combined[ids.setdefault(key, len(ids))] += v[j]
                j += 1
        v = combined[:len(ids)]
    if not np.isfinite(c).all() or not np.isfinite(v).all():
        raise ValueError("Rescale inputs to avoid overflow")
    return c, v[np.any(v != 0, axis=1)]


def _margin(c, v):
    """Maximize the smaller of two signed gaps over a shared box.

    By linear minimax duality, minimize the support function in direction
    (q,1-q), 0 <= q <= 1. Each row adds an absolute affine term. Sort its
    interior kinks once and find the first nonnegative right derivative.
    """
    x, y = v[:, 0], v[:, 1]
    d = x-y
    slope = c[0]-c[1]+np.where(y == 0, np.abs(d), np.sign(y)*d).sum()
    q = 0.
    if slope < 0.:
        mask = ((x < 0) & (y > 0)) | ((x > 0) & (y < 0))
        breaks = -y[mask]/d[mask]
        order = np.argsort(breaks)
        increments = 2*np.cumsum(np.abs(d[mask][order]))
        j = np.searchsorted(increments, -slope, side="left")
        q = float(breaks[order[j]]) if j < len(order) else 1.
    return float(q*c[0]+(1-q)*c[1]+np.abs(q*x+(1-q)*y).sum()), q


def identify(c, v, tol=TOL):
    """Report exact marginal ranges and the jointly feasible strict winners.

    AA means A wins under both policies. AB means A wins under the first
    and B under the second. Ties are separate and never count as strict.
    """
    c, v = np.asarray(c, dtype=float), np.asarray(v, dtype=float)
    if c.shape != (2,) or v.ndim != 2 or v.shape[1] != 2:
        raise ValueError("Use a 2-vector and a matrix with two columns")
    if not (np.isfinite(c).all() and np.isfinite(v).all() and math.isfinite(tol) and tol >= 0):
        raise ValueError("Invalid coefficient or tolerance")
    widths = np.abs(v).sum(axis=0)
    low, high = c-widths, c+widths
    winners = ["A" if u < -tol else "B" if l > tol else
               "tie" if l >= -tol and u <= tol else "unresolved" for l, u in zip(low, high)]
    separate, feasible, margins, mixing = [], [], {}, {}
    for first, second in product("AB", repeat=2):
        label = first + second
        sign = np.array([-1. if name == "A" else 1. for name in label])
        margin, q = _margin(c*sign, v*sign)
        if np.all(c*sign+widths > tol):
            separate.append(label)
        if margin > tol:
            feasible.append(label)
        margins[label], mixing[label] = margin, q
    if not set(feasible) <= set(separate):
        raise ArithmeticError("Insufficient numerical precision at a sign boundary")
    return dict(bounds=np.stack([low, high], axis=1).tolist(), winners=winners,
                tie_possible=((low <= tol) & (high >= -tol)).tolist(),
                unknowns_with_effect=len(v), separate=separate, feasible=feasible,
                excluded=[k for k in separate if k not in feasible],
                margins=margins, dual_weights=mixing, tolerance=tol)


def joint_mse(a, b, truth, weights, limits, target_ids=None, tol=TOL):
    """Joint ranking sensitivity to missing verification for two fallback rules."""
    return identify(*coefficients(a, b, truth, weights, limits, target_ids), tol=tol)


def nonnegative_outcomes(a, b, truth, weights, cap=None, target_ids=None, tol=TOL):
    """Sharp MSE ranges for unknown nonnegative values in [0,U].

    The lower and upper limits are affine in U >= 0. A finite first_tie_cap
    is the smallest U for which an ordering can tie. A missing threshold
    means no nonnegative completion can tie the two services.
    """
    if cap is not None and not (math.isfinite(cap) and cap>=0):
        raise ValueError("A sensitivity cap must be finite and nonnegative")
    if not (math.isfinite(tol) and tol>=0):
        raise ValueError("Invalid sign tolerance")
    y = np.asarray(truth,dtype=float)
    if np.any(y<0):
        raise ValueError("Observed outcomes must also be nonnegative")
    pa,pb = (np.column_stack([x,x]) for x in (a,b))
    c,v = coefficients(pa,pb,y,weights,(0.,1.),target_ids)
    intercept = float(c[0]-v[:,0].sum())
    slope = 2*v[:,0]
    lower,upper = float(np.minimum(slope,0.).sum()),float(np.maximum(slope,0.).sum())
    if abs(intercept)<=tol:
        first,decision = 0.,("tie" if lower==upper==0. else "unresolved")
    elif intercept<0:
        first = -intercept/upper if upper>0 else None
        decision = "A" if upper==0 else "unresolved"
    else:
        first = -intercept/lower if lower<0 else None
        decision = "B" if lower==0 else "unresolved"
    return dict(intercept=intercept,lower_slope=lower,upper_slope=upper,
                unknowns_with_effect=len(v),uncapped=decision,first_tie_cap=first,
                cap=cap,bounds=[intercept+cap*lower,intercept+cap*upper] if cap is not None else None)


def from_csv(path, limits):
    """Score two pairs of completed services in any domain, with explicit weights."""
    import csv
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f,strict=True)
        header = ["target_id","weight","outcome","a_first","b_first","a_second","b_second"]
        if next(reader,None)!=header:
            raise ValueError("Expected "+",".join(header))
        ids,w,y,a,b = [],[],[],[],[]
        for row in reader:
            if len(row)!=7:
                raise ValueError("Incomplete input row")
            ids.append(row[0])
            w.append(float(row[1]))
            observed = float(row[2]) if row[2] else np.nan
            if row[2] and not math.isfinite(observed):
                raise ValueError("Use an empty outcome field for a missing target")
            y.append(observed)
            a.append([float(row[3]),float(row[5])])
            b.append([float(row[4]),float(row[6])])
    result = joint_mse(a,b,y,w,limits,ids)
    return dict(rows=len(ids),targets=len(set(ids)),observed_rows=int(np.isfinite(y).sum()),
                limits=list(limits),sign="A minus B MSE",**result)


if __name__=="__main__":
    import argparse
    import json
    from pathlib import Path
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv",type=Path)
    parser.add_argument("--limits",type=float,nargs=2,required=True,metavar=("LOW","HIGH"))
    parser.add_argument("--out",type=Path)
    args = parser.parse_args()
    report = json.dumps(from_csv(args.csv,args.limits),indent=2,allow_nan=False)
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf-8",newline="\n") as f:
            f.write(report+"\n")
    else:
        print(report)
