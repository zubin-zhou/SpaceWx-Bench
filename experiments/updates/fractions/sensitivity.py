"""Final stress tests. No new data and no search over models or outcomes."""
from collections import defaultdict
from datetime import date
from fractions import Fraction
from pathlib import Path
import argparse
import sys
import numpy as np
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parent))
from issue import HERE, get, save, rows, sha, need
from amplitude import checkpoint
from expand import audit
from score import (TRANSFER,verification,table,primary,breakup,mean_orbit,summarize,squared,bound)
from family import original, add
from physical import wind, attribution
from radio import detail
from profiles import flat
from uncertainty import process
from thresholds import action_envelope, shared_gain


def extra(cases,meta,days,g,ok,loss,names):
    need(loss.shape==(sum(ok),len(names)) and np.isfinite(loss).all(),"Final positions")
    cases.append((dict(meta,family="stress"),days,g,ok,loss,names))


def region(result):
    v=result["movement"]
    if not v:
        return dict(interior="none",both="none")
    right=min(1.,1+result["gain_low"]/v)
    left=max(0.,result["gain_high"]/v)
    return dict(interior="yes" if right>1e-12 else "none",
                both="yes" if right-left>1e-12 else "none",
                lower_both=left if right-left>1e-12 else None,
                upper=right if right>1e-12 else None)


def unrestricted(label,a,b,y,g,result):
    mask=np.isnan(y[:,0])
    for labelset in (["real","125-1000"] if label["task"]in TRANSFER else ["nonnegative"]):
        lows,highs=(-np.inf,np.inf) if labelset=="real" else ((125,1000)if labelset=="125-1000" else (0,np.inf))
        up=b>=a
        z=dict(label,support=labelset,scheduled=len(y),free=int(sum(mask)),affected=int(sum(mask & (a[:,0]!=b[:,0]))))
        for suffix,extreme in (("low",np.where(up,lows,highs)),("high",np.where(up,highs,lows))):
            # Clipping to the segment does not change any signed MAE differences.
            t=np.where(mask[:,None],extreme,y)
            t=np.minimum(np.maximum(t,np.minimum(a,b)),np.maximum(a,b))
            losses=np.column_stack([np.abs(w-t)[:,0]for w in (a,(a+b)/2,b)])
            if label["task"]in TRANSFER:
                losses=mean_orbit(losses,g)
            x,m,v=losses.mean(axis=0)
            z["gain_"+suffix]=x-v
            z["half_"+suffix]=x-m
            z["finish_"+suffix]=m-v
        for k in ("gain","half","finish"):
            need(z[k+"_low"]<=z[k+"_high"]+1e-10, "Absolute bounds")
        result["absolute"].append(z)


def wind_control(seq,hybrid,sim,cases,result):
    meta=dict(task="Wind",period="all",part="complete")
    key=lambda r:r["target"][:10]
    matched={}
    for h in (24,48,72):
        s=sorted([r for r in seq if r["lead"]==str(h)],key=key)
        dates=[key(r)for r in s]
        days=np.array(list(map(date.fromisoformat,dates)))
        g=np.array([r["fold"] for r in s])
        good=np.array([r["complete"]=="1"for r in s])
        y=np.array([[float(sim["Wind",d]or"nan")]for d in dates])
        valid=good & np.isfinite(y[:,0])
        p={k:np.array([[float(r[k])] for r in s])for k in ("b","mag","plasma","all")}
        if h==24:
            dates24,d24,g24,valid24=dates,days,g,valid
        for l,r in (("b","all"),("mag","all"),("b","mag"),("plasma","all")):
            a,b=p[l],p[r]
            tag=dict(meta,comparison=f"{l}_to_{r}_{h}")
            for part,mask in (("complete",good),("calendar",np.ones(len(good),bool)),("gappy",~good)):
                q=dict(tag,part=part)
                unrestricted(q,a[mask],b[mask],y[mask],g[mask],result)
                result["control"].append(summarize(q,a,b,y,g,mask))
            values=(a-y)**2-(b-y)**2
            if l=="b" and r=="all":
                extra(cases,tag,days,g,valid,values[valid],["mse_gain"])
            if l=="mag" and r=="all":
                loss=values[:,0]
                matched[h]={d:v for d,v,j in zip(dates,loss,good) if j}
                if h!=24:
                    continue
                years=np.array([q.year for q in days])
                keep=valid.copy()
                for name,score in (("largest_prediction_change",abs(b-a)[:,0]),
                                   ("largest_loss_change",abs(loss)),("largest_field",y[:,0])):
                    index=int(np.argmax(np.where(valid,score,-np.inf)))
                    k=keep.copy()
                    k[index]=False
                    result["tail"].append(dict(tag,check=name,verified=int(sum(k)),mse_gain=loss[k].mean(),
                          mae_gain=np.mean(abs(a[k]-y[k])-abs(b[k]-y[k]))))
                for yr in sorted(set(years)):
                    for rev in (False,True):
                        k=valid & ((years!=yr)if rev else (years==yr))
                        result["tail"].append(dict(tag,check=("omit_"if rev else "only_")+str(yr),verified=int(sum(k)),
                              mse_gain=loss[k].mean(),contribution=loss[k].sum()/sum(valid),
                              mae_gain=np.mean(abs(a[k]-y[k])-abs(b[k]-y[k]))))
    both=sorted(set(matched[24])&set(matched[72]))
    need(both==[key(r)for r in hybrid], "Unexpected targets")
    common=valid24 & np.isin(dates24,both)
    gain=np.array([[matched[h][day]for h in (24,72)]for day,ok in zip(dates24,common)if ok])
    extra(cases,dict(meta,comparison="matched_plasma"),d24,g24,common,
          np.column_stack((gain,gain[:,0]-gain[:,1])),["24","72","24_minus_72"])


