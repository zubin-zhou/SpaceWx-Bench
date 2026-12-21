"""Post hoc lower bounds on the effort to refute a mistaken two-policy ordering.

Only the 30 recorded midnight contrast errors enter. This is not an acquisition
strategy. The minimum exploits all the withheld labels, including those it
does not reveal. See diagnostic.md for the argument and its scope.
"""
from collections import defaultdict
from itertools import combinations
import numpy as np
from scipy.optimize import Bounds, LinearConstraint, linprog, milp

from audit_files import (DESIGN, LIMITS, TOL, check, cli, data, observed, panel_inputs,
                         read, save, sha, stamp, weights, write)
from check_scores import differences, linear_margins
from review_priority import priorities


def support(f, low, high):
    """Mixtures where at least one tilted endpoint support can change slope."""
    span = low-high
    denom = span[:,1]-span[:,0]
    knots = span[denom!=0,1]/denom[denom!=0]
    z = np.r_[0.,1.,knots[(knots>0.) & (knots<1.)]]
    mix = np.column_stack((z,1.-z))
    change = np.maximum(mix@low.T, mix@high.T)
    check(change.min() > -1.e-8, "Actual target outside interval")
    return mix@f, np.maximum(change,0.)


def minimum(offset, gain, order=None):
    """Shortest prefix at any knot. Default permits its own best prefix at each knot."""
    if order is None:
        order = np.argsort(-gain,kind="stable",axis=1)
    else:
        order = np.broadcast_to(order,gain.shape)
    desc = np.take_along_axis(gain,order,axis=1)
    remaining = np.cumsum(desc[:,::-1],axis=1)[:,::-1]
    values = np.column_stack((remaining,np.zeros(len(offset))))+offset[:,None]
    upper = values.min(axis=0)
    needed = np.flatnonzero(upper<=TOL)
    check(len(needed)>0, "Recorded error survived a full reveal")
    k = int(needed[0])
    return order[values[:,k].argmin(),:k]


def integer_check(f, low, high):
    """A different optimizer. One binary decision per target, no knot enumeration."""
    n = len(low)
    # z, x[i] (restored), d[i] (worst remaining change in a tilted gap)
    c = np.r_[0.,np.ones(n),np.zeros(n)]
    cap = np.maximum(0.,np.maximum(low,high).max(axis=1))
    rows = [np.column_stack((a[:,0]-a[:,1], -np.diag(cap), -np.eye(n))) for a in (low,high)]
    top = np.r_[f[0]-f[1],np.zeros(n),np.ones(n)]
    A = np.vstack([*rows,top])
    b = np.r_[-low[:,1],-high[:,1],TOL-f[1]]
    result = milp(c,integrality=c,bounds=Bounds(np.zeros(len(c)),np.r_[np.ones(n+1),cap]),
                  constraints=LinearConstraint(A,-np.inf,b),options=dict(mip_rel_gap=0.))
    check(result.success and abs(result.fun-round(result.fun))<1.e-6, "Binary cross-check")
    return np.flatnonzero(result.x[1:1+n]>.5)


def small_check():
    """Compare with direct enumeration of every subset on small artificial examples."""
    rng = np.random.default_rng(9073)
    strict, trials = 0, 0
    for n in range(1,9):
        for _ in range(10):
            f = np.array([-rng.uniform(.01,.7),rng.uniform(.01,.7)])
            delta = rng.normal(size=(n,2))
            q = rng.uniform(size=(n,1))
            low, high = -q*delta,(1.-q)*delta
            base, change = support(f,low,high)
            best = len(minimum(base,change))
            plain = len(minimum(base[:2],change[:2]))
            strict += best<plain
            check(best<=plain, "Marginal bound")
            literal = n+1
            for k in range(n+1):
                for keep in combinations(range(n),k):
                    margin = linear_margins(f+low[list(keep)].sum(axis=0),delta[list(keep)])["BB"]
                    if margin<=TOL:
                        literal = min(n-k,literal)
                    trials += 1
            check(literal==best, "Subset enumeration disagrees")
    check(strict>0, "No strict synthetic example")
    return trials


def test_pairs(a, b, y, w, hidden, pair, base, gain, t):
    """All two-hour choices. Check each margin with a direct outcome-space LP."""
    sign = np.array([-1. if k=="A" else 1. for k in pair])
    start = base+gain.sum(axis=1)
    excluded = set()
    for i,j in combinations(range(len(hidden)),2):
        masked = y.copy()
        masked[hidden] = np.nan
        masked[hidden[[i,j]]] = y[hidden[[i,j]]]
        _, c, effects = differences(masked,a,b,w,LIMITS)
        # q in [0,1] for each unknown hour, tau <= either directed gap.
        rows = np.column_stack([(-sign*effects).T,np.ones(2)])
        lp = linprog(np.r_[np.zeros(len(effects)),-1.],A_ub=rows,b_ub=sign*c,method="highs",
                     bounds=[(0.,1.)]*len(effects)+[(None,None)],
                     options=dict(primal_feasibility_tolerance=1.e-9, dual_feasibility_tolerance=1.e-9))
        check(lp.success, "Direct pair LP")
        value = (start-gain[:,i]-gain[:,j]).min()
        check(abs(value+lp.fun)<1.e-7 and (value<=TOL)==(-lp.fun<=TOL), "Pair margin")
        if value<=TOL:
            excluded.add(tuple(t[hidden[[i,j]]]))
    return excluded


