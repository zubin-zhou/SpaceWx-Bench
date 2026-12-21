"""Verify all Dst metrics using direct block gathers and a second episode parser."""
import argparse
from pathlib import Path
import json
import numpy as np

from archives import digest,records,save,require,ERAS
from check_fits import independently_read,hours,utc

PAIRS = {"native_strict_persistence":(0,1),"native_strict_ridge":(0,2),
         "inclusive_native":(3,0),"strict_ridge":(1,4),"native_ridge":(0,4),
         "inclusive_ridge":(3,4)}
SHIFT = "ridge_minus_persistence_gap"


def close(value,expected,stats):
    if expected is None:
        require(value=="","Unexpected estimate")
    else:
        d = abs(float(value)-expected)
        require(d<1.e-7,f"Incorrect score {value} vs {expected}")
        stats["max_abs_error"] = max(stats["max_abs_error"],float(d))
        stats["numbers"] += 1


def local_events(v):
    label = np.full(len(v),-1)
    troughs = {}
    previous = -999
    for i,value in enumerate(v):
        if value<=-50:
            if i-previous>24:
                origin = i
            label[i] = origin
            troughs[origin] = min(troughs.get(origin,0.),value)
            previous = i
    return label,troughs


def inspect_severity(era,years,y,ids,missing,rows):
    checks = 0
    for period in ["all"]+list(map(str,sorted(set(years)))):
        whole = years==int(period) if period!="all" else np.ones(len(y),bool)
        for cutoff in (-100,-200):
            for name,sel in [("le",y<=cutoff),("above",y>cutoff)]:
                r = rows.pop((era,period,str(cutoff),name))
                idx = whole&sel
                expected = (idx.sum(),(idx&missing).sum(),len(set(ids[idx])-{-1}),
                            len(set(ids[idx&missing])-{-1}))
                require(tuple(int(r[k]) for k in ("n","partial","episodes","partial_episodes"))==expected,
                        "Incorrect storm count")
                require(abs(float(r["partial_share"])-np.mean(missing[idx]))<1e-12 if idx.any()
                        else not r["partial_share"],"Partial fraction")
                checks += 1
    return checks


def draws_by_year(values,years):
    rng = np.random.default_rng(314159)
    res = np.zeros((4000,values.shape[1]))
    annual = []
    for yr in sorted(set(years)):
        x = values[years==yr]
        n = len(x)
        m = (n+223)//224
        index = rng.choice(np.arange(n),size=(4000,m))
        extended = np.concatenate([x,x[:223]])
        # Direct window sums without subtraction, independent of the original prefix sums.
        windows = np.lib.stride_tricks.sliding_window_view(extended,224,axis=0)
        sums = windows.sum(axis=2)
        tail = windows[:,:,:n-224*(m-1)].sum(axis=2)
        res += sums[index[:,:-1]].sum(axis=1)+tail[index[:,-1]]
        if x[:,-1].sum()>0:
            annual.append(x.sum(axis=0))
    omit = [np.sum([x for j,x in enumerate(annual) if i!=j],axis=0)
            for i in range(len(annual))] if len(annual)>1 else None
    return res,omit


def draws_by_storm(values,ids,sel):
    groups = sorted(set(ids[sel]))
    mass = np.array([values[sel & (ids==k)].sum(axis=0) for k in groups])
    rng = np.random.default_rng(314159)
    if len(mass)<2:
        return None,None
    index = rng.choice(len(mass),size=(10000,len(mass)))
    frequency = np.column_stack([(index==i).sum(axis=1) for i in range(len(mass))])
    return frequency@mass,(np.ones((len(mass),len(mass)))-np.eye(len(mass)))@mass


def metrics(x):
    if x is None:
        return None
    a = np.atleast_2d(x)
    with np.errstate(invalid="ignore",divide="ignore"):
        roots = np.sqrt(a[:,:-1]/a[:,[-1]])
    r = {k:roots[:,i]-roots[:,j] for k,(i,j) in PAIRS.items()}
    r[SHIFT] = roots[:,1]-roots[:,2]
    return r


def weights(sel,ids,equal):
    w = sel.astype(float)
    if equal:
        for k in set(ids[sel]):
            idx = sel & (ids==k)
            w[idx] = 1./idx.sum()
    return w


