"""Combine the locked and post hoc families without discarding unsupported positions."""
import numpy as np
from resample import grouping, N, SIM, LABELS
from issue import need, rows
from score import table, mean_orbit, strain


def add(cases, meta, days, groups, valid, loss, names, first=False):
    need(loss.shape==(int(valid.sum()),len(names)) and np.isfinite(loss).all(), "Score matrix")
    cases.append((dict(meta,family="initial" if first else "followup"),days,groups,valid,loss,names))


def original(cases,meta,days,groups,a,b,y,first=True):
    _,d,g,good,values=strain(meta,a,b,y,days,groups)
    add(cases,meta,d,g,good,values,LABELS,first)


def moments(pos,draws,size,transfer,loss):
    counts=np.bincount(pos,minlength=size)
    sums=np.stack([np.bincount(pos,weights=q,minlength=size) for q in loss.T],axis=1)
    if transfer:
        need((counts>0).all(),"Orbit with no valid day")
        sums/=counts[:,None]
        counts=np.ones(size)
    n=counts.sum()
    point=sums.sum(axis=0)/n
    need((n>counts).all(),"Single supported unit")
    minus=(sums.sum(axis=0)-sums)/(n-counts)[:,None]
    # Index sums avoid platform-specific BLAS reduction order.
    weights=np.zeros((N,size),dtype=np.int16)
    for j in range(draws.shape[1]):
        weights[np.arange(N),draws[:,j]]+=1
    values=np.zeros((N,loss.shape[1]))
    sizes=np.zeros(N)
    for i in range(size):
        sizes+=weights[:,i]*counts[i]
        values+=weights[:,i,None]*sums[i]
    need(min(sizes)>0,"Undefined resample")
    return point,values/sizes[:,None],minus,(np.abs(sums)>1e-11).sum(axis=0)


def expand(cases, base, out, supplement):
    results, maxima, deletes=[],[],[]
    lookup = {(r["task"],r["comparison"],r["period"],r["part"],r["metric"],int(r["width"])):r
              for r in rows(base/"bands.csv")}
    initial=sum(len(names) for meta,*_,names in cases if meta["family"]=="initial")
    total=sum(len(names) for *_,names in cases)
    need((initial,total)==((64,92) if supplement else (104,150)), "Wrong family size")
    for meta,days,groups,valid,loss,names in cases:
        orb=meta["task"] in {"solo","psp"}
        units=groups[valid] if orb else np.array([v.year for v in days[valid]])
        per=mean_orbit(loss,units) if orb else loss
        if len(set(units))<2:
            continue
        for k,unit in enumerate(sorted(set(units))):
            keep=np.arange(len(per))!=k if orb else units!=unit
            value=per[keep].mean(axis=0)
            for j,name in enumerate(names):
                deletes.append(dict(meta,metric=name,omit=unit,
                                    retained=int(keep.sum()),estimate=value[j]))
    for width,seed in ((28,151231),(56,151232)):
        stats=[]
        if supplement:
            a=[r for r in rows(supplement/"extended_max.csv") if int(r["width"])==width]
            need([int(v["draw"]) for v in a]==list(range(N)), "Draw alignment")
            private=np.array([float(r["z"])for r in a])
        else:
            private=np.zeros(N)
        public=np.zeros(N)
        for meta,days,groups,valid,loss,names in cases:
            loc=meta["task"]
            pos,draws,size,orb=grouping(days,groups,valid,width,loc,seed)
            mu,boot,omit,hits=moments(pos,draws,size,orb,loss)
            for i,name in enumerate(names):
                std=float(boot[:,i].std(ddof=1))
                enabled=hits[i]>=2 and std>1e-12
                if enabled:
                    target=private if loc in SIM else public
                    np.maximum(target,np.abs(boot[:,i]-mu[i])/std,out=target)
                d=dict(meta,width=width,metric=name,scheduled=len(days),verified=int(valid.sum()),
                       estimate=mu[i],units=size,active=int(hits[i]),sd=std,
                       omit_min=omit[:,i].min(),omit_max=omit[:,i].max(),supported=int(enabled))
                if not orb:
                    delta=(loss.sum(axis=0)[i]-loss[:,i])/(len(loss)-1)
                    d.update(day_min=min(delta), day_max=max(delta))
                stats.append(d)
        private=private.round(10)
        joint=np.maximum(private,public.round(10))
        critical=float(np.quantile(joint,.95,method="higher"))
        for i,v in enumerate(private):
            maxima.append(dict(width=width,draw=i,z=format(v,".10f")))
        for v in stats:
            v["critical"]=critical
            if v["family"]=="initial":
                ref=lookup[v["task"],v["comparison"],v["period"],v["part"],v["metric"],width]
                need(all(np.isclose(v[c],float(ref[c]),atol=5e-9,rtol=1e-8)
                         for c in ("estimate","sd","units","active","supported"))
                     and critical>=float(ref["critical"])-1e-8, "Initial statistics changed")
            if v["supported"]:
                v["low"]=v["estimate"]-critical*v["sd"]
                v["high"]=v["estimate"]+critical*v["sd"]
            results.append(v)
    need(len(set((r["task"],r["comparison"],r["period"],r["part"],r["metric"],r["width"])
                 for r in results))==2*total, "Duplicated family slot")
    table(out/"extended_max.csv",maxima)
    table(out/"extended.csv",results)
    table(out/"omissions.csv",deletes)
