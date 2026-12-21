"""Diagnostics for the issued eight-bin Kp forecast. All forecasts remain on their UTC day."""
from collections import Counter
from datetime import date
import numpy as np
from issue import need, PERIODS
from family import add
from score import summarize, phase

AP = np.array([0,2,3,4,5,6,7,9,12,15,18,22,27,32,39,48,56,67,80,94,111,132,154,179,207,236,300,400])


def flat(path,version):
    m=path.mean(axis=1,keepdims=True)
    if version=="integer_thirds":
        m=np.floor(m*3+.5+1e-10)/3
    elif version=="median":
        m=np.median(path,axis=1,keepdims=True)
    elif version=="ap_inverse":
        values=AP[np.rint(3*path).astype(int)].mean(axis=1,keepdims=True)
        m=np.argmin(abs(values-AP),axis=1).reshape(-1,1)/3
    elif version=="Kp2":
        m=np.full_like(m,2.)
    else:
        need(version=="mean","Unknown flat treatment")
    return np.broadcast_to(m,path.shape)


def association(path,y,days,meta):
    """Project the alignment onto recurring 3-hour patterns. Cross-products use verification."""
    c=path-path.mean(axis=1,keepdims=True)
    obs=y-y.mean(axis=1,keepdims=True)
    power=(c*c).mean()
    align=2*np.mean(c*obs)
    out=dict(meta,days=len(path),power=power,alignment=align,
             full_gain=align-power,half_gain=.5*align-.25*power,finish_gain=.5*align-.75*power)
    for name,labels in (("all",np.zeros(len(days))),("month",np.array([d.month for d in days])),
                        ("year_month",np.array([d.year*100+d.month for d in days]))):
        cross=within=leave=0.
        n=0
        for group in sorted(set(labels)):
            mask=labels==group
            a,b=c[mask],obs[mask]
            am,bm=a.mean(axis=0),b.mean(axis=0)
            cross+=len(a)*2*np.mean(am*bm)
            within+=len(a)*2*np.mean((a-am)*(b-bm))
            if len(a)>1:
                other=(a.sum(axis=0)-a)/(len(a)-1)
                leave+=len(a)*2*np.mean((a-other)*b)
                n+=len(a)
        need(abs((cross+within)/len(path)-align)<1e-10, "Recurring projection")
        out[name+"_recurring"]=cross/len(path)
        out[name+"_specific"]=within/len(path)
        out[name+"_loo_days"]=n
        out[name+"_leave_gain"]=leave/n if n else None
    return out


def counts(label,method,forecast,y):
    result=[]
    for unit in ("slot","day"):
        def exceed(x):
            bit=x>=5.-1e-10
            return bit.ravel() if unit=="slot" else bit.any(axis=1)
        a,b=exceed(forecast),exceed(y)
        result.append(dict(label,method=method,unit=unit,observations=len(b),events=int(b.sum()),
                      warnings=int(a.sum()),hits=int(sum(a & b)),misses=int(sum(~a & b)),
                      false_alarms=int(sum(a & ~b)),correct_negatives=int(sum(~a & ~b))))
    return result


def profiles(meta,data,path,y,est,days,groups,cases,results):
    comp=meta["comparison"]
    final=np.array([q["new"].startswith("P1/")for q in data])
    available=np.array([q["old"]!="-" or q["new"]!="-"for q in data])
    issued=np.array([q["new"] if q["new"]!="-" else q["old"]for q in data])
    files=[r.split("/",2)[2]for r in issued if r!="-"]
    multiplicity=Counter(files)
    results["kp_files"].append(dict(meta,calendar=len(y),delivered=int(sum(available)),latest=int(sum(final)),
            files=len(multiplicity),shared=sum(q>1 for q in multiplicity.values()),
            max_days=max(multiplicity.values(),default=0)))
    all_dates=np.ones(len(y),bool)
    years=np.array([d.year for d in days])
    trim=days>=date(PERIODS[meta["period"]][0],1,4)
    if comp=="P1":
        v=flat(path,"mean")
        base=np.mean((v-y)**2-(path-y)**2,axis=1)
        mae=np.mean(abs(v-y)-abs(path-y),axis=1)
        align=2*np.mean((path-v)*(y-y.mean(axis=1,keepdims=True)),axis=1)
        need(np.allclose(base,align-((path-v)**2).mean(axis=1)), "Amplitude identity")
        add(cases,dict(meta,part="vs_flat"),days,groups,all_dates,np.column_stack((base,mae,align)),
            ["mse_gain","mae_gain","alignment"])
    choices=[("gfz",y)]
    if est is not None:
        choices.append(("estimated",est))
    for variant,truth in choices:
        storm=np.any(truth>=5-1e-10,axis=1)
        masks=[("calendar",all_dates),("latest",final),("available",available),("trim",trim),
               ("storm",storm),("quiet",~storm),("latest_storm",storm & final),("latest_quiet",~storm & final)]
        if len(set(years))>1:
            masks.extend(("omit_"+str(year),years!=year)for year in sorted(set(years)))
        for scope,mask in masks:
            tag=dict(meta,verifier=variant,scope=scope)
            if not mask.any():
                results["profiles"].append(dict(tag,comparator="mean",scheduled=0,verified=0))
                continue
            y0,z,t=truth[mask],path[mask],days[mask]
            a=flat(z,"mean")
            results["alignment"].append(association(z,y0,t,tag))
            if scope in ("calendar","latest"):
                results["phase_check"].extend(phase(tag,a,z,y0))
                for method in ("issued","mean","integer_thirds","median","ap_inverse","Kp2"):
                    q=z if method=="issued" else flat(z,method)
                    results["kp_events"].extend(counts(tag,method,q,y0))
            controls=["mean"]
            if scope in ("calendar","latest","storm","quiet"):
                controls.extend(["integer_thirds","median","ap_inverse","Kp2"])
            for ctrl in controls:
                r=summarize(dict(tag,comparator=ctrl),flat(z,ctrl),z,y0,groups[mask],all_dates[mask])
                if ctrl=="mean":
                    need(abs(r["gain"]-results["alignment"][-1]["full_gain"])<1e-10,"Flat endpoint")
                results["profiles"].append(r)
