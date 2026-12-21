"""Join observations after the prediction receipt and report both trained services and gaps."""
import argparse
import json
from pathlib import Path

import numpy as np
from archives import (LOCK,PLAN,ERAS,design,digest,load,stamp,require,save,table,records,schedule)

# Indices in the completed predictions matrix. Never use the full set for direct comparisons.
PAIRS = (("native_strict_persistence",0,1),("native_strict_ridge",0,2),
         ("inclusive_native",3,0),("strict_ridge",1,4),
         ("native_ridge",0,4),("inclusive_ridge",3,4))
CHANGE = "ridge_minus_persistence_gap"
NAMES = [k for k,_,_ in PAIRS]+[CHANGE]


def episodes(first,v):
    """Group threshold hours at gaps of at most 24 hours. Keep only threshold hours tagged."""
    times = np.flatnonzero(v[:,0]<=-50)
    new = np.r_[True,np.diff(times)>24]
    starts = times[new]
    ids = new.cumsum()-1
    minimum = np.full(len(starts),np.inf)
    np.minimum.at(minimum,ids,v[times,0])
    tags = np.full(len(v),-1,dtype=int)
    tags[times] = starts[ids]+first
    return tags,dict(zip(starts+first,minimum))


def check_bridge(grid,rows,y,ids,missing,first,v):
    require(digest(grid)==design()["recent_grid_sha256"],"Different reference grid")
    n = 0
    for i,r in enumerate(records(grid)):
        p = rows[i]
        event = stamp(ids[i]) if ids[i]>=0 else ""
        require((p["issue_utc"],p["target_utc"])==(r["issue_utc"],r["target_utc"]) and
                float(r["truth_nt"])==y[i] and int(r["missing_cells"])==missing[i] and
                float(r["latest_dst"])==float(p["persistence"]) and
                bool(int(r["legacy_member"]))==(missing[i]==0) and r["episode_id"]==event,
                "Bridge mismatch at "+r["issue_utc"])
        n += 1
    require(n==len(y)==8760,"Recent support")
    hashes = {"features.csv":"fcb04343cccf74cd8ae94df9321cd0270317cde13991e427b61fe0e3ba4be5e6",
              "features_warmup.csv":"32dd2e81aa43012402d0b34691e287d8910f01147221f09d3b96cf6ab4b88972"}
    checked = 0
    for file,h in hashes.items():
        path = grid.with_name(file)
        require(digest(path)==h,"Reference inputs changed")
        start = schedule("recent")[0]-(23 if "warmup" in file else 0)
        for j,r in enumerate(records(path)):
            t = start+j
            require(stamp(t)==r["issue_utc"] and stamp(t-2)==r["source_hour_utc"],"Wrong feature time")
            x = np.array([float(k) if k else np.nan for k in list(r.values())[2:7]])
            require(np.array_equal(x,v[t-2-first],equal_nan=True),"Wrong feature")
            checked += 1
    require(checked==26303,"Recent feature count")
    return dict(issues=n,feature_hours=checked,feature_cells=checked*5)


def read_panel(folder,out,era,grid):
    keys = schedule(era)
    first,v = load(folder,era)
    idx = keys-first+24
    y = v[idx,0]
    require(np.isfinite(y).all(),"Verification missing in "+era)
    tags,mins = episodes(first,v)
    event = tags[idx]
    rows = records(out/(era+"-forecasts-local.csv"))
    require(len(keys)==len(rows) and all((r["issue_utc"],r["target_utc"])==(stamp(t),stamp(t+24))
            for t,r in zip(keys,rows)),"Forecast keys")
    def vec(k):
        return np.array([float(r[k]) if r[k] else np.nan for r in rows])
    missing = vec("missing_cells").astype(int)
    strict = vec("strict")
    require(np.array_equal(missing>0,np.isnan(strict)) and np.isfinite(vec("persistence")).all(),
            "Invalid abstention or persistence")
    recent = check_bridge(grid,rows,y,event,missing,first,v) if era=="recent" else None
    pred = np.column_stack([vec("native"),np.where(missing,vec("persistence"),strict),
                            np.where(missing,vec("ridge"),strict),vec("inclusive"),vec("ridge")])
    complete = missing==0
    require(np.isfinite(pred).all() and np.array_equal(pred[complete,0],strict[complete]),"Service failure")
    year = np.array([int(r["issue_utc"][:4]) for r in rows])
    return y,complete,pred,year,event,mins,recent


