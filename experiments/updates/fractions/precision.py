"""Reconstruct the final critical values directly from the two bulletin ledgers and stored maxima.

The extra ranks are a check on finite draw precision. They do not change the reported 95% family.
"""
from collections import defaultdict
from datetime import date
from fractions import Fraction as F
from pathlib import Path
import csv
import json
import argparse
import numpy as np
from threadpoolctl import threadpool_limits


def data(path):
    with path.open(encoding="utf8",newline="")as io:
        yield from csv.DictReader(io)


def require(ok,where):
    if not ok:
        raise ValueError(where)


def vectors(main,ledger,mid,amp):
    root=main/"experiments"
    x={r["target_utc"][:10]:int(r["flux"]) for key in ("decade","flare")
       for r in data(root/key/"data/days.csv")}
    y={r["target_utc"]:int(r["kp_thirds"])/3 for folder in ("decade/data","kp/data","kp/data-2026")
       for r in data(root/folder/"observations.csv")}
    shapes={r["date"]:[float(F(s)) for s in r["forecast"].split()]for r in data(amp/"shape.csv")}
    kp,radio={},{}
    for r in data(ledger/"reports.csv"):
        if r["comparison"]=="P1"and r["task"]=="Kp":
            kp[r["date"]]=r
    for r in data(mid/"midnight.csv"):
        if r["comparison"]in ("PRE_TDF.48_24.cap","DSF_TDF.48_24.cap"):
            radio[r["date"],r["comparison"][:3]]=r
    require(len(kp)==5021 and len(radio)==10042,"Public roster")
    by=defaultdict(list)
    for d,r in sorted(kp.items()):
        def center(a):
            return a-a.mean()
        def four(a,b,obs):
            old=np.square(a-obs).mean()
            new=np.square(b-obs).mean()
            mid=np.square((a+b)/2-obs).mean()
            return [old-new,old-mid,mid-new,old-new-np.square(a-b).mean()]
        a,b=[np.array(q.split(),dtype=float)/3 for q in (r["baseline"],r["offered"])]
        z=np.array([y[d+f"T{h:02d}:00:00Z"]for h in range(0,24,3)])
        v=four(a,b,z)+four(a.mean(),b.mean(),z.mean())+four(center(a),center(b),center(z))
        v.extend([np.mean(np.square(b.mean()-z)-np.square(b-z)),np.mean(abs(b.mean()-z)-abs(b-z)),
                  2*center(b).dot(center(z))/8,
                  ((b>=5)&(z>=5)).sum()-(b>=5).sum()*(z>=5).sum()/8])
        if d in shapes:
            v.append(np.mean(np.square(b.mean()-z)-np.square(shapes[d]-z)))
        series=[]
        for name in ("DSF","PRE"):
            q=radio[d,name]
            p,s=(np.float64(q[k])/100 for k in ("baseline","offered"))
            w=four(p,s,x[d])
            series.append(w[0])
            v.extend(w)
        v.append(series[1]-series[0])
        by[r["group"]].append((date.fromisoformat(d),v))
    require(sum(len(q[0][1])for q in by.values())==102,"Expected 102 public columns")
    return by


def run(main,ledger,mid,amp,reference,out):
    cases=vectors(main,ledger,mid,amp)
    bands=list(data(reference/"stress_bands.csv"))
    checks=[]
    for width,seed in ((28,151231),(56,151232)):
        prior=[float(r["z"])for r in data(reference/"stress_max.csv") if int(r["width"])==width]
        require(len(prior)==10000,"Prior maxima")
        combined=np.array(prior)
        for key,seq in cases.items():
            nums=[]
            sizes=[]
            raw=np.array([q[1]for q in seq])
            for year in sorted({q[0].year for q in seq}):
                sample=raw[[t.year==year for t,_ in seq]]
                cuts=np.arange(0,len(sample),width)
                n=len(cuts)
                size=np.diff(np.r_[cuts,len(sample)])
                blocks=np.add.reduceat(sample,cuts,axis=0)
                take=np.trunc(np.random.default_rng([seed,year]).random((10000,n))*n).astype(int)
                nums.append(blocks[take].sum(axis=1))
                sizes.append(size[take].sum(axis=1))
            trial=sum(nums)/sum(sizes)[:,None]
            sd=trial.std(axis=0,ddof=1)
            use=sd>1e-12
            if use.any():
                values=abs(trial[:,use]-raw.mean(axis=0)[use])/sd[use]
                combined=np.maximum(combined,values.max(axis=1))
        critical=np.sort(combined)
        subset=[r for r in bands if int(r["width"])==width]
        require(len(subset)==174 and all(abs(float(q["critical"])-critical[9500])<1e-8 for q in subset),
                "Critical value reconstruction")
        nearby=[]
        for r in subset:
            if r["supported"]!="1":
                continue
            threshold=abs(float(r["estimate"]))/float(r["sd"])
            if critical[9450]<=threshold<=critical[9550]:
                nearby.append([r[k]for k in ("task","comparison","period","part","metric")])
        checks.append(dict(width=width,q945=round(float(critical[9450]),8),q95=round(float(critical[9500]),8),
                           q955=round(float(critical[9550]),8),nearby=nearby))
    with out.open("x",encoding="utf8",newline="\n")as io:
        json.dump(checks,io,indent=2,sort_keys=True)
        io.write("\n")
    print(checks)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("main","ledger","mid","amp","reference","out"):
        ap.add_argument(key,type=Path)
    with threadpool_limits(limits=1):
        run(**vars(ap.parse_args()))
