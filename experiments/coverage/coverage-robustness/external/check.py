"""Second calculation from fixed-width archive values, schedules and fit coefficients."""
import argparse
import csv
from datetime import datetime, timedelta
from hashlib import sha256
from math import cos, radians, sqrt, fsum
from statistics import fmean, pstdev
from pathlib import Path
import json
import numpy as np
from replay import forecasts

HERE=Path(__file__).resolve().parent


def read(p):
    with p.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def load(p):
    return json.loads(p.read_bytes())


def ensure(condition):
    if not condition:
        raise ValueError("Helios replay check failed")


def close(x,y):
    np.testing.assert_allclose(x,float(y),atol=1e-7,rtol=0)


def truth(cache,target):
    samples={}
    for f in sorted(cache.glob(f"he{target}_*.asc")):
        for line in f.read_text(encoding="ascii").splitlines():
            year,day,hr=int(line[0:4]),int(line[4:8]),int(line[8:11])
            time=datetime(year,1,1)+timedelta(days=day-1,hours=hr)
            speed,lat,lon=[float(line[j:j+7]) for j in (107,114,121)]
            val=speed*cos(radians(lat))*cos(radians(lon))
            ok=0<speed<9999.9 and abs(lat)<=90 and abs(lon)<=180 and 125<=val<=1000
            samples[time]=val if ok else None
    return samples


def predict(model,x):
    return model["intercept"]+fsum((v-m)*slope/scale for v,m,scale,slope in
                                   zip(x,model["mean"],model["std"],model["slopes"]))


def check(cache,out):
    seal=load(out/"prediction-seal.json")
    for folder,items in [(out,seal["files"]),(HERE,seal["scripts"])]:
        for name,h in items.items():
            ensure(sha256((folder/name).read_bytes()).hexdigest()==h)
    for name,entry in load(HERE/"archive-lock.json").items():
        ensure(sha256((cache/name).read_bytes()).hexdigest()==entry["sha256"])
    ensure(load(HERE/"freeze.json")["files"]==seal["scripts"])
    total=leaks=n=0
    counts={}
    for target in (1,2):
        panel=f"to_h{target}"
        raw=truth(cache,target)
        fits=load(out/f"{panel}-fit.json")
        rows=read(out/f"{panel}-local.csv")
        dates=read(out/f"{panel}-schedule.csv")
        ensure(len(dates)==len(rows))
        per_orbit={}
        for d,r in zip(dates,rows):
            ensure(all(d[k]==r[k] for k in d))
            t=datetime.fromisoformat(d["issue_utc"][:-1])
            end=datetime.fromisoformat(d["target_utc"][:-1])
            ensure(t.hour==0 and t+timedelta(days=1)==end)
            vals=[raw[t-timedelta(hours=k)] for k in range(25,1,-1)]
            hour=int((t-datetime(1970,1,1)).total_seconds()/3600)
            past={hour-25+i:v if v is not None else np.nan for i,v in enumerate(vals)}
            # A forecast reconstructed from the truncated prefix must agree with the archived one.
            only=forecasts([d],past,fits)[0]
            changed=forecasts([d],dict(list(past.items())+[(hour+j,999.0) for j in range(-1,25)]),fits)[0]
            ensure(only==changed)
            try:
                _=past[hour+24]
            except KeyError:
                leaks+=1
            ensure(only["state"]==r["state"])
            good=list(filter(None,vals))
            recent=list(filter(None,vals[-6:]))
            strict=vals[-1] is not None and len(good)>=18 and len(recent)>=4
            ensure(bool(r["strict"])==bool(r["ridge"])==strict)
            ensure(bool(r["relaxed"])==bool(r["latest"])==(vals[-1] is not None))
            ar=predict(fits["ar"],vals[-1:]) if vals[-1] is not None else None
            ridge=None
            if ar is not None:
                close(ar,r["relaxed"]);close(vals[-1],r["latest"])
            if strict:
                ridge=predict(fits["ridge"],[vals[-1],fmean(recent),fmean(good),pstdev(good)])
                close(ar,r["strict"]);close(ridge,r["ridge"])
            y=raw[end]
            per_orbit.setdefault(r["orbit"],[]).append((ar,strict,ridge,vals[-1],y))
            total+=1
        counts[panel]=len(rows)
        keys=sorted(per_orbit)
        k=len(keys)
        idx=np.random.default_rng(20261212).choice(k,(10000,k),replace=True)
        bases={}
        for info in read(out/"summary.csv"):
            if info["panel"]!=panel:
                continue
            method,fb=info["b"],info["fallback"]
            grid=[]
            for oid in keys:
                block=per_orbit[oid]
                x=[];z=[];lower=[];upper=[]
                for ar,strict,ridge,last,y in block:
                    backup=400. if fb=="400" or last is None else last
                    u=ar if ar is not None else backup
                    v=(ar if method=="strict" else ridge) if strict else backup
                    if y is not None:
                        x.append((u-y)**2);z.append((v-y)**2)
                    choices=[(u-a)**2-(v-a)**2 for a in ([125.,1000.] if y is None else [y])]
                    lower.append(min(choices));upper.append(max(choices))
                grid.append([fmean(x),fmean(z),fmean(lower),fmean(upper)])
            m=np.array(grid)
            x,z,l,u=m.mean(axis=0)
            for val,name in [(sqrt(x),"rmse_a"),(sqrt(z),"rmse_b"),(l,"lower_mse"),(u,"upper_mse")]:
                close(val,info[name])
            w=np.column_stack([(idx==j).sum(axis=1) for j in range(k)])/k
            draws=np.sqrt(w @ m[:,0])-np.sqrt(w @ m[:,1])
            if fb=="400":
                bases[method]=draws
            for dist,x,y in [(draws,"lo95","hi95"),(draws-bases[method],"shift_lo95","shift_hi95")]:
                a,b=np.quantile(dist,[.025,.975])
                close(a,info[x]);close(b,info[y])
            n+=1
    ensure(n==8 and total==leaks==932)
    return dict(status="passed",schedules=counts,policy_rows=n,forecast_prefix_checks=total,
                blocked_future_reads=leaks,atol=1e-7,
                scope="Secondary forecast, MSE, RMSE, bounds and paired interval calculation, conditional on schedules and fits.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    result=check(a.cache,a.out)
    with (a.out/"check.json").open("x",encoding="utf8",newline="\n") as stream:
        json.dump(result,stream,indent=2)
        stream.write("\n")
    print(result)