def problem(a, b, y, w, hidden, pair):
    def oriented(v):
        sign = np.array([-1. if k=="A" else 1. for k in pair])
        return sign*w[:,None]*(a-b)*(a+b-2.*v[:,None])
    true = oriented(y)
    f = true.sum(axis=0)
    low, high = [(oriented(np.full_like(y,x))-true)[hidden] for x in LIMITS]
    def verify(picks):
        yy = y.copy()
        yy[hidden] = np.nan
        yy[hidden[picks]] = y[hidden[picks]]
        _, base, change = differences(yy,a,b,w,LIMITS)
        return linear_margins(base,change)[pair] <= TOL
    return f, low, high, verify


def efforts(row,t,g,p,y):
    w = weights(g)
    first = [stamp(k) for k in t].index(row["first"])
    hidden = np.flatnonzero((t>=t[first]) & (t<t[first]+24*int(row["days"])))
    check(len(hidden) == int(row["candidates"]), "Window membership")
    left, right = {"control":(0,1),"models":(1,2)}[row["contrast"]]
    f, low, high, verify = problem(p[:,:,left],p[:,:,right],y,w,hidden,row["wrong_pair"])
    base, gain = support(f,low,high)
    best = minimum(base,gain)
    separate = minimum(base[:2],gain[:2])
    other = integer_check(f,low,high)
    check(len(best)==len(other) and len(best)<=len(separate), "Minimum size")
    check(verify(best) and verify(separate) and verify(other) and len(best)>1, "Invalid subset")
    out = dict(hindsight=len(best),separate=len(separate))
    ids = [stamp(k) for k in t[hidden]]
    for name,v in (("width",p),("constant",p[:,:1]),("last",p[:,1:])):
        recommendation = priorities(v[hidden],w[hidden]/w[hidden].sum(),np.ones(len(hidden),bool),
                                    ids,limits=LIMITS,budget=len(hidden))
        order = [ids.index(x["target"]) for x in recommendation["order"]]
        chosen = minimum(base,gain,order)
        check(len(chosen)>=len(best) and verify(chosen) and not verify(chosen[:-1]), "Prefix length")
        out[name] = len(chosen)
    pairs = test_pairs(p[:,:,left],p[:,:,right],y,w,hidden,row["wrong_pair"],base,gain,t)
    check(bool(pairs)==(len(best)==2), "All two-hour choices")
    return out,len(hidden),pairs


def main(a):
    receipt = data(a.out/"verification.json")
    errors = a.out/"mistakes-local.csv"
    check(receipt["status"]=="passed" and receipt["plan"]==DESIGN and
          sha(errors)==receipt["outputs"][errors.name], "Check the one-hour results first")
    mistakes = [r for r in read(errors) if r["method"]=="width"]
    check(len(mistakes)==30 and not any(int(r["possible"]) for r in mistakes), "Wrong population")
    by = defaultdict(list)
    for panel in sorted(set(r["panel"] for r in mistakes)):
        times,groups,forecasts = panel_inputs(a,panel)
        obs = observed(a.cache,panel)
        ys = np.array([obs.get(int(time),np.nan) for time in times])
        ok = np.isfinite(ys) & (times%24==0)
        for row in mistakes:
            if row["panel"] != panel:
                continue
            values,n,pairs = efforts(row,times[ok],groups[ok],forecasts[ok],ys[ok])
            for key in ((panel,row["contrast"],row["days"]),("all","all","all")):
                by[key].append((dict(concealed=n,**values),pairs))
    aggregate = []
    for (panel,pair,days), cases in by.items():
        records = [v for v,_ in cases]
        eligible = [q for _,q in cases if q]
        check(len(set(d["panel"] for d in mistakes))==1, "Do not pool times over missions")
        common = len(set.intersection(*eligible)) if eligible else 0
        unique = len(set.union(*eligible)) if eligible else 0
        pair_tests = sum(v["concealed"]*(v["concealed"]-1)//2 for v in records)
        for method in records[0]:
            vals = [d[method] for d in records]
            aggregate.append(dict(panel=panel,contrast=pair,days=days,method=method,wrong=len(vals),
                fewest=min(vals),median=float(np.median(vals)),most=max(vals),total=sum(vals),
                pair_tests=pair_tests, allows_two=len(eligible), distinct_pairs=unique,
                common_to_eligible=common, unique_solution=sum(len(q)==1 for q in eligible),
                equal_hindsight=sum(d[method]==d["hindsight"] for d in records),
                **{f"at_most_{k}":sum(x<=k for x in vals) for k in (1,2,3,5,10,15,20,25,27)}))
    trials = small_check()
    write(a.out/"minimum.csv",aggregate)
    save(a.out/"minimum-check.json",dict(status="passed",post_hoc=True,errors=len(mistakes),
         integer_checks=len(mistakes),synthetic_subsets=trials,
         pair_checks=sum(d["pair_tests"] for d in aggregate if d["panel"]=="all" and d["method"]=="hindsight"),
         source=sha(a.out/"verification.json"),sha256=sha(a.out/"minimum.csv")))
    print("Post hoc only. Cross-checked",len(mistakes),"minima and",trials,"small subsets.")


if __name__ == "__main__":
    main(cli(__doc__))
