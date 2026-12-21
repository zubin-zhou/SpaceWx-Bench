"""Wind service comparisons under historical transfer and nonnegative missing outcomes."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np

from inputs import (ERAS,LOCK,PLAN,HERE,ZERO,H,check,clocks,design,digest,hour,read,save,series,
                    stamp,table,inventory)
from forecast import window,training
sys.path.insert(0,str(HERE.parents[1]/"benchmark"))
sys.path.insert(0,str(HERE.parents[1]/"benchmark/issue_grid"))
from joint_bounds import nonnegative_outcomes
from numeric_identity import match

COMPARISONS = (("control","persistence"),("control","strong"),("control","mean"),
               ("models","persistence"),("models","mean"))


def vector(rows,key):
    return np.array([float(r[key]) if r[key] else np.nan for r in rows])


def original(calendar,recent):
    # The first original training fold supplies a diagnostic upper cap only.
    with ZipFile(calendar/"kit/r2/public_manifest.zip") as f:
        train = json.loads(f.read("folds.json"))["c1_wind_b72"]["2023"]["target_valid_fit_origins_utc"]
    first,v,_ = series(recent,2010,2022)
    dates = np.array([(datetime.fromisoformat(t[:19])-ZERO)//H for t in train])
    check((dates+74<hour(2022,12,5)).all(),"Wrong first D1 cutoff")
    labels = v[dates-first+72,0]
    check(len(labels)==1428 and np.isfinite(labels).all(),"Invalid original fit targets")
    path = calendar/"input-grid/d1/ledger.csv"
    check(match(path.read_bytes(),design()["old_ledger"]),"Original ledger")
    rows = read(path)
    y = vector(rows,"truth_nt")
    x = read(path.with_name("features.csv"))
    features = np.array([[float(v) if v else np.nan for v in list(row.values())[1:]] for row in x])
    check(features.shape==(692,96) and len(y)==692,"Changed core D1")
    forecasts = {name:vector(rows,name+"_nt") for name in ("strict","filled","mean","persistence","strong")}
    forecasts["field"] = np.where(np.isfinite(features[:,:24]).all(axis=1),vector(rows,"field_nt"),np.nan)
    return rows,features,y,forecasts,float(labels.max())


def temporal(out,era,folder,window_spec,old):
    start,begin,end = window_spec
    first,v,_ = series(folder,start,end)
    t = clocks(begin,end)
    x = window(v,t-first)
    _,labels,_ = training(first,v,np.arange(hour(start,1,3),hour(end+1),48),begin)
    y = v[t+72-first,0]
    rows = read(out/(era+"-forecasts-local.csv"))
    check(len(t)==len(rows) and all((r["issue_utc"],r["target_utc"])==(stamp(k),stamp(k+72))
          for k,r in zip(t,rows)),"Calendar mismatch")
    check(np.array_equal(np.isnan(x).sum(axis=1),vector(rows,"missing_cells")),"Missing-cell mismatch")
    f = {k:vector(rows,k) for k in ("strict","filled","field","mean","persistence","strong")}
    complete = np.isfinite(x).all(axis=1)
    check(np.array_equal(complete,np.isfinite(f["strict"])) and
          np.array_equal(np.isfinite(x[:,:24]).all(axis=1),np.isfinite(f["field"])) and
          np.array_equal(f["strict"][complete],f["filled"][complete]),"Issuance changed")
    if era=="recent":
        ref,features,old_y,old_f,_ = old
        check(all(r["issue_utc"]==s["issue_utc"] and r["target_utc"]==s["target_utc"]
                  for r,s in zip(rows,ref)) and np.array_equal(y,old_y[:len(t)],equal_nan=True),
              "Different recent clock or verification")
        check(np.array_equal(x,features[:len(t)],equal_nan=True),"Recent feature drift")
        for k in ("strict","field"):
            check(np.array_equal(np.isfinite(f[k]),np.isfinite(old_f[k][:len(t)])),"Changed masks")
    return rows,x,y,f,float(labels.max())


def blocks(rows):
    years = np.array([int(r["issue_utc"][:4]) for r in rows])
    cells = np.array([(datetime.fromisoformat(r["issue_utc"][:19]).timetuple().tm_yday-1)//27 for r in rows])
    keys,ind = np.unique(years*100+cells,return_inverse=True)
    rng = np.random.default_rng(314159)
    draw = np.hstack([rng.choice(idx,(2000,len(idx)),replace=True) for year in np.unique(years)
                      for idx in [np.flatnonzero(keys//100==year)]])
    return years,ind,draw


def resample(x,z,y,mask,block,draw):
    if len(set(block[mask]))<2:
        return None
    data = np.zeros((int(block.max())+1,3))
    np.add.at(data,block[mask],np.column_stack([(x[mask]-y[mask])**2,(z[mask]-y[mask])**2,
                                               np.ones(mask.sum())]))
    sums = data[draw].sum(axis=1)
    with np.errstate(divide="ignore",invalid="ignore"):
        return np.sqrt(sums[:,0]/sums[:,2])-np.sqrt(sums[:,1]/sums[:,2])


def percentiles(v):
    if v is None or np.isfinite(v).mean()<.95:
        return None,None
    return np.nanquantile(v,[.025,.975])


def rmse(f,y,mask):
    return float(np.mean((f[mask]-y[mask])**2)**.5) if mask.any() else None


def summarize(data,era,summary,parts,bounds):
    rows,_,y,f,top = data
    yrs,block,draw = blocks(rows)
    known = np.isfinite(y)
    base = {}
    for contrast,policy in COMPARISONS:
        a,b = (f["filled"],f["strict"]) if contrast=="control" else (f["strict"],f["field"])
        fa,fb = np.isfinite(a),np.isfinite(b)
        x,z = np.where(fa,a,f[policy]),np.where(fb,b,f[policy])
        key = dict(era=era,contrast=contrast,fallback=policy)
        check(np.isfinite([x,z]).all(),"Partial service")
        r = nonnegative_outcomes(x,z,y,np.ones(len(y)),cap=top)
        lo,hi = r.pop("bounds")
        bounds.append(dict(**key,scheduled=len(y),measured=int(known.sum()),**r,
                           lower_at_cap=lo,upper_at_cap=hi))
        if era=="original":
            continue
        masks = [("all",np.ones(len(y),bool))]+[(str(k),yrs==k) for k in np.unique(yrs)]
        for tag,sel in masks:
            valid = sel & known
            common = valid & fa & fb
            direct_a,direct_b = rmse(a,y,common),rmse(b,y,common)
            direct = direct_a-direct_b if common.any() else None
            svc_a,svc_b = rmse(x,y,valid),rmse(z,y,valid)
            gap = svc_a-svc_b if valid.any() else None
            own_draw = direct_draw = None
            omit = []
            if tag=="all":
                own_draw = resample(x,z,y,valid,block,draw)
                direct_draw = resample(a,b,y,common,block,draw)
                for year in np.unique(yrs):
                    keep = valid & (yrs!=year)
                    if keep.any():
                        omit.append(rmse(x,y,keep)-rmse(z,y,keep))
            if policy=="persistence":
                base[(contrast,tag)] = gap,own_draw
            other,sample = base[(contrast,tag)]
            lo,hi = percentiles(own_draw)
            dlo,dhi = percentiles(direct_draw)
            clo,chi = percentiles(own_draw-sample if own_draw is not None and sample is not None else None)
            report = dict(**key,period=tag,scheduled=int(sel.sum()),measured=int(valid.sum()),
                          issued_a=int((sel&fa).sum()),issued_b=int((sel&fb).sum()),common=int(common.sum()),
                          direct_a=direct_a,direct_b=direct_b,direct_gap=direct,direct_lo=dlo,direct_hi=dhi,
                          service_a=svc_a,service_b=svc_b,gap=gap,lo=lo,hi=hi,
                          change=gap-other if gap is not None else None,change_lo=clo,change_hi=chi,
                          omit_low=min(omit,default=None),omit_high=max(omit,default=None))
            summary.append(report)
            mass = 0.
            for cell,m in (("both",fa&fb),("a_only",fa&~fb),("b_only",~fa&fb),("neither",~fa&~fb)):
                q = valid & m
                error = float(np.sum((x[q]-z[q])*(x[q]+z[q]-2*y[q]))/valid.sum()) if valid.any() else None
                parts.append(dict(**key,period=tag,cell=cell,scheduled=int((sel&m).sum()),
                                  measured=int(q.sum()),mse_contribution=error))
                mass += error or 0.
            check(not valid.any() or abs(mass-svc_a**2+svc_b**2)<1e-7,"MSE partition")


def score(old,recent,out,calendar):
    seal = json.loads((out/"forecast-seal.json").read_bytes())
    check(seal["calendars_sha256"]==digest(out/"calendars.json"),"Calendar changed")
    for file,h in seal["files"].items():
        check(digest(out/file)==h,"Forecast file changed")
    inventory(old,recent,calendar/"kit/r2/public_manifest.zip")
    summary,parts,bounds = [],[],[]
    ref = original(calendar,recent)
    summarize(ref,"original",summary,parts,bounds)
    for key,spec,folder in zip(ERAS,design()["windows"],(old,recent)):
        summarize(temporal(out,key,folder,spec,ref),key,summary,parts,bounds)
    tables = {"summary.csv":summary,"contributions.csv":parts,"limits.csv":bounds}
    for name,values in tables.items():
        table(out/name,values)
    save(out/"scoring.json",dict(protocol=PLAN,lock=LOCK,seal=digest(out/"forecast-seal.json"),
         recent_issues_checked=547,recent_cells_checked=547*96,outputs={n:digest(out/n) for n in tables}))
    print("Wind comparisons",len(summary),len(parts),len(bounds))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("old","recent","out","calendar"):
        p.add_argument("--"+k,type=Path,required=True)
    score(**vars(p.parse_args()))