def phase_control(meta,data,b,y,days,g,shapes,coef,est,result,cases):
    latest=np.array([v["new"].startswith("P1/")for v in data])
    all_dates=np.ones(len(y),bool)
    primary_clock=meta["comparison"]=="P1"
    m=flat(b,"mean")
    if primary_clock:
        c=(b-m)
        full=np.mean((m-y)**2-(b-y)**2,axis=1)
        absolute=np.mean(abs(m-y)-abs(b-y),axis=1)
        align=2*np.mean(c*(y-y.mean(axis=1,keepdims=True)),axis=1)
        add(cases,dict(meta,part="vs_flat"),days,g,all_dates,np.column_stack((full,absolute,align)),
            ["mse_gain","mae_gain","alignment"])
        if days[0].year>=2023:
            predicted=[]
            for q in data:
                r=shapes[q["date"]]
                need(r["issue"]==q["issue"], "Amplitude timing")
                predicted.append([float(Fraction(x))for x in r["forecast"].split()])
            p=np.array(predicted)
            need(np.max(abs(p-(m+coef*c)))<1e-12,"Amplitude restoration")
            label=dict(meta,part="old_amplitude")
            extra(cases,label,days,g,all_dates,np.mean((m-y)**2-(p-y)**2,axis=1,keepdims=True),["mse_gain"])
            for scope,s in (("calendar",all_dates),("latest",latest)):
                for other,path in (("flat",m),("full",b)):
                    result["transport"].append(summarize(dict(label,scope=scope,reference=other,beta=coef),
                                                     path,p,y,g,s))
        for part,a,z,h in (("vs_flat",m,b,y),):
            s=summarize(meta,a,z,h,g,all_dates)
            result["fractions"].append(dict(meta,part=part,version="gfz",scheduled=len(y),
                gain_low=s["gain"],gain_high=s["gain"],movement=s["movement"],
                **region(dict(gain_low=s["gain"],gain_high=s["gain"],movement=s["movement"]))))
    warnings=b>=5-1e-12
    for version,truth in (("gfz",y),("estimated",est)):
        if truth is None:
            continue
        events=truth>=5-1e-12
        hits=np.column_stack([(np.roll(warnings,j,axis=1)&events).sum(axis=1) for j in range(8)])
        expected=warnings.sum(axis=1)*events.sum(axis=1)/8
        need(np.array_equal(hits.mean(axis=1),expected), "Equal warnings")
        if primary_clock and version=="gfz":
            extra(cases,dict(meta,part="storm_phase"),days,g,all_dates,
                  (hits[:,0]-expected)[:,None],["hits_per_day"])
        for scope,k in (("calendar",all_dates),("latest",latest)):
            for j in range(8):
                result["phase_warnings"].append(dict(meta,scope=scope,verifier=version,shift=j,
                     days=int(sum(k)),warnings=int(warnings[k].sum()),events=int(events[k].sum()),
                     hits=int(hits[k,j].sum()),false_alarms=int(warnings[k].sum()-hits[k,j].sum()),
                     expected_hits=expected[k].sum(),excess=hits[k,j].sum()-expected[k].sum(),
                     day_hits=int(sum(np.any(warnings[k],axis=1)&np.any(events[k],axis=1)))))

