"""Which services can finish first with one outcome per target?

Python 3.11, NumPy and SciPy. Give complete forecasts of shape (n, 2, k)
or use the CSV interface with two named fallback columns and blank forecasts.
The sign here is rival minus proposed winner, so positive favors the winner.
"""
import argparse
import csv
import json
import math
from itertools import combinations, product
from pathlib import Path
import numpy as np
from scipy.optimize import linprog

if __package__:
    from .joint_bounds import TOL, _margin
else:
    from joint_bounds import TOL, _margin


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def certificate(offset, vectors):
    """Bracket max_z min_j (offset + z @ vectors)_j with feasible primal and dual points."""
    active = np.any(vectors!=0,axis=1)
    v = vectors[active]
    z = np.zeros(len(vectors))
    if len(v)==0:
        mixture = np.eye(len(offset))[offset.argmin()]
    else:
        # Maximize t subject to t - z @ v <= offset. Each z is in [-1,1].
        constraints = np.column_stack((-v.T,np.ones(len(offset))))
        result = linprog(np.r_[np.zeros(len(v)),-1.],A_ub=constraints,b_ub=offset,
                         bounds=[(-1.,1.)]*len(v)+[(None,None)],method="highs-ds",
                         options={"primal_feasibility_tolerance":1.e-9,
                                  "dual_feasibility_tolerance":1.e-9})
        require(result.success,"Margin optimization: "+result.message)
        z[active] = np.clip(result.x[:-1],-1,1)
        mixture = np.maximum(0.,-result.ineqlin.marginals)
        require(mixture.sum()>0 and np.isfinite(mixture).all(),"Invalid mixture")
        mixture /= mixture.sum()
    # Both bounds below are recomputed from feasible points, not solver status.
    lower = float(np.min(offset+z @ vectors))
    upper = float(offset @ mixture+np.abs(vectors @ mixture).sum())
    require(abs(upper-lower)<=1.e-6,"Insufficient primal/dual agreement")
    if len(offset)==2:
        exact,_ = _margin(offset,vectors)
        require(abs(exact-upper)<=1.e-6 and abs(exact-lower)<=1.e-6,"Breakpoint check")
    return z, lower, upper, mixture


def classify(lo,hi):
    """A tie is not a strict win. Do not force decisions at a numerical boundary."""
    if min(lo,hi)>TOL:
        return "yes"
    if max(lo,hi)<=TOL:
        return "no"
    return "ambiguous"


def near_first_cost(forecasts, truth, weights, limits, which, vectors, nominees,
                    completion, lo, hi, witness):
    """Least simultaneous tolerance for the two nominees.

    The MSE interval brackets an optimum to solver precision. The RMSE
    interval is an outer bound on the corresponding (different) optimum.
    In either case we minimize the larger regret across policies over
    shared outcomes. A lower bound must hold for every completion.
    """
    low, high = limits
    missing = np.isnan(truth)
    p, w = forecasts, weights[:, None, None]
    maxima = np.maximum((p - low)**2, (p - high)**2)
    known = (p - truth[:, None, None])**2
    upper = np.sqrt(np.sum(w * np.where(missing[:, None, None], maxima, known), axis=0))
    # For either rule the best realized RMSE cannot exceed this constant.
    b = float(upper.min(axis=1).max())
    dlo, dhi = max(0., -max(lo, hi)), max(0., -min(lo, hi))
    lower = dlo / (math.hypot(b, math.sqrt(dlo)) + b) if dlo else 0.

    def deficits(y):
        losses = np.sum(w * (p - y[:, None, None])**2, axis=0)
        selected = losses[[0, 1], list(nominees)]
        best = losses.min(axis=1)
        require(np.all(np.isfinite(losses)), "Non-finite losses")
        return float(max(selected - best)), float(max(np.sqrt(selected) - np.sqrt(best)))

    original, r1 = deficits(completion)
    # If a target's slopes all cancel, move all of its occurrences together.
    # Pick the endpoint with larger total weighted squared loss, across all
    # methods and both policies. This can tighten the feasible RMSE bound.
    neutral = ~np.any(vectors != 0, axis=(1, 2))
    delta = np.sum(w[missing] * ((p[missing]-high)**2 - (p[missing]-low)**2), axis=(1, 2))
    high_better = np.bincount(which, weights=delta, minlength=len(vectors)) > 0
    changed = completion.copy()
    changed[missing] = np.where(neutral[which],
                                np.where(high_better[which], high, low),
                                completion[missing])
    alternative, r2 = deficits(changed)
    if witness is not None:
        witness(nominees, completion[missing], changed[missing])
    require(max(abs(original - dhi), abs(alternative - dhi)) <= 2.e-6,
            "MSE tolerance and direct losses disagree")
    bound = min(r1, r2)
    require(math.isfinite(b) and lower <= bound + 1.e-7, "Inconsistent RMSE bounds")
    return dict(minimum_mse_excess=[dlo, dhi], minimum_rmse_excess_bounds=[min(lower, bound), bound],
                best_rmse_upper=b, witness_rmse_excess=[r1, r2])


