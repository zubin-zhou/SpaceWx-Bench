"""Paired losses and calendar bounds for a pre-existing decision ledger."""
from pathlib import Path
import argparse, csv, sys, math
from collections import defaultdict
from datetime import date
import numpy as np
from threadpoolctl import threadpool_limits
sys.path.insert(0, str(Path(__file__).resolve().parent))
from issue import (HERE, DATES, PERIODS, PFX, need, get, save, sha, parse, rows, inputs, checked)
from resample import simultaneous

TRANSFER = ("solo","psp")
MOMENTS = ("gain","half","finish","residual")


def num(value):
    if value is None:
        return ""
    if isinstance(value,(float,np.floating)):
        need(math.isfinite(value), "Non-finite result")
        return format(value if abs(value)>5e-12 else 0,".10g")
    return value


def table(path, data):
    cols = list(dict.fromkeys(k for row in data for k in row))
    need(len(cols)>0,"Empty table")
    with path.open("x", encoding="utf8", newline="")as io:
        w=csv.DictWriter(io,cols,lineterminator="\n")
        w.writeheader()
        for row in data:
            w.writerow({k:num(v) for k,v in row.items()})


def verification(main, registered, full):
    lock=inputs()
    sim = {}
    if registered:
        obs = get(checked(full,PFX+"observations.json",lock["full"]))
        f = checked(registered,"evaluation.csv",lock["private"])
        p = checked(registered,"predictions.csv",lock["private"])
        need(sha(f)==obs["evaluation"] and sha(p)==obs["predictions"],"Unregistered outcome")
        for r,q in zip(rows(f), rows(p), strict=True):
            v=r.pop("truth")
            need(r==q,"Inputs changed after prediction")
            if r["task"]=="Dst":
                continue
            key=(r["task"],r["target_utc"][:10])
            need(r["target_utc"][10:]=="T00:00:00Z" and sim.setdefault(key,v)==v,"Repeated truth")
    def load(p):
        return rows(checked(main,"experiments/"+p,lock["main"]))
    k = {}
    for folder in ("decade/data","kp/data","kp/data-2026"):
        for r in load(folder+"/observations.csv"):
            need(r["target_utc"] not in k,"Duplicated Kp")
            k[r["target_utc"]] = int(r["kp_thirds"])
    est = {r["target_utc"]:int(r["estimated_thirds"])for r in load("kp/estimated.csv")}
    x = {}
    for folder in ("decade/data","flare/data"):
        for r in load(folder+"/days.csv"):
            d=r["target_utc"][:10]
            need(d not in x and r["target_utc"]==d+"T00:00:00Z","Flare day")
            y=int(r["flux"])
            code,scale,edited=int(r["code"]),int(r.get("scale",y)), int(r["edited"] or -1)
            need({code,y,scale} <= {0,1} and edited in (-1,0,1),"Binary targets")
            wild=len({code,y,scale,edited})>1 or bool(int(r["uncertain"]))
            x[d] = dict(flux=y,code=code,scale=scale,edited=edited,
                        disputed=wild,wide=wild or int(r["flares"])==0)
    days = [d.date().isoformat()for d in DATES]
    need(list(x)==days and len(k)==40168 and len(est)==10952,"Label panel")
    def matrix(data):
        return {d:tuple(data[f"{d}T{h:02d}:00:00Z"]for h in range(0,24,3))
                for d in days if d+"T00:00:00Z" in data}
    gfz,us = matrix(k), matrix(est)
    need(len(gfz)==5021 and len(us)==1369,"Kp panel")
    return sim,gfz,us,x


def mean_orbit(x, groups):
    return np.stack([np.mean(x[groups==g], axis=0) for g in sorted(set(groups))])


def squared(a,b,y):
    """Each row is a target or a full day. Never break a Kp day into resampling units."""
    delta = b-a
    def avg(x):
        return np.mean(x,axis=1)
    va,vb = avg((a-y)**2),avg((b-y)**2)
    v = avg(delta**2)
    g = avg(delta*(2*y-b-a))
    mid = avg(((a+b)*0.5-y)**2)
    h,finish = g/2+v/4, g/2-v/4
    need(np.allclose(va-vb,g,rtol=1e-11,atol=1e-8) and
         np.allclose(va-mid,h,rtol=1e-11,atol=1e-8) and
         np.allclose(mid-vb,finish,rtol=1e-11,atol=1e-8),"Loss identity")
    return np.column_stack((g,h,finish,g-v,v,va,mid,vb,avg(abs(a-y)),avg(abs(b-y))))


