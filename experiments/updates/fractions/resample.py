"""Paired block or orbit uncertainty. Exchange only the maxima for simulated panels."""
import numpy as np
from issue import need, rows

N = 10000
LABELS = ("gain","half","finish","residual")
SIM = {"psp","solo","Wind"}


def grouping(days, groups, good, width, loc, seed):
    if loc in {"solo","psp"}:
        units=groups[good]
        levels=sorted(set(units))
        pos=np.array([levels.index(q)for q in units])
        draws=np.random.default_rng([seed,100 if loc=="psp" else 200]).integers(len(levels),size=(N,len(levels)))
        return pos,draws,len(levels),True
    # Couple years by uniform variates. The shorter 2026 prefixes have their own numbers of blocks.
    labels=[(d.year,(d.timetuple().tm_yday-1)//width) for d in days]
    levels=sorted(set(labels))
    pos=np.array([levels.index(k)for k,v in zip(labels,good) if v])
    indexes=[]
    for year in sorted({l[0] for l in levels}):
        where=np.array([i for i,l in enumerate(levels) if l[0]==year])
        z=np.random.default_rng([seed,year]).random((N,len(where)))
        indexes.append(where[(z*len(where)).astype(int)])
    return pos,np.hstack(indexes),len(levels),False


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
    values=np.zeros((N,4))
    sizes=np.zeros(N)
    for i in range(size):
        sizes+=weights[:,i]*counts[i]
        values+=weights[:,i,None]*sums[i]
    need(min(sizes)>0,"Undefined resample")
    return point,values/sizes[:,None],minus,(np.abs(sums)>1e-11).sum(axis=0)


def simultaneous(cases,out,table,supplement):
    results, maxima = [],[]
    need(len(cases)==(16 if supplement else 26),"Family count")
    for width,seed in ((28,151231),(56,151232)):
        stats=[]
        if supplement:
            earlier=[float(r["z"])for r in rows(supplement/"sim_max.csv") if int(r["width"])==width]
            need(len(earlier)==N,"Simulated maxima")
            prev=np.array(earlier)
        else:
            prev=np.zeros(N)
        all_public=np.zeros(N)
        for meta,days,groups,valid,loss in cases:
            loc=meta["task"]
            pos,draws,size,orb=grouping(days,groups,valid,width,loc,seed)
            mu,boot,omit,hits=moments(pos,draws,size,orb,loss)
            for col,label in enumerate(LABELS):
                std=float(boot[:,col].std(ddof=1))
                enabled=hits[col]>=2 and std>1e-12
                if enabled:
                    vec=np.abs((boot[:,col]-mu[col])/std)
                    side=prev if loc in SIM else all_public
                    np.maximum(side,vec,out=side)
                stats.append(dict(meta,width=width,metric=label,estimate=mu[col],units=size,
                                  active=int(hits[col]),sd=std,omit_min=omit[:,col].min(),omit_max=omit[:,col].max(),
                                  supported=int(enabled)))
        prev=prev.round(10)
        all_public=all_public.round(10)
        joint=np.maximum(prev,all_public)
        critical=float(np.quantile(joint,.95,method="higher"))
        for i,v in enumerate(prev):
            maxima.append(dict(width=width,draw=i,z=format(v,".10f")))
        for v in stats:
            v["critical"]=critical
            if v["supported"]:
                v["low"]=v["estimate"]-critical*v["sd"]
                v["high"]=v["estimate"]+critical*v["sd"]
            results.append(v)
    table(out/"sim_max.csv",maxima)
    table(out/"bands.csv",results)
