"""Fit matched-history Wind models and seal every forecast before the score step."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path

import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits

from inputs import (ERAS,PLAN,LOCK,clocks,check,design,digest,hour,inventory,read,save,series,
                    sha256,stamp,table)
from check_clock import check as compare_clocks


def window(v,idx):
    check(idx.min()>=25 and idx.max()-2<len(v),"Window outside archive")
    return v[idx[:,None]-np.arange(2,26)].transpose(0,2,1).reshape(len(idx),96)


def predict(x,y,histories):
    """Field-only estimates come from an independent fit to the same complete rows."""
    means = np.full(len(histories),y.mean())
    def issue(width):
        scale = StandardScaler().fit(x[:,:width])
        model = Ridge(alpha=1.,solver="cholesky").fit(scale.transform(x[:,:width]),y)
        block = histories[:,:width]
        filled = np.where(np.isnan(block),scale.mean_,block)
        return model.predict(scale.transform(filled))
    full,field = issue(96),issue(24)
    last = np.where(np.isnan(histories[:,0]),means,histories[:,0])
    strict = np.where(np.isfinite(histories).all(axis=1),full,np.nan)
    available = np.where(np.isfinite(histories[:,:24]).all(axis=1),field,np.nan)
    strong = np.where(np.isfinite(available),available,last)
    check(np.isfinite([means,last,strong,full]).all(),"Incomplete fallback")
    return dict(filled=full,strict=strict,field=available,persistence=last,strong=strong,mean=means)


def signature(x,fmt="<f8"):
    return sha256(np.asarray(x,dtype=fmt).tobytes()).hexdigest()


def training(first,v,t,year):
    end = hour(year-1,12,5)
    u = t[t+74<end]
    past = v[:end-first]
    x = window(past,u-first)
    y = past[u-first+72,0]
    use = np.isfinite(x).all(axis=1)&np.isfinite(y)
    t,x,y = u[use],x[use],y[use]
    check(len(t)>=120 and t[-1]+74<end,"Insufficient history or future observations")
    info = dict(eligible=len(u),training=len(y),start=stamp(t[0]),last=stamp(t[-1]),
                target_ready=stamp(t[-1]+74),cutoff=stamp(end),issue_sha256=signature(t,"<i8"),
                predictors_sha256=signature(x),labels_sha256=signature(y))
    return x,y,info


def forecast(old,recent,out,calendar):
    cfg = design()
    inventory(old,recent,calendar/"kit/r2/public_manifest.zip")
    timing = compare_clocks(old,recent)
    cal = json.loads((out/"calendars.json").read_bytes())
    check(cal["lock"]==LOCK and cal["protocol"]==PLAN,"Schedule design")
    hashes,metrics,quality = {},{},{}
    for era,(start,begin,end),folder in zip(ERAS,cfg["windows"],(old,recent)):
        path = out/(era+"-calendar.csv")
        check(digest(path)==cal["files"][path.name],"Unsealed schedule change")
        keys = read(path)
        t = clocks(begin,end)
        check(len(t)==len(keys) and all((r["issue_utc"],r["target_utc"])==(stamp(k),stamp(k+72))
              for k,r in zip(t,keys)),"Wind keys")
        tr = np.arange(hour(start,1,3),hour(end+1),48)
        check(not np.any((t-tr[0])%48),"Clock phase")
        first,values,quality[era] = series(folder,start,end)
        saved = []
        metrics[era] = {}
        for year in range(begin,end+1):
            idx = np.flatnonzero((t>=hour(year))&(t<hour(year+1)))
            x,y,record = training(first,values,tr,year)
            inputs = window(values,t[idx]-first)
            forecast = predict(x,y,inputs)
            for j,i in enumerate(idx):
                row = dict(keys[i],missing_cells=int(np.isnan(inputs[j]).sum()))
                row.update({name:float(q[j]) if np.isfinite(q[j]) else None for name,q in forecast.items()})
                saved.append(row)
            metrics[era][year] = dict(**record,n=len(idx),test_features_sha256=signature(inputs))
            print(year,record["training"],len(idx),"origins",np.isfinite(forecast["strict"]).sum(),"strict")
        for suffix in ("forecasts-local","models"):
            file = out/(era+"-"+suffix+".csv")
            public = [{k:v for k,v in r.items() if k not in ("persistence","strong","mean")} for r in saved]
            table(file,saved if suffix=="forecasts-local" else public)
            hashes[file.name] = digest(file)
    table(out/"clock.csv",timing)
    save(out/"forecast-seal.json",dict(created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
         calendars_sha256=digest(out/"calendars.json"),quality=quality,files=hashes,folds=metrics))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("old","recent","out","calendar"):
        p.add_argument("--"+k,type=Path,required=True)
    with threadpool_limits(limits=1):
        forecast(**vars(p.parse_args()))