def inspect_subset(key,sel,years,ids,missing,loss,summary,parts,stats):
    _,name,aggregation = key
    equal = aggregation=="event"
    w = weights(sel,ids,equal)
    mass = np.hstack([loss,np.ones((len(w),1))])*w[:,None]
    if name.startswith("year_") or not sel.any():
        res,omit = None,None
        unit,groups = "none",0
    elif name.startswith("dst_le_"):
        res,omit = draws_by_storm(mass,ids,sel)
        unit,groups = "episode",len(set(ids[sel]))
    else:
        res,omit = draws_by_year(mass,years)
        unit = "28d"
        groups = sum(len(set(np.where(sel[years==y])[0]//224)) for y in set(years))
        if groups<2:
            res = None
    draws,deleted = metrics(res),metrics(omit)
    all_rms = np.sqrt(np.average(loss,axis=0,weights=w)) if sel.any() else None
    gaps = metrics(mass.sum(axis=0)) if sel.any() else None
    for name in [*PAIRS,SHIFT]:
        row = summary.pop((*key,name))
        require((int(row["n"]),int(row["partial"]),row["resample"],int(row["groups"]))==
                (int(sel.sum()),int((sel&missing).sum()),unit,groups), "Subset support")
        close(row["gap"],gaps[name][0] if gaps else None,stats)
        d = draws[name] if draws is not None else None
        band = np.nanpercentile(d,[2.5,97.5]) if d is not None and np.isfinite(d).mean()>=.95 else [None,None]
        extrema = [np.nanmin(deleted[name]),np.nanmax(deleted[name])] if deleted is not None else [None,None]
        for k,v in zip(["lo","hi","omit_low","omit_high"],[*band,*extrema]):
            close(row[k],v,stats)
        if name==SHIFT:
            continue
        a,b = PAIRS[name]
        x = ~missing if a==1 else np.ones_like(sel)
        z = ~missing if b in (1,2) else np.ones_like(sel)
        mask = x&z&sel
        shared = weights(mask,ids,equal)
        require(mask.sum()==int(row["common"]),"Direct count")
        common = np.sqrt(np.average(loss,axis=0,weights=shared)) if mask.any() else None
        for label,i in [("a",a),("b",b)]:
            close(row["service_"+label],all_rms[i] if sel.any() else None,stats)
            close(row["direct_"+label],common[i] if mask.any() else None,stats)
        close(row["direct_gap"],common[a]-common[b] if mask.any() else None,stats)
        for k,m in (("both",x&z),("a_only",x&~z),("b_only",~x&z),("neither",~x&~z)):
            cell = parts.pop((*key,name,k))
            require(int(cell["count"])==(m&sel).sum(),"Contribution support")
            close(cell["weight"],w[m].sum()/w.sum() if sel.any() else 0.,stats)
            contribution = ((w[m]*loss[m,a]).sum()-(w[m]*loss[m,b]).sum())/w.sum() if sel.any() else None
            close(cell["mse_contribution"],contribution,stats)
            stats["cells"] += 1
    stats["summary_rows"] += 7


def check(early,recent,out):
    info = json.loads((out/"scoring.json").read_bytes())
    require(digest(out/"forecast-seal.json")==info["forecasts_sha256"],"Forecast receipt")
    for k,h in info["outputs"].items():
        require(digest(out/k)==h,"Score receipt")
    def mapping(file,cols):
        data = records(out/file)
        d = {tuple(r[k] for k in cols):r for r in data}
        require(len(d)==len(data),"Duplicate summary key")
        return d
    head = ["era","subset","aggregation","contrast"]
    summary = mapping("summary.csv",head)
    cells = mapping("contributions.csv",head+["cell"])
    severity = mapping("severity.csv",["era","period","threshold","relation"])
    stats = dict(summary_rows=0,cells=0,severity=0,numbers=0,max_abs_error=0.)
    for era,folder in zip(ERAS,(early,recent)):
        first,data = independently_read(folder,era)
        lo,hi = (1997,2009) if era=="historical" else (2023,2025)
        t = np.arange(hours(lo),hours(hi+1)-24,3)-first
        yrs = np.searchsorted([hours(k,12,31)+24-first for k in range(lo,hi+1)],t,side="right")+lo
        codes,low = local_events(data[:,0])
        ids = codes[t+24]
        y = data[t+24,0]
        rows = records(out/(era+"-forecasts-local.csv"))
        v = lambda k: np.array([float(r[k]) if r[k] else np.nan for r in rows])
        strict = v("strict")
        missing = np.isnan(strict)
        stats["severity"] += inspect_severity(era,yrs,y,ids,missing,severity)
        pred = np.stack([v("native"),np.where(missing,data[t-2,0],strict),
                         np.where(missing,v("ridge"),strict),v("inclusive"),v("ridge")],axis=-1)
        loss = (pred-y[:,None])**2
        def inspect(k,mask,how="issue"):
            inspect_subset((era,k,how),mask,yrs,ids,missing,loss,summary,cells,stats)
        inspect("all",np.ones_like(missing))
        inspect("partial",missing)
        inspect("complete",~missing)
        severe = sorted(set(ids[y<=-100]))
        if severe:
            worst = min(severe,key=lambda ix:low[ix])
            require(utc(worst+first)==info["eras"][era]["strongest_episode"],"Wrong event")
            inspect("without_strongest",ids!=worst)
        for threshold in (100,200):
            for how in ("issue","event"):
                inspect("dst_le_"+str(threshold),y<=-threshold,how)
        for yr in range(lo,hi+1):
            inspect("year_"+str(yr),yrs==yr)
    require(not summary and not severity and not cells,"Unverified results")
    save(out/"score-audit.json",stats)
    print(stats)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("early","recent","out"):
        p.add_argument("--"+k,required=True,type=Path)
    check(**vars(p.parse_args()))