def run(main,ledger,mid,initial,second,amp,out,registered=None,full=None,refit=None,supplement=None):
    checkpoint()
    audit(ledger,mid,refit,initial)
    reference=get(second/"follow.json")
    for name,digest in reference["files"].items():
        need(sha(second/name)==digest,"Second pass modified")
    if registered:
        need(sha(second/"follow.json")==get(HERE/"second.json")["inputs"]["runs/run2b/follow.json"],
             "Second-pass reference")
    rec=get(amp/"amplitude.json")
    need(sha(amp/"shape.csv")==rec["shape"]=="b6c3a5e4d495d7c268660ccf34d12df014c4cfac0a56557661ff578fcc79140e" and
         sha(HERE/"amplitude.py")==rec["source"],"Changed amplitude")
    coef=float(Fraction(rec["beta"]))
    shapes={v["date"]:v for v in rows(amp/"shape.csv")}
    sim,kp,est,x=verification(main,registered,full)
    detail(main,x)
    out.mkdir(parents=True)
    cases=[]
    result=defaultdict(list)
    if registered:
        seq=list(rows(refit/"nested.csv"))
        hybrid=list(rows(refit/"hybrid.csv"))
        wind(seq,hybrid,sim,defaultdict(list),cases)
        wind_control(seq,hybrid,sim,cases,result)
    panels=defaultdict(list)
    curves=defaultdict(dict)
    product=defaultdict(dict)
    for file in ([ledger/"sim.csv"] if registered else [])+[ledger/"reports.csv",mid/"midnight.csv"]:
        for q in rows(file):
            k,n=q["task"],q["comparison"]
            if k=="X" and n not in ("48_24","PRE_TDF.48_24.cap","DSF_TDF.48_24.cap"):
                continue
            period=q["group"]if k in ("Kp","X")else "all"
            panels[k,n,period].append(q)
    for (k,n,period),data in sorted(panels.items()):
        meta=dict(task=k,comparison=n,period=period)
        d=[v["date"]for v in data]
        need(d==sorted(set(d)), "Day mismatch")
        days=np.array(list(map(date.fromisoformat,d)))
        g=np.array([v["group"]for v in data])
        def field(key):
            return np.array([[float(t)for t in r[key].split()]for r in data])/{"Kp":3,"X":100}.get(k,1)
        a,b=field("baseline"),field("offered")
        if k=="Kp":
            y=np.array([kp[v]for v in d])/3
        elif k=="X":
            y=np.array([[x[v]["flux"]]for v in d],float)
        else:
            y=np.array([[float(sim[k,v]or"nan")]for v in d])
        for part,(l,r,t)in (breakup(a,b,y)if k=="Kp"else {"total":(a,b,y)}).items():
            label=dict(meta,part=part)
            if primary(k,n,part):
                original(cases,label,days,g,l,r,t)
        if k=="Kp" and (n.startswith("P1")or n.endswith("_printed")):
            alt=np.array([est[q]for q in d])/3 if d[0]in est else None
            phase_control(meta,data,b,y,days,g,shapes,coef,alt,result,cases)
        if k=="X" and "."in n:
            if n.startswith("PRE_TDF."):
                original(cases,dict(meta,part="total"),days,g,a,b,y,False)
            action_envelope(meta,a,b,y,d,x,g,result,region)
            product[period][n.split(".")[0]]=(a,b,y,days,g,
                           {key:np.array([x[q][key]for q in d])for key in ("wide","disputed")})
        if k in (*TRANSFER,"Wind"):
            unrestricted(dict(meta,part="total"),a,b,y,g,result)
            ok=np.isfinite(y[:,0])
            if n in ("strict_base_72_24","strict_current_72_24","read"):
                loss=(abs(a-y)-abs(b-y))[ok]
                extra(cases,dict(meta,part="total"),days,g,ok,loss,["mae_gain"])
            if k in TRANSFER:
                if n in ("both","read","map","read_last","map_last"):
                    curves[k][n]=(a,b,y,days,g)
                for label,support in (("standard",(125,1000)),("wide",(0,1500))):
                    z=bound(dict(meta,version=label),a,b,y,~ok,g,support)
                    result["fractions"].append(dict(z,part="total",**region(z)))
    for loc,data in sorted(curves.items()):
        attribution(loc,data,defaultdict(list),cases)
    shared_gain(product,cases,result)
    process(cases,out,second,supplement)
    for name,seq in sorted(result.items()):
        table(out/(name+".csv"),seq)
    save(out/"final.json",dict(files={f.name:sha(f)for f in sorted(out.glob("*.csv"))},
                               amplitude=sha(amp/"amplitude.json"),parent=sha(second/"follow.json")))
    print(len(result)+3,"tables",sha(out/"final.json"))


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for name in ("main","ledger","mid","initial","second","amp","out"):
        ap.add_argument(name,type=Path)
    for name in ("refit","registered","full","supplement"):
        ap.add_argument("--"+name,type=Path)
    p=ap.parse_args()
    need(bool(p.registered)==bool(p.full)==bool(p.refit)!=bool(p.supplement),"Run either public or private")
    with threadpool_limits(limits=1):
        run(**vars(p))
