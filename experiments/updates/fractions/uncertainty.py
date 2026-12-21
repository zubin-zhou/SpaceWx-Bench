"""Independent paired block draw calculation for the final sensitivity family."""
from datetime import date
import numpy as np
from issue import rows,need
from score import table


def key(row):
    return tuple(str(row[k])for k in ("task","period","comparison","part","width","metric"))


def draw_means(days,g,valid,loss,loc,width,seed):
    n=10000
    orb=loc in {"solo","psp"}
    if orb:
        levels=sorted(set(g[valid]))
        pos=[levels.index(k)for k in g[valid]]
        samples=np.random.default_rng([seed,100 if loc=="psp" else 200]).integers(len(levels),size=(n,len(levels)))
    else:
        label=[(q.year,(q-date(q.year,1,1)).days//width) for q in days]
        levels=sorted(set(label))
        pos=[levels.index(v)for v,ok in zip(label,valid)if ok]
        batches=[]
        for year in sorted(set(x for x,_ in levels)):
            idx=[j for j,v in enumerate(levels)if v[0]==year]
            uniforms=np.random.default_rng([seed,year]).uniform(0.,1.,(n,len(idx)))
            batches.append(np.array(idx)[np.floor(uniforms*len(idx)).astype(int)])
        samples=np.concatenate(batches,axis=1)
    k=len(levels)
    sums=np.zeros((k,loss.shape[1]),dtype=np.float64)
    np.add.at(sums,pos,loss)
    size=np.bincount(pos,minlength=k)
    if orb:
        sums=sums/size[:,None]
        size=np.ones(k)
    need(min(size.sum()-size)>0,"Insufficient units")
    mu=sums.sum(axis=0)/size.sum()
    removed=(sums.sum(axis=0)-sums)/(size.sum()-size[:,None])
    active=(abs(sums)>1e-11).sum(axis=0)
    # Explicitly gather the sampled blocks. No use of the first two implementations' count matrices.
    num=sums[samples].sum(axis=1)
    den=size[samples].sum(axis=1)
    need(np.all(den>0),"Empty draw")
    return mu,num/den[:,None],removed,active


def process(cases,out,prior,supplement):
    history={key(r):r for r in rows(prior/"extended.csv")}
    results,stored,omit=[],[],[]
    total=sum(len(z[-1])for z in cases)
    need(total==(102 if supplement else 174),"Final family size")
    for width,seed in ((28,151231),(56,151232)):
        if supplement:
            base=[q for q in rows(supplement/"stress_max.csv") if int(q["width"])==width]
            need([int(q["draw"])for q in base]==list(range(10000)),"Resampling order")
            private=np.array([float(v["z"])for v in base])
        else:
            private=np.zeros(10000)
        public=np.zeros(10000)
        z=[]
        for meta,days,g,mask,loss,labels in cases:
            loc=meta["task"]
            mu,boots,without,hits=draw_means(days,g,mask,loss,loc,width,seed)
            sd=boots.std(axis=0,ddof=1)
            for j,name in enumerate(labels):
                ok=hits[j]>=2 and sd[j]>1e-12
                item=dict(meta,width=width,metric=name,scheduled=len(days),verified=len(loss),
                          units=len(without),active=int(hits[j]),supported=int(ok),estimate=mu[j],
                          sd=sd[j],omit_min=without[:,j].min(),omit_max=without[:,j].max())
                if key(item) in history:
                    old=history[key(item)]
                    need(all(np.isclose(float(old[c]),float(item[c]),atol=1e-8,rtol=1e-8)
                             for c in ("scheduled","verified","units","active","supported","sd","estimate",
                                       "omit_min","omit_max")), "Draw replay mismatch")
                else:
                    need(meta["family"]=="stress","Unmatched earlier result")
                if ok:
                    dest=public if loc in {"Kp","X"} else private
                    np.maximum(dest,abs(boots[:,j]-mu[j])/sd[j],out=dest)
                z.append(item)
            if width!=28 or meta["family"]!="stress":
                continue
            by_orbit=loc in ("psp","solo")
            groups=g[mask] if by_orbit else np.array([v.year for v in days[mask]])
            for level in sorted(set(groups)) if len(set(groups))>=2 else []:
                if by_orbit:
                    val=np.mean([loss[groups==v].mean(axis=0)for v in sorted(set(groups)) if v!=level],axis=0)
                else:
                    val=loss[groups!=level].mean(axis=0)
                for label,v in zip(labels,val):
                    omit.append(dict(meta,metric=label,unit=level,estimate=v))
        a=private.round(10)
        b=public.round(10)
        critical=np.sort(np.maximum(a,b))[9500]
        for j,v in enumerate(a):
            stored.append(dict(width=width,draw=j,z=format(v,".10f")))
        for d in z:
            d["critical"]=critical
            if key(d) in history:
                need(critical>=float(history[key(d)]["critical"])-1e-8,"Lost columns")
            if d["supported"]:
                d["low"]=d["estimate"]-critical*d["sd"]
                d["high"]=d["estimate"]+critical*d["sd"]
            results.append(d)
    keys=set(map(key,results))
    need(set(history)<=keys and len(keys)==2*total,"Final positions")
    table(out/"stress_bands.csv",results)
    table(out/"stress_max.csv",stored)
    table(out/"stress_omit.csv",omit)