def analyze(names, forecasts, truth, weights, limits, target_ids=None, *, near_first=False, witness=None):
    """Two fixed policies, k services, one scalar outcome for each physical key.

    Weights are fixed for this full-schedule objective. Repeated target keys
    contribute a single unknown, even when forecasts and weights differ.
    When near_first=True an optional witness callback receives two entry
    indices and the two synthetic assignments (only missing rows, in row
    order) as three arguments. These assignments are not imputed labels.
    """
    names = list(names)
    require(len(names)>=2 and all(isinstance(k,str) and k.strip()==k and k for k in names)
            and len(set(names))==len(names),"Need distinct, nonempty service names")
    p,y,w = [np.asarray(x,dtype=float) for x in (forecasts,truth,weights)]
    require(y.ndim==1 and w.shape==y.shape and p.shape==(len(y),2,len(names)),
            "Expected n by 2 by k completed forecasts and n weights and outcomes")
    require(np.isfinite(p).all() and not np.isinf(y).any(),"Missing services or invalid outcomes")
    require(np.isfinite(w).all() and np.all(w>=0) and 0<w.sum()<np.inf,"Invalid weights")
    w = w/w.sum()
    low,high = map(float,limits)
    require(math.isfinite(low) and math.isfinite(high) and low<=high,"Invalid limits")
    unknown = np.isnan(y)
    keys = list(range(len(y))) if target_ids is None else list(target_ids)
    require(len(keys)==len(y),"Target key count")
    seen,index,which = {},{},[]
    for i,k in enumerate(keys):
        require((isinstance(k,str) and bool(k.strip())) or isinstance(k,(int,np.integer)),
                "Use nonempty strings or integers as target keys")
        value = None if unknown[i] else y[i]
        require(seen.setdefault(k,value)==value,"Inconsistent outcome for a repeated physical target")
        if unknown[i]:
            which.append(index.setdefault(k,len(index)))
    which = np.asarray(which,dtype=int)
    mid = np.where(unknown,low/2+high/2,y)
    # Center all differences on service 0. The unknown y^2 term cancels.
    base = p[:,:,:1]
    shift = p-base
    c = np.sum((w[:,None,None]*shift)*(p+base-2*mid[:,None,None]),axis=0)
    v = np.zeros((len(index),2,len(names)))
    np.add.at(v,which,(-w[unknown,None,None]*shift[unknown])*(high-low))
    require(np.isfinite(c).all() and np.isfinite(v).all(),"Rescale inputs before scoring")
    candidates = range(len(names))

    def inequalities(policy, entry):
        return [(policy,entry,r) for r in candidates if r!=entry]

    def gaps(checks):
        o = np.array([c[i,r]-c[i,a] for i,a,r in checks])
        m = np.column_stack([v[:,i,r]-v[:,i,a] for i,a,r in checks])
        return o,m

    def solve(checks, nominees=None):
        o,m = gaps(checks)
        z,lo,hi,mix = certificate(o,m)
        completed = mid.copy()
        completed[unknown] += z[which]*((high-low)/2)
        losses = np.sum(w[:,None,None]*(p-completed[:,None,None])**2,axis=0)
        direct = min(losses[i,r]-losses[i,a] for i,a,r in checks)
        err = float(abs(lo-direct))
        require(err<=1.e-6,"Direct loss and affine witness disagree")
        state = classify(lo,hi)
        if len(checks)==2:
            exact,_ = _margin(o,m)
            require(state=="ambiguous" or (state=="yes")==bool(exact>TOL),
                    "Numerical ambiguity in two-gap comparison")
        # The primal and dual evaluations can cross by roundoff. Keep
        # their roles explicit and report ordered numerical endpoints.
        # Classification and direct-loss checks still use both raw values.
        row = dict(feasible=state,lower=min(lo,hi),upper=max(lo,hi),
                   primal=lo,dual=hi,mixture=mix.tolist(),loss_check=err)
        if near_first and nominees is not None:
            row["near_first"] = near_first_cost(p, y, w, (low, high), which, v, nominees,
                                                completed, lo, hi, witness)
        return row

    results = []
    for j in range(2):
        details = {}
        for i,name in enumerate(names):
            constraints = inequalities(j,i)
            o,m = gaps(constraints)
            radius = np.abs(m).sum(axis=0)
            detail = solve(constraints)
            # The image of a box under the minimum of continuous gaps is an
            # interval. A tie for first requires this interval to include zero.
            bottom = float(np.min(o-radius))
            tie = ("no" if bottom>TOL or max(detail["upper"],detail["lower"]) < -TOL
                   else "yes" if min(detail["lower"],detail["upper"])>=-TOL else "ambiguous")
            detail.update(pairwise=bool(np.min(o+radius)>TOL),guaranteed=bool(bottom>TOL),
                          top_tie=tie,worst_regret=float(max(0.,-bottom)))
            require(detail["feasible"]!="yes" or detail["pairwise"],"Sign consistency")
            details[name] = detail
        best = min(r["worst_regret"] for r in details.values())
        results.append(dict(
            contenders=[k for k,r in details.items() if r["pairwise"]],
            possible=[k for k,r in details.items() if r["feasible"]=="yes"],
            guaranteed=[k for k,r in details.items() if r["guaranteed"]],
            top_tie=[k for k,r in details.items() if r["top_tie"]=="yes"],
            min_regret=[k for k,r in details.items() if r["worst_regret"]<=best+TOL],
            entries=details))
    pairs = []
    for a,b in product(candidates,repeat=2):
        if any(results[j]["entries"][names[i]]["feasible"]=="no" for j,i in enumerate((a,b))):
            continue
        constraints = inequalities(0,a)+inequalities(1,b)
        report = solve(constraints, (a,b))
        if report["feasible"]=="no":
            report["all_pairs_pass"] = bool(all(_margin(*gaps(pair))[0]>TOL
                                               for pair in combinations(constraints,2)))
        report["winners"] = [names[a],names[b]]
        pairs.append(report)
    return dict(rows=len(y),targets=len(seen),unknown_targets=len(index),limits=[low,high],
                sign="rival minus candidate MSE",tolerance=TOL,policies=results,joint=pairs)