def summarize(meta, a,b,y, groups, select):
    transfer = meta["task"] in TRANSFER
    valid = select & np.isfinite(y).all(axis=1)
    changed = np.any(np.abs(a-b)>1e-11,axis=1)
    d=dict(meta, scheduled=int(select.sum()), verified=int(valid.sum()),
           changed=int(sum(select & changed)), changed_verified=int(sum(valid & changed)))
    if not valid.any():
        return d
    losses = squared(a[valid],b[valid],y[valid])
    d["improve"] = int(sum(losses[:,0]>1e-10))
    d["worsen"] = int(sum(losses[:,0]<-1e-10))
    if transfer:
        losses=mean_orbit(losses,groups[valid])
        d["orbits"]=len(losses)
    g,h,s,r,v,la,lm,lb,aa,ab=losses.mean(axis=0)
    d.update(gain=g,half=h,finish=s,residual=r,movement=v,old_mse=la,mid_mse=lm,new_mse=lb,
             old_rmse=math.sqrt(la),mid_rmse=math.sqrt(lm),new_rmse=math.sqrt(lb),
             mae_gain=aa-ab,old_mae=aa,new_mae=ab)
    return d


def bound(meta,a,b,y,unknown,groups,interval):
    """Sharp gains. Absolute levels need not be identified for the differences to be."""
    need(a.shape[1]==1 and y.shape==a.shape,"Scalar bounds")
    d=(b-a)[:,0]
    lo,hi=interval
    y0=np.where(unknown,np.where(d>=0,lo,hi),y[:,0])
    y1=np.where(unknown,np.where(d>=0,hi,lo),y[:,0])
    w=np.full(len(a),1/len(a))
    if meta["task"] in TRANSFER:
        for name in set(groups):
            k=groups==name
            w[k]=1/(len(set(groups))*k.sum())
    x=2*d
    low,high=[float(np.sum(w*d*(2*v-a[:,0]-b[:,0]))) for v in (y0,y1)]
    mv=float(np.sum(w*d**2))
    width=float(np.sum(w[unknown]*abs(x[unknown]))*(hi-lo))
    need(abs(high-low-width)<1e-7,"Endpoint width")
    result=dict(meta, scheduled=len(a),free=int(unknown.sum()),affected=int(sum(unknown & (d!=0))),
                movement=mv,gain_low=low,gain_high=high,half_low=.5*low+.25*mv,half_high=.5*high+.25*mv,
                finish_low=.5*low-.25*mv,finish_high=.5*high-.25*mv)
    if mv>0:
        result.update(safe_boundary=1+low/mv,possible_boundary=1+high/mv)
    return result


def primary(task,name,part):
    if task=="Wind":
        return name in ("strict_base_72_24","field_filled_24","field_filled_48","field_filled_72")
    if task in TRANSFER:
        return name in ("strict_base_72_24","read","map")
    return ((task=="Kp" and name=="P1" and part in ("total","level","shape"))
            or (task=="X" and name=="48_24" and part=="total"))


def strain(meta,a,b,y,days,groups):
    good = np.isfinite(y).all(axis=1)
    parts = squared(a[good],b[good],y[good])[:,:4]
    return (meta,days,groups,good,parts)


def decisions(meta,a,b,y):
    """Cost of acting at threshold c versus 1 for an unprotected event."""
    v=[]
    a,b,y=a[:,0],b[:,0],y[:,0]
    need(np.all(np.isin(y,[0,1])), "Nonbinary events")
    for c in range(1,100):
        fa,fb=a*100>=c-1e-9,b*100>=c-1e-9
        def loss(warn):
            return np.where(warn,c/100,y)
        v.append(dict(meta,threshold_pct=c,days=len(y),events=int(y.sum()),
                      old_actions=int(fa.sum()),new_actions=int(fb.sum()),
                      new_hits=int(y[fb].sum()),old_hits=int(y[fa].sum()),
                      added=int(sum(fb & ~fa)),removed=int(sum(fa & ~fb)),
                      old_cost=loss(fa).mean(),new_cost=loss(fb).mean(),
                      gain=(loss(fa)-loss(fb)).mean(),never_cost=y.mean(),always_cost=c/100))
    # Exact quadrature for integer-percentage forecasts, including endpoints 0 and 100.
    def integral(x):
        return sum(np.where(x>=(j+.5)/100,(j+.5)/100,y) for j in range(100))/100
    need(np.allclose(2*(integral(a)-integral(b)),(a-y)**2-(b-y)**2,atol=1e-12),"Brier integral")
    return v