def errors(rms):
    d = np.stack([rms[...,j]-rms[...,k] for _,j,k in PAIRS],axis=-1)
    return np.concatenate([d,(d[...,1]-d[...,0])[...,None]],axis=-1)


def roots(mass):
    with np.errstate(divide="ignore",invalid="ignore"):
        return np.sqrt(np.maximum(mass[...,:-1],0.)/mass[...,[-1]])


def by_year(loss,mask,years):
    """Block resampling of the calendar with mask, plus deletion of whole years."""
    numeric = np.column_stack([loss, np.ones(len(loss))])*mask[:,None]
    annual = []
    blocks = 0
    draws = np.zeros((4000,numeric.shape[1]))
    rng = np.random.default_rng(314159)
    for year in np.unique(years):
        x = numeric[years==year]
        n = len(x)
        starts = rng.integers(n,size=(4000,(n+223)//224))
        lengths = np.minimum(224,n-np.arange(0,n,224))
        prefix = np.vstack([np.zeros(x.shape[1]),np.tile(x,(2,1)).cumsum(axis=0)])
        draws += (prefix[starts+lengths]-prefix[starts]).sum(axis=1)
        blocks += len(np.unique(np.flatnonzero(x[:,-1])//224))
        if x[:,-1].sum():
            annual.append(x.sum(axis=0))
    omitted = None
    if len(annual)>1:
        omitted = errors(roots(np.sum(annual,axis=0)-np.array(annual)))
    return errors(roots(draws)) if blocks>=2 else None, omitted, blocks


def by_event(loss,mask,ids,equal):
    """Full paired episode draws, normalized by hours or by episodes."""
    events,code = np.unique(ids[mask],return_inverse=True)
    require((events>=0).all(),"Unassigned severe hour")
    stats = np.zeros((len(events),loss.shape[1]+1))
    np.add.at(stats,code,np.column_stack([loss[mask],np.ones(mask.sum())]))
    if equal:
        stats /= stats[:,[-1]]
    draws = omitted = None
    if len(events)>1:
        sample = np.random.default_rng(314159).integers(len(events),size=(10000,len(events)))
        draws = errors(roots(stats[sample].sum(axis=1)))
        omitted = errors(roots(stats.sum(axis=0)-stats))
    return draws,omitted,len(events)


def interval(draws,i,quantile):
    if draws is None:
        return None,None
    v = draws[:,i]
    v = v[np.isfinite(v)]
    if quantile:
        return np.quantile(v,[.025,.975]) if len(v)>=.95*len(draws) else (None,None)
    return (v.min(),v.max()) if len(v) else (None,None)


def measure(era,name,sel,complete,loss,years,ids,scheme,summary,components):
    n = int(sel.sum())
    weights = sel.astype(float)
    equal = scheme=="event"
    if equal and n:
        _,codes,counts = np.unique(ids[sel],return_counts=True,return_inverse=True)
        weights[sel] = 1/counts[codes]
    if n:
        weights /= weights.sum()
    rms = np.sqrt(weights@loss)
    gap = errors(rms)
    if scheme=="annual" or not n:
        draws,omit,groups = None,None,0
    elif scheme=="time":
        draws,omit,groups = by_year(loss,sel,years)
    else:
        draws,omit,groups = by_event(loss,sel,ids,equal)
    for i,label in enumerate(NAMES):
        lo,hi = interval(draws,i,True)
        low,high = interval(omit,i,False)
        base = dict(era=era,subset=name,aggregation="event" if equal else "issue",contrast=label)
        av=bv=common=direct_a=direct_b=direct=None
        if label!=CHANGE:
            _,a,b = PAIRS[i]
            if n:
                av,bv=rms[a],rms[b]
            ma = complete if a in (1,2) else np.ones_like(sel)
            mb = complete if b in (1,2) else np.ones_like(sel)
            use = ma & mb & sel
            common = int(use.sum())
            if common:
                if equal:
                    _,code,count = np.unique(ids[use],return_counts=True,return_inverse=True)
                    local = 1/count[code]
                else:
                    local = np.ones(common)
                direct_a,direct_b = np.sqrt(np.average(loss[use][:,[a,b]],axis=0,weights=local))
                direct = direct_a-direct_b
            total = 0.
            for cell,mask in (("both",ma&mb),("a_only",ma&~mb),("b_only",~ma&mb),("neither",~ma&~mb)):
                m = sel & mask
                s = float(weights[m]@(loss[m,a]-loss[m,b]))
                total += s
                components.append(dict(**base,cell=cell,count=int(m.sum()),weight=weights[m].sum(),
                                       mse_contribution=s if n else None))
            require(not n or abs(total-(av-bv)*(av+bv))<1e-7,"MSE identity")
        summary.append(dict(**base,n=n,partial=int((sel&~complete).sum()),common=common,
                            direct_a=direct_a,direct_b=direct_b,direct_gap=direct,
                            service_a=av,service_b=bv,gap=gap[i] if n else None,
                            resample="none" if scheme=="annual" else "28d" if scheme=="time" else "episode",
                            groups=groups,lo=lo,hi=hi,omit_low=low,omit_high=high))


def score(early,recent,out,grid):
    receipt = json.loads((out/"forecast-seal.json").read_bytes())
    require(digest(out/"calendars.json")==receipt["calendars_sha256"],"Changed calendar seal")
    for name,h in receipt["files"].items():
        require(digest(out/name)==h,"Forecast changed after sealing")
    summary,counts,cells = [],[],[]
    details = {}
    for era,folder in zip(ERAS,(early,recent)):
        y,comp,pred,year,ids,mins,bridge = read_panel(folder,out,era,grid)
        loss = (pred-y[:,None])**2
        severe = np.unique(ids[y<=-100])
        worst = min(severe,key=lambda e:(mins[e],e)) if len(severe) else None
        details[era] = dict(strongest_episode=stamp(worst) if worst is not None else None,
                            excluded=0 if worst is None else int((ids==worst).sum()),
                            measured=len(y),partial=int((~comp).sum()),bridge=bridge)
        def add(name,mask,scheme="time"):
            measure(era,name,mask,comp,loss,year,ids,scheme,summary,cells)
        all_dates = np.ones(len(year),bool)
        add("all",all_dates)
        add("complete",comp)
        add("partial",~comp)
        if worst is not None:
            add("without_strongest",ids!=worst)
        periods = [("all",all_dates)]
        for yr in sorted(set(year)):
            add("year_"+str(yr),year==yr,"annual")
            periods.append((str(yr),year==yr))
        for threshold in (-100,-200):
            flag = y<=threshold
            for scheme in ("storm","event"):
                add("dst_le_"+str(-threshold),flag,scheme)
            for period,mask in periods:
                for label,sel in (("le",mask&flag),("above",mask&~flag)):
                    missing = sel & ~comp
                    events = lambda v: int(len(set(ids[v & (ids>=0)])))
                    counts.append(dict(era=era,period=period,threshold=threshold,relation=label,
                                       n=int(sel.sum()),partial=int(missing.sum()),
                                       partial_share=float(missing.sum()/sel.sum()) if sel.any() else None,
                                       episodes=events(sel),partial_episodes=events(missing)))
        print(era,details[era])
    files = {"summary.csv":summary,"severity.csv":counts,"contributions.csv":cells}
    for file,rows in files.items():
        table(out/file,rows)
    save(out/"scoring.json",dict(lock=LOCK,protocol=PLAN,forecasts_sha256=digest(out/"forecast-seal.json"),
         eras=details,outputs={name:digest(out/name) for name in files}))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("early","recent","out","grid"):
        p.add_argument("--"+k,type=Path,required=True)
    score(**vars(p.parse_args()))