def from_csv(path, limits, *, near_first=False):
    rows,keys,w,y = [],[],[],[]
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader = csv.reader(f,strict=True)
        header = next(reader,None)
        require(header and header[:5]==["target_id","weight","outcome","fallback_1","fallback_2"]
                and len(header)==len(set(header)) and len(header)>=7,"Invalid leaderboard header")
        for row in reader:
            require(len(row)==len(header),"Incomplete row")
            keys.append(row[0])
            w.append(float(row[1]))
            y.append(float(row[2]) if row[2] else np.nan)
            require(not row[2] or math.isfinite(y[-1]),"Use blanks for missing measurements")
            f1,f2 = float(row[3]),float(row[4])
            require(math.isfinite(f1) and math.isfinite(f2),"Need two finite fallback values")
            rows.append([[float(a) if a else backup for a in row[5:]] for backup in (f1,f2)])
    return analyze(header[5:],rows,y,w,limits,keys,near_first=near_first)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("csv",type=Path)
    p.add_argument("--limits",type=float,nargs=2,required=True,metavar=("LOW","HIGH"))
    p.add_argument("--near-first", action="store_true", help="Also bound the simultaneous tolerance for each winner pair")
    p.add_argument("--out",type=Path)
    args = p.parse_args()
    output = json.dumps(from_csv(args.csv,args.limits,near_first=args.near_first),allow_nan=False,indent=2)
    if args.out:
        args.out.parent.mkdir(parents=True,exist_ok=True)
        with args.out.open("x",encoding="utf8",newline="\n") as f:
            f.write(output+"\n")
    else:
        print(output)
