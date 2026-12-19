"""Paired evaluation of scheduled forecasts. Only NumPy is required."""
import csv
from pathlib import Path
from types import SimpleNamespace
import numpy as np

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read_csv(path):
    with Path(path).open(encoding="utf-8-sig",newline="") as f:
        return list(csv.DictReader(f,strict=True))

def save(path, rows):
    require(len(rows)>0,"No rows to write")
    with Path(path).open("w",encoding="utf8",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)

def rank_metrics(y,p):
    """AP as sum of precision times recall increments. Pool equal scores."""
    if y.min()==y.max():
        return dict(ap=None,roc_auc=None,pr_trapezoid=None)
    ix=np.argsort(-p)
    start=np.r_[0,1+np.flatnonzero(np.diff(p[ix]))]
    hit=np.add.reduceat(y[ix],start)
    count=np.diff(np.r_[start,len(y)])
    tp=hit.cumsum(); total=count.cumsum()
    precision=tp/total
    recall_step=hit/tp[-1]
    auc=np.sum((tp-.5*hit)*(count-hit))/(tp[-1]*(len(y)-tp[-1]))
    return dict(ap=float(precision@recall_step),roc_auc=float(auc),
                pr_trapezoid=float(.5*(precision+np.r_[1.,precision[:-1]])@recall_step))

def binary(y,p,rate):
    y=np.asarray(y,float); p=np.asarray(p,float)
    a=p>=rate
    tp=int(y[a].sum()); fp=int(a.sum()-tp)
    fn=int(y.sum()-tp); tn=len(y)-tp-fp-fn
    b=float(np.mean((y-p)**2));clim=float(np.mean((y-rate)**2))
    h=(tp+fn)*(fn+tn)+(tp+fp)*(fp+tn)
    return dict(n=len(y),positives=tp+fn,rate=float(y.mean()),training_rate=rate,
                mean_probability=float(p.mean()),brier=b,climate_brier=clim,
                bss=1-b/clim if clim else None,**rank_metrics(y,p),
                tss=tp/(tp+fn)-fp/(fp+tn) if (tp+fn)*(fp+tn) else None,
                hss=2*(tp*tn-fp*fn)/h if h else None,
                hits=tp,misses=fn,false_alarms=fp,correct_negatives=tn)

def gain_interval(g,d,sensitivity=False):
    x=d-d.mean()
    a,b=np.quantile(x,[.025,.975])
    p=min(1.,2*(1+min((x<=g).sum(),(x>=g).sum()))/(1+len(d)))
    ans=dict(gain=float(g),lo=float(g-b),hi=float(g-a),p=float(p))
    if sensitivity:
        def shift(z,l,u):
            z=np.sort(z)
            shifts=np.nextafter(u-z[::-1],np.inf)
            shifts=shifts[shifts>=0]
            counts=np.searchsorted(z,l-shifts)+len(z)-np.searchsorted(z,u-shifts,side="right")
            return float(shifts[np.flatnonzero(counts>=.8*len(z))[0]])
        if a<0<b:
            ans.update(mde80_gain=shift(x,a,b),mde80_loss=shift(-x,-b,-a))
        else:
            ans.update(mde80_gain=None,mde80_loss=None)
    return ans

def block_scores(days,loss,span,seed,n=20000,orbits=None):
    if orbits is None:
        day=np.asarray(days,dtype="U10").astype("datetime64[D]")
        year=day.astype("datetime64[Y]")
        key=year.astype(int)*400+(day-year.astype("datetime64[D]")).astype(int)//span
    else:
        key=orbits
        year=np.zeros(len(days),int)
    _,idx,group=np.unique(key,return_index=True,return_inverse=True)
    group=group.ravel()
    size=np.bincount(group); z=np.stack([np.bincount(group,weights=x) for x in loss.T],axis=1)
    if orbits is not None:
        z/=size[:,None];size=np.ones(len(z))
    rng=seed if isinstance(seed,np.random.Generator) else np.random.default_rng(seed)
    w=np.ones((n+1,len(size)))
    for yr in np.unique(year[idx]):
        g=np.flatnonzero(year[idx]==yr)
        w[1:,g]=rng.multinomial(len(g),np.full(len(g),1/len(g)),size=n)
    return len(size),(w@z)/(w@size)[:,None]