def phase(meta,a,b,y):
    """Rotate only the forecast around the eight slots. The mean is invariant."""
    def center(x):
        return x-x.mean(axis=1,keepdims=True)
    aa,bb,yy=map(center,(a,b,y))
    rows=[]
    for k in range(8):
        u,v = np.roll(aa,k,axis=1),np.roll(bb,k,axis=1)
        rows.append(dict(meta,shift_steps=k,days=len(y),
                         shape_gain=np.mean((u-yy)**2-(v-yy)**2),
                         new_vs_flat=-np.mean(v**2)+2*np.mean(v*yy),
                         old_vs_flat=-np.mean(u**2)+2*np.mean(u*yy),
                         new_vs_old_unshifted=np.mean((aa-yy)**2-(v-yy)**2)))
    need(np.allclose(np.mean([r["new_vs_flat"]for r in rows]),-np.mean(bb**2),atol=1e-11),
         "Circular control")
    return rows


def audit_ledger(folder, private):
    record=get(folder/"issued.json")
    need(record["source"]==sha(HERE/"issue.py") and record["inputs"]==sha(HERE/"inputs.json"),"Changed issuance")
    for name in (["sim","reports"] if private else ["reports"]):
        need(sha(folder/(name+".csv"))==record[name]["sha256"],"Decision ledger changed")
        need(record[name]["sha256"]=={
            "sim":"ef057685c43a97ace8082ebd39d90c02778e921d0b7064d8de92f4c0bede7e39",
            "reports":"efcebd1e05c5efcb83ad0d56faed894e9ba01a8285594bd2d62ccebef18097c5"}[name],"Changed routing")
    return record


def breakup(a,b,y):
    def avg(x):
        return x.mean(axis=1,keepdims=True)
    def center(x):
        return x-avg(x)
    level=tuple(map(avg,(a,b,y)))
    shape=tuple(map(center,(a,b,y)))
    need(np.allclose(squared(a,b,y)[:,:8],squared(*level)[:,:8]+squared(*shape)[:,:8],atol=1e-10),
         "Daily projection")
    return {"total":(a,b,y),"level":level,"shape":shape,"flat":(np.repeat(avg(b),8,axis=1),b,y)}


