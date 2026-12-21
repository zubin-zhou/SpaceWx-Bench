"""Independent evaluation by direct squared errors and linear programming.

No imports from score.py or joint_bounds.py. Each solver variable represents a
single missing target. The two policies must use the same value of that variable.
"""
import argparse
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

from data import PANELS, read, require, save, write, hashfile
from check_inputs import rebuild

EPS = 1.e-9
LABELS = ("AA","AB","BA","BB")
FALLBACKS = ("constant","last")
PAIRS = dict(control=("relaxed","strict"), models=("strict","median"), h1=("h1_relaxed","h1_strict"))


def close(a,b,field):
    if b is None:
        require(a is None or a=="", f"{field} should be absent")
    else:
        require(a is not None and a != "" and abs(float(a)-b) < 1e-7,
                f"{field}: {a} vs. {b}")


def as_vector(rows,k):
    return np.array([float(r[k]) if r[k] else np.nan for r in rows])


def row_weights(groups,valid):
    """For PVO, groups is constant within a selected set."""
    w = np.zeros(len(valid))
    for block in set(groups[valid]):
        use = (groups==block) & valid
        w[use] = 1./np.count_nonzero(use)
    if valid.any():
        w /= w.sum()
    return w


def differences(y,a,b,ws,box):
    def loss_diff(endpoint):
        target = np.where(np.isnan(y),endpoint,y)[:,None]
        return ws[:,None]*((a-target)**2-(b-target)**2)
    l,h = map(loss_diff,box)
    bounds = np.array([np.minimum(l,h).sum(axis=0),np.maximum(l,h).sum(axis=0)]).T
    # A variable q_i in [0,1] for each target with a nonzero contribution.
    return bounds, l.sum(axis=0), (h-l)[np.any(h!=l,axis=1)]


def linear_margins(base,effect):
    m = {}
    for key in LABELS:
        direction = np.array([1. if k=="B" else -1. for k in key])
        if len(effect):
            # maximize t with t <= sign*(base + q @ effect) for the two coordinates
            objective = np.r_[np.zeros(len(effect)), -1.]
            mat = np.column_stack([(-effect*direction).T,np.ones(2)])
            result = linprog(objective,A_ub=mat,b_ub=base*direction,
                             bounds=[(0.,1.)]*len(effect)+[(None,None)],method="highs",
                             options=dict(dual_feasibility_tolerance=1.e-9,
                                          primal_feasibility_tolerance=1.e-9))
            require(result.success, result.message)
            margin = (direction*(base+result.x[:-1]@effect)).min()
            close(-result.fun,margin,"primal optimum")
        else:
            margin = min(base*direction)
        m[key] = float(margin)
    return m


def verify_joint(document, bounds, base, effect, stats):
    margins = linear_margins(base,effect)
    require(document["unknowns_with_effect"]==len(effect), "Different unknown count")
    require(document["tie_possible"]==[a<=EPS and b>=-EPS for a,b in bounds], "Tie flags")
    separate = []
    for i,(lo,hi) in enumerate(bounds):
        close(document["bounds"][i][0],lo,"low")
        close(document["bounds"][i][1],hi,"high")
    for pair, value in margins.items():
        q = document["dual_weights"][pair]
        require(0<=q<=1,"Invalid dual multiplier")
        w = np.array([q,1.-q])*[1 if k=="B" else -1 for k in pair]
        # A certificate valid for every completion, independent of the LP solver.
        upper = base@w+np.maximum(0.,effect@w).sum()
        close(upper,value,"dual optimum")
        close(document["margins"][pair],value,"margin")
        stats["max_margin_difference"] = max(stats["max_margin_difference"],
                                              abs(document["margins"][pair]-value))
        stats["solver_checks" if len(effect) else "constant_checks"] += 1
        if all((-lo if k=="A" else hi)>EPS for k,(lo,hi) in zip(pair,bounds)):
            separate.append(pair)
    possible = [k for k,v in margins.items() if v>EPS]
    require(document["separate"]==separate and document["feasible"]==possible and
            document["excluded"]==[k for k in separate if k not in possible],"Joint feasible set")