def join_leads(issue,target,lead,values):
    """Keep only targets with both leads. Return indices in 24,48 order."""
    keys={(u,int(h)):i for i,(u,h) in enumerate(zip(target,lead))}
    require(len(keys)==len(target) and set(map(int,lead))=={24,48},"Invalid lead keys")
    tt=sorted({u for u,h in keys if (u,24) in keys and (u,48) in keys})
    ix=np.array([[keys[u,h] for u in tt] for h in (24,48)])
    require(len(tt)>0,"No paired leads")
    hours=np.asarray(target,dtype="U13").astype("datetime64[h]")-np.asarray(issue,dtype="U13").astype("datetime64[h]")
    require(np.all(hours.astype(int)==lead),"Unexpected forecast lead")
    return np.array(tt),ix,np.asarray(values)[ix]

def cuts(y,prob,percent=5):
    """Largest common validation rank within the union-of-negatives cap."""
    score=prob[:,y==0]
    n=score.shape[1]; cap=n*percent//100
    order=np.sort(score,axis=1)[:,::-1]
    lo,hi=0,n
    while lo+1<hi:
        mid=(lo+hi)//2
        if np.any(score>order[:,mid,None],axis=0).sum()<=cap:
            lo=mid
        else:
            hi=mid
    q=order[:,lo]
    used=int((score>q[:,None]).any(0).sum())
    require(used<=cap,"Joint cap exceeded")
    return q,dict(negative=n,cap=cap,used=used,q24=float(q[0]),q48=float(q[1]))

def detect(target,y,flags,quiet=3,first=False):
    """Target-aligned alerts with a minimum 12 hours before event onset."""
    times=np.asarray(target,dtype="U13").astype("datetime64[h]")
    require(np.all(np.diff(times).astype(int)==3),"Nonconsecutive warning grid")
    pad=quiet//3-1
    pos=np.flatnonzero(y)
    events=[g for g in np.split(pos,np.flatnonzero(np.diff(pos)>pad+1)+1)
            if len(g) and g[0]>pad and g[-1]<len(y)-1-pad]
    hours=np.zeros(len(y),int)
    for g in events:
        use=g[:1] if first else g
        ahead=np.array([24,48])[:,None]-3*(use-g[0])[None,:]
        hours[g[0]]=np.where(flags[:,use] & (ahead>=12),ahead,0).max()
    false=3*(flags.any(0)&(y==0)).astype(int)
    return SimpleNamespace(hours=hours,false=false,hit=(hours>0).astype(int),
                           onset=np.array([e[0] for e in events],int))

def change(ref,new):
    both=(ref.hit*new.hit)>0;dh=new.hit-ref.hit;df=new.false-ref.false
    dl=new.hours-ref.hours
    return dict(events=len(ref.onset),ref_hits=int(ref.hit.sum()),hits=int(new.hit.sum()),
        added=int((dh>0).sum()),lost=int((dh<0).sum()),shared=int(both.sum()),
        earlier=int((both&(dl>0)).sum()),later=int((both&(dl<0)).sum()),
        net_hits=int(dh.sum()),lead_hours_change=int(dl.sum()),
        ref_false_h=int(ref.false.sum()),false_h=int(new.false.sum()),
        saved_h=int(-df.sum()),u48_change=int(48*dh.sum()-df.sum()))

def day_boot(target,n=3000,seed=20261219):
    """Paired circular 27-day resampling of daily contributions within one period."""
    days,ix=np.unique(np.asarray(target,dtype="U10"),return_inverse=True)
    k=len(days);rng=np.random.default_rng(seed)
    a=(rng.integers(k,size=(n,(k+26)//27))[:,:,None]+np.arange(27))%k
    w=np.stack([np.bincount(row,minlength=k) for row in a.reshape(n,-1)[:,:k]])
    def replay(diff):
        daily=np.zeros((k,diff.shape[1]))
        np.add.at(daily,ix,diff)
        return w@daily
    return replay

def uncertainty(ref,new,boot):
    dh=new.hit-ref.hit
    saving=ref.false-new.false
    return boot(np.stack([dh,saving,48*dh+saving,new.hours-ref.hours],axis=1))

def limits(x):
    a,b=np.quantile(x,[.025,.975],axis=0)
    return {k+suffix:float(v) for k,l,h in zip(
        ["net_hits","saved_h","u48_change","lead_hours_change"],a,b)
        for suffix,v in [("_lo",l),("_hi",h)]}
