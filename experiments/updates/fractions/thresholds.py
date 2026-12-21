"""Exact cost-loss diagrams on a half-percent grid of forecasts, for all real costs."""
from fractions import Fraction as F
import numpy as np
from issue import need
from score import bound



def positive(u,v):
    """Length within a unit segment where the line from u to v is positive."""
    u,v=sorted((int(u),int(v)))
    if v<=0:
        return F(0)
    if u>=0:
        return F(1)
    return F(v,v-u)


def diagram(p,q,y):
    # On (i/200,(i+1)/200] the warnings are fixed. The gain is (A_new-A_old)*(y-c).
    def right(v,weights):
        out=np.bincount(v,weights=weights,minlength=201).astype(np.int64)
        return np.cumsum(out[::-1])[::-1][1:]
    count=right(q,None)-right(p,None)
    hit=right(q,y)-right(p,y)
    start=200*hit-np.arange(200)*count
    end=start-count
    total=F(int((start+end).sum()),200*200*2*len(y))
    score=F(int(((p-200*y)**2-(q-200*y)**2).sum()),200*200*len(y))
    need(2*total==score, "Integrated Brier gain")
    return start,end,score


def action_envelope(meta,a,b,y,days,info,g,results,describe):
    a,b=[np.rint(x[:,0]*200).astype(np.int64)for x in (a,b)]
    y=y[:,0].astype(np.int64)
    need(np.all(a%2==0) and np.all(b%2==0),"Integer percentages")
    for pair,p,q in (("full",a,b),("half",a,(a+b)//2),("finish",(a+b)//2,b)):
        nominal=diagram(p,q,y)
        for v in ("disputed","wide"):
            unknown=np.array([info[d][v]for d in days])
            low=np.where(unknown & (b!=a),(b<a).astype(int),y)
            high=np.where(unknown & (b!=a),(b>a).astype(int),y)
            lower=diagram(p,q,low)
            upper=diagram(p,q,high)
            data=lower,nominal,upper
            for j in range(2):
                need(np.all(lower[j]<=nominal[j]) and np.all(nominal[j]<=upper[j]),"Curve order")
            tag=dict(meta,version=v,step=pair)
            if pair=="full":
                z=bound(tag,a[:,None]/200,b[:,None]/200,y[:,None],unknown,g,(0,1))
                need(abs(z["gain_low"]-float(lower[2]))<1e-12 and abs(z["gain_high"]-float(upper[2]))<1e-12,
                     "Full Brier range")
                results["fractions"].append(dict(z,part="total",**describe(z)))
            measures={}
            for label,(u,t,score)in zip(("low","nominal","high"),data):
                win=sum(positive(k,l)for k,l in zip(u,t))/200
                loss=sum(positive(-k,-l)for k,l in zip(u,t))/200
                need(1-win-loss==F(int(((u==0)&(t==0)).sum()),200),"Cost measure")
                measures[label+"_gain"]=float(score)
                measures[label+"_better"]=float(win)
                measures[label+"_worse"]=float(loss)
            results["utility"].append(dict(tag,days=len(y),events=int(sum(y)),**measures))
            for i in range(200):
                z=dict(tag,left=i,right=i+1,denom=200*len(y))
                for label,(u,t,score)in zip(("low","nominal","high"),data):
                    z[label+"_left"]=int(u[i])
                    z[label+"_right"]=int(t[i])
                results["utility_curve"].append(z)


def shared_gain(pool,cases,results):
    for period in sorted(pool):
        new,old=pool[period]["PRE_TDF"],pool[period]["DSF_TDF"]
        a,b,y,d,g,u=new
        c,e,z,t,h,w=old
        need(np.array_equal(d,t) and np.array_equal(y,z) and np.array_equal(g,h),"No common verification")
        diff=lambda x:((a-x)**2-(b-x)**2)-((c-x)**2-(e-x)**2)
        label=dict(task="X",comparison="PRE_minus_DSF",period=period,part="shared")
        mask=np.ones(len(y),bool)
        cases.append((dict(label,family="stress"),d,g,mask,diff(y),["brier_gain_difference"]))
        for version in ("disputed","wide"):
            free=u[version]
            need(np.array_equal(free,w[version]),"Uncertainty mismatch")
            A=bound(label,a,b,y,free,g,(0,1))
            B=bound(label,c,e,y,free,g,(0,1))
            left=A["gain_low"]-B["gain_high"]
            right=A["gain_high"]-B["gain_low"]
            slope=2*((b-a)-(e-c))
            low=diff(np.where(free[:,None],slope<0,y)).mean()
            high=diff(np.where(free[:,None],slope>0,y)).mean()
            need(left-1e-12<=low<=high+1e-12<=right+2e-12 and
                 abs(high-low-abs(slope[free]).sum()/len(free))<1e-12,"Shared width")
            results["shared"].append(dict(label,version=version,days=len(free),free=int(sum(free)),
                 affected=int(sum(free & (abs(slope[:,0])>1e-12))),nominal=diff(y).mean(),low=low,high=high,
                 separate_low=left,separate_high=right))