def resample(panel,blocks,y,a,b):
    """Explicit row indices for PVO, counts of repeated orbits otherwise."""
    good = ~np.isnan(y)
    if len(set(blocks[good])) < 2:
        return [[None,None]]*3
    err = (np.hstack([a,b])-y[:,None])**2
    if panel=="pvo":
        rng = np.random.default_rng(20261213)
        sums = np.zeros((10000,5))
        for yr in sorted(set(blocks)):
            part = blocks==yr
            n = part.sum()
            values = np.column_stack([np.nan_to_num(err[part]),good[part]])
            # Draw the same stream in batches and directly gather the scheduled slots.
            for q in range(0,10000,200):
                starts = rng.choice(n,size=(200,(n+26)//27),replace=True)
                index = (starts[:,:,None]+np.arange(27)).reshape(200,-1)[:,:n]%n
                sums[q:q+200] += values[index].sum(axis=1)
        with np.errstate(divide="ignore",invalid="ignore"):
            ms = sums[:,:4]/sums[:,4:]
    else:
        sets = sorted(set(blocks[good]))
        means = [err[good & (blocks==k)].mean(axis=0) for k in sets]
        index = np.random.default_rng(20261212).choice(len(sets), size=(10000,len(sets)))
        counts = np.column_stack([(index==i).sum(axis=1) for i in range(len(sets))])
        ms = counts@np.array(means)/len(sets)
    gaps = np.sqrt(ms[:,:2])-np.sqrt(ms[:,2:])
    result = []
    for x in (gaps[:,0],gaps[:,1],gaps[:,1]-gaps[:,0]):
        if np.isfinite(x).sum()<9500:
            result.append([None,None])
        else:
            result.append(np.nanpercentile(x,[2.5,97.5]))
    return result


def classify(lo,hi):
    if hi < -EPS:
        return "A"
    if lo > EPS:
        return "B"
    return "tie" if abs(lo)<=EPS and abs(hi)<=EPS else "unresolved"


def pattern(seq):
    return "".join(seq) if set(seq) <= {"A","B"} else "unresolved"


def verify_row(r,groups,y,x,z,fallback,doc,cells,stats):
    n = len(y)
    known = np.isfinite(y)
    ga,gb = np.isfinite(x),np.isfinite(z)
    common = known & ga & gb
    cell = 2*(~ga).astype(int)+(~gb).astype(int)
    for name,count in dict(scheduled=n, measured=known.sum(), groups=len(set(groups)),
                           measured_groups=len(set(groups[known])), issued_a=ga.sum(),
                           issued_b=gb.sum(), common=common.sum(), a_only=(known & (cell==1)).sum(),
                           b_only=(known & (cell==2)).sum(), neither=(known & (cell==3)).sum(),
                           a_only_groups=len(set(groups[known & (cell==1)]))).items():
        require(int(r[name])==count, name)
    g = np.zeros(n) if r["panel"]=="pvo" else groups
    w = row_weights(g,known)
    wc = row_weights(g,common)
    ws = row_weights(g,np.ones(n,bool))
    def rmse(values,mask,weights):
        if mask.any():
            return np.sqrt(np.sum(weights[mask]*(values[mask]-y[mask])**2))
    for name,series in (("common_a",x),("common_b",z)):
        close(r[name],rmse(series,common,wc),name)
    close(r["common_gap"],rmse(x,common,wc)-rmse(z,common,wc) if common.any() else None,"common gap")
    a,b = fallback.copy(),fallback.copy()
    a[ga] = x[ga,None]
    b[gb] = z[gb,None]
    bounds,c,e = differences(y,a,b,ws,(125,1000))
    if doc is not None:
        verify_joint(doc,bounds,c,e,stats)
        if r["phase"]=="00" and r["contrast"]=="control":
            verify_joint(doc["wider_limits"],*differences(y,a,b,ws,(0,1500)),stats)
        for name in ("separate","feasible","excluded"):
            require(r[name]=="|".join(doc[name]),name)
    if cells is not None:
        for i,name in enumerate(("both","a_only","b_only","neither")):
            part = cells[name]
            mask = cell==i
            require(int(part["scheduled"])==mask.sum() and
                    int(part["observed"])==(mask&known).sum(),name)
            close(part["weight"],w[mask].sum(),"cell share")
            for j,key in enumerate(FALLBACKS):
                use = mask & known
                contrib = (w[use]*((a[use,j]-y[use])**2-(b[use,j]-y[use])**2)).sum()
                close(part[key+"_contribution"],contrib if known.any() else None,key)
    intervals = [[None,None]]*3
    if doc is not None and r["phase"]=="00":
        intervals = resample(r["panel"],groups,y,a,b)
        if intervals[0][0] is not None:
            stats["bootstrap_rows"] += 1
    measured = []
    full = []
    gaps = []
    for j,key in enumerate(FALLBACKS):
        av,bv = rmse(a[:,j],known,w),rmse(b[:,j],known,w)
        gap = av-bv if known.any() else None
        gaps.append(gap)
        measured.append(classify(gap,gap) if known.any() else "unavailable")
        full.append(classify(*bounds[j]))
        require(int(r[key+"_unknown_different"])==np.count_nonzero((~known)&(a[:,j]!=b[:,j])),
                "Different model forecasts on unknown outcomes")
        for col,ref in dict(a=av,b=bv,gap=gap,gap_lo=intervals[j][0],gap_hi=intervals[j][1],
                            mse_lo=bounds[j,0],mse_hi=bounds[j,1]).items():
            close(r[key+"_"+col],ref,key+"_"+col)
        require(r[key+"_winner"]==full[-1],"Wrong winner")
    for key,val in zip(("shift","shift_lo","shift_hi"),
                       [gaps[1]-gaps[0] if known.any() else None,*intervals[2]]):
        close(r[key],val,key)
    require(pattern(measured)==r["measured_pattern"] and pattern(full)==r["full_pattern"],
            "Wrong sign pattern")
    if doc is not None:
        require(full==doc["winners"],"Wrong full ranking")
    stats["rows_checked"] += 1


def deletions(panel,rows,clock,g,y,x,z,fallback):
    """Known Solar Orbiter diagnostic. Added 2026 influence checks are post hoc."""
    mask = clock=="00"
    exclusive = mask & np.isfinite(x) & ~np.isfinite(z) & np.isfinite(y)
    variants = [("issue",rows[i]["issue_utc"],np.arange(len(y))!=i) for i in np.flatnonzero(exclusive)]
    if panel=="solo":
        variants += [("orbit",str(k),g!=k) for k in sorted(set(g[mask]))]
    completed = [np.where(np.isfinite(q[:,None]),q[:,None],fallback) for q in (x,z)]
    for unit,key,keep in variants:
        keep = keep & mask
        a,b = [q[keep] for q in completed]
        valid = np.isfinite(y[keep])
        w = row_weights(g[keep],valid)
        ws = row_weights(g[keep],np.ones(keep.sum(),bool))
        gaps = np.diff([np.sqrt(np.nansum(w[:,None]*(pred-y[keep,None])**2,axis=0))
                        for pred in (b,a)],axis=0)[0]
        box = differences(y[keep],a,b,ws,(125.,1000.))[0]
        yield dict(panel=panel,removed=unit,identifier=key,remaining_exclusive=int((keep&exclusive).sum()),
                   constant_gap=gaps[0],last_gap=gaps[1],constant_mse_lo=box[0,0],
                   constant_mse_hi=box[0,1],last_mse_lo=box[1,0],last_mse_hi=box[1,1],
                   measured=pattern([classify(v,v) for v in gaps]),
                   full=pattern([classify(*v) for v in box]))


def verify(cache,out):
    info = json.loads((out/"scoring.json").read_bytes())
    for file,digest in info["outputs"].items():
        require(hashfile(out/file)==digest,file)
    require(hashfile(out/"forecast-seal.json")==info["forecast_seal_sha256"],"Changed issuance receipt")
    forecasts = json.loads((out/"forecast-seal.json").read_bytes())
    for file,digest in forecasts["files"].items():
        require(hashfile(out/file)==digest,file)
    def key(r):
        return r["panel"],r["contrast"],r["phase"]
    def unique(records):
        result = {key(r):r for r in records}
        require(len(records)==len(result)==225,"Score index")
        return result
    scores = unique(read(out/"scores.csv"))
    joint = unique(json.loads((out/"joint.json").read_bytes()))
    groups = read(out/"groups.csv")
    cells = {}
    for r in read(out/"contributions.csv"):
        cells.setdefault(key(r),{})[r["cell"]] = r
    require(set(scores)==set(joint)==set(cells) and sum(map(len,cells.values()))==900,"Cell index")
    stats = dict(rows_checked=0, bootstrap_rows=0, solver_checks=0, constant_checks=0,
                 max_margin_difference=0., panels={})
    influence = []
    for panel in PANELS:
        rows,y,stats["panels"][panel] = rebuild(cache,out,panel)
        g = np.array([r["group"] for r in rows])
        clock = np.array([r["issue_utc"][11:13] for r in rows])
        fallback = np.stack([as_vector(rows,k) for k in FALLBACKS],axis=1)
        for label,(col_a,col_b) in PAIRS.items():
            if panel!="pvo" and label=="h1":
                continue
            x,z = (as_vector(rows,k) for k in (col_a,col_b))
            if label=="control" and panel in ("solo","solo_later"):
                influence.extend(deletions(panel,rows,clock,g,y,x,z,fallback))
            for ph in [f"{h:02}" for h in range(24)]+["pooled"]:
                idx = (panel,label,ph)
                mask = clock==ph if ph!="pooled" else np.ones(len(rows),bool)

                def check(sel,r,doc=None,parts=None):
                    verify_row(r,g[sel],y[sel],x[sel],z[sel],fallback[sel],doc,parts,stats)
                check(mask,scores[idx],joint[idx],cells[idx])
                if ph not in ("00","pooled"):
                    continue
                found = {(r["block"],r["mode"]):r for r in groups if key(r)==idx}
                for k in set(g[mask]):
                    for mode,subset in (("only",g==k),("omit",g!=k)):
                        if (mask&subset).any():
                            check(mask&subset,found.pop((k,mode)))
                require(not found,"Extra block")
    require(stats["rows_checked"]==225+len(groups)==425 and len(influence)==25,"Audit coverage")
    require(stats["solver_checks"]+stats["constant_checks"]==916,"Missing sign tests")
    write(out/"influence.csv",influence)
    save(out/"audit.json",stats)
    print(json.dumps({k:v for k,v in stats.items() if k!="panels"}))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    verify(args.cache,args.out)