def run(main, ledger, out, registered=None, full=None, supplement=None):
    stamp=audit_ledger(ledger, registered is not None)
    sim,gfz,est,x=verification(main,registered,full)
    out.mkdir(parents=True)
    results=defaultdict(list)
    targets=[]
    panels=defaultdict(list)
    for file in (["sim","reports"] if registered else ["reports"]):
        for v in rows(ledger/(file+".csv")):
            k,n=v["task"],v["comparison"]
            group = v["group"] if k in ("Kp","X") else "all"
            panels[k,n,group].append(v)
    scale={"Kp":3,"X":100}
    for (k,n,panel),data in sorted(panels.items()):
        meta=dict(task=k,comparison=n,period=panel)
        d=np.array([v["date"] for v in data])
        dt=np.array([date.fromisoformat(z) for z in d])
        g=np.array([v["group"] for v in data])
        need(len(set(d))==len(d) and list(d)==sorted(d),"Repeated target day")
        field=lambda key:np.array([[float(z)for z in r[key].split()]for r in data])/scale.get(k,1)
        a,b=field("baseline"),field("offered")
        if k=="Kp":
            y=np.array([gfz[z]for z in d])/3
        elif k=="X":
            y=np.array([[x[z]["flux"]]for z in d],float)
        else:
            y=np.array([[float(sim[k,z]) if sim[k,z] else np.nan]for z in d])
        need(a.shape==b.shape==y.shape,"Decision shape")
        change=b-a
        fullmask=np.ones(len(data),bool)
        direct=np.array([r["category"]=="direct" for r in data])
        origin=np.array([r["origin"] for r in data])
        aligned=np.array([r["aligned"]=="1" for r in data])
        variants=breakup(a,b,y) if k=="Kp" else {"total":(a,b,y)}
        for part,(l,r,h) in variants.items():
            label=dict(meta,part=part)
            results["scores"].append(summarize(label,l,r,h,g,fullmask))
            if primary(k,n,part):
                targets.append(strain(label,l,r,h,dt,g))
            if part=="flat":
                continue
            masks={z:origin==z for z in ("replace","first","hold")}
            if k in ("Kp","X"):
                masks["direct"]=direct
                masks["trim"]=dt>=date(PERIODS[panel][0],1,4)
            if n.startswith(("flex_","strict_")):
                masks["aligned"]=aligned
                masks["aligned_replace"]=aligned & (origin=="replace")
            if k=="Wind":
                masks.update({"input_"+v:np.array([r0["category"]==v for r0 in data])
                              for v in ("complete","field","partial")})
            if k=="X":
                masks.update(up=change[:,0]>0,down=change[:,0]<0,unchanged=change[:,0]==0)
            for scope,mask in masks.items():
                z=summarize(dict(label,scope=scope),l,r,h,g,mask)
                if k=="X":
                    z["events"]=int(h[mask].sum())
                    if mask.any():
                        z.update(mean_old=l[mask].mean(),mean_new=r[mask].mean())
                results["slices"].append(z)
            units = g if k in TRANSFER else np.array([q.year for q in dt])
            for unit in sorted(set(units)):
                take=units==unit
                z=summarize(dict(label,unit=unit),l,r,h,g,take)
                if k=="X":
                    z["events"]=int(h[take].sum())
                results["units"].append(z)
            if k=="Kp":
                for mode,xx,zz,yy in (("whole",np.rint(a),np.rint(b),y),
                                     ("estimated",a,b,np.array([est[z]for z in d])/3 if d[0] in est else None)):
                    if yy is None:
                        continue
                    # Same target and dates even when the forecast scale or verifier changes.
                    tx,tz,ty=breakup(xx,zz,yy)[part]
                    results["sensitivity"].append(summarize(dict(label,version=mode),tx,tz,ty,g,fullmask))
        if k=="Kp":
            results["shifts"].extend(phase(meta,a,b,y))
        elif k=="X":
            results["costs"].extend(decisions(meta,a,b,y))
            for v in ("code","scale","edited","flux_matched"):
                mode="edited" if v=="flux_matched" else v
                z=np.array([[x[day][mode]]for day in d],float)
                z=np.where(z>=0,y if v=="flux_matched" else z,np.nan)
                results["sensitivity"].append(summarize(dict(meta,part="total",version=v),a,b,z,g,fullmask))
            for wild in ("disputed","wide"):
                unknown=np.array([x[z][wild] for z in d])
                results["bounds"].append(bound(dict(meta,version=wild),a,b,y,unknown,g,(0,1)))
        elif k in TRANSFER:
            results["bounds"].append(bound(dict(meta,version="125-1000"),a,b,y,np.isnan(y[:,0]),g,(125,1000)))
        elif k=="Wind":
            bad=np.isnan(y[:,0])
            results["wind_missing"].append(dict(meta,missing=int(bad.sum()),
                active=int((bad & (a[:,0]!=b[:,0])).sum()),up=int((bad & (a[:,0]<b[:,0])).sum()),
                down=int((bad & (a[:,0]>b[:,0])).sum())))
    if registered:
        for loc in TRANSFER:
            v={r["comparison"]:r for r in results["scores"] if r["task"]==loc}
            for field in ("gain","mae_gain"):
                x1,x2,x3,x4,x5=[v[key][field]for key in ("read","map","read_last","map_last","both")]
                need(abs(x1+x4-x5)<1e-7 and abs(x2+x3-x5)<1e-7,"AR factor paths")
                results["factor"].append(dict(task=loc,metric=field,read_first=x1,map_first=x2,
                     read_last=x3,map_last=x4,reading=(x1+x3)/2,mapping=(x2+x4)/2,total=x5))
    for name,records in sorted(results.items()):
        table(out/(name+".csv"), records)
    simultaneous(targets,out,table,supplement)
    published=sorted(out.glob("*.csv"))
    info={"input":stamp["reports"]["sha256"],"files":{v.name:sha(v) for v in published},
          "simulated":"from locked registered private run" if registered else "from released aggregates"}
    save(out/"verification.json",info)
    print("Verified",len(info["files"]),"tables from",len(panels),"panels")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for item in ("main","ledger","out"):
        ap.add_argument(item,type=Path)
    for item in ("registered","full","supplement"):
        ap.add_argument("--"+item,type=Path)
    p=ap.parse_args()
    need((p.full is None)==(p.registered is None) and bool(p.registered)!=bool(p.supplement),
         "Use private originals with the materials branch, or public statistics")
    with threadpool_limits(limits=1):
        run(**vars(p))
