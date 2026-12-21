"""Costs, coverage, label conventions and integer certificates for daily X-class revisions."""
from datetime import date
from collections import Counter
import numpy as np

from issue import need, PERIODS, inputs, rows, checked
from score import summarize, bound, decisions
from physical import earliest
from family import original


def detail(main,x):
    for folder in ("decade","flare"):
        file=checked(main,"experiments/"+folder+"/data/days.csv",inputs()["main"])
        for q in rows(file):
            r=x[q["target_utc"][:10]]
            r.update(empty=int(q["flares"])==0, start=int(q["start"]) if "start" in q else -1,
                     scaled=int(q["scale"]) if "scale" in q else -1)
            fields=[r[k] for k in ("code","start","scaled","flux","edited")if r[k]>=0]
            r["conflict"]=len(set(fields))>1
            need(not (r["conflict"] or r["edited"]<0) or r["disputed"], "Unflagged dispute")


def certificate(tag,a,b,y,dates,mask,bounds,results):
    """Compute with integer numerators in 1/10,000 Brier units. Ties erase a strict sign."""
    (p,q,t)=(np.rint(v[:,0]*100).astype(np.int64)for v in (a,b,y))
    need(np.allclose(p,a[:,0]*100) and np.allclose(q,b[:,0]*100), "Expected integer percentages")
    gains=(p-t)**2-(q-t)**2
    flip=(p-100+t)**2-(q-100+t)**2-gains
    before=int(gains.sum())
    sign=int(np.sign(before)) or 1
    indices=sorted(np.flatnonzero(mask),key=lambda j:(sign*flip[j],dates[j]))
    steps=[sign*int(flip[j])for j in indices]
    count,amount,previous=earliest(steps,sign*before)
    den=len(y)*10000
    worst=before+sign*sum(v for v in steps if v<0)
    need(abs(worst/den-bounds["gain_low" if sign>0 else "gain_high"])<1e-12,"Wrong endpoint")
    witness=[]
    changed=gains.copy()
    if count is not None:
        for i in indices[:count]:
            need(mask[i] and t[i] in (0,100), "Not a free binary label")
            changed[i]+=flip[i]
            witness.append(dates[i]+">"+str(1-int(t[i])//100))
        need(int(changed.sum())==sign*amount and amount<=0 and
             (count==0 or previous>0), "Minimality certificate")
    results["x_tips"].append(dict(tag,nominal=before/den,days=len(y),free=int(sum(mask)),affected=int(sum(mask & (p!=q))),
        direction="tie" if before==0 else ("down" if sign==1 else "up"),min_flips=count,
        denominator=den,numerator=before,best_with_one_fewer=sign*previous if previous is not None else None,
        attained=sign*amount if count is not None else None,endpoint=worst,assignment=" ".join(witness)))


def report_counts(tag,records,dates,results):
    old=[q["old"]for q in records]
    new=[q["new"]if q["new"]!="-"else q["old"]for q in records]
    for side,seq in (("old",old),("new",new)):
        slot=Counter(r[:2] if r!="-" else "-" for r in seq)
        sources=Counter(v.split("/",2)[-1][:6] for v in seq)
        files=Counter(r.split("/",2)[2] for r in seq if r!="-")
        for v in ("DAYTDF","DAYPRE","DAYDSF","-"):
            need(sum(sources.values())==len(seq), "Source count")
            results["x_sources"].append(dict(tag,side=side,product=v,days=sources[v]))
        results["x_slots"].append(dict(tag,side=side,**dict(slot),files=len(files),
                shared=sum(n>1 for n in files.values()),max_days=max(files.values(),default=0)))
    return set(v.split("/",2)[2]for v in old if v!="-") & set(v.split("/",2)[2]for v in new if v!="-")


def radio(meta,data,a,b,y,days,groups,info,results,cases):
    dates=[r["date"] for r in data]
    mode,contrast,clock=meta["comparison"].split(".")
    special=contrast=="48_24" and clock=="cap" and mode in ("DSF_TDF","PRE_TDF")
    if special and mode=="PRE_TDF":
        original(cases,dict(meta,part="total"),days,groups,a,b,y,False)
    common=report_counts(meta,data,dates,results)
    def flags(key):
        return np.array([info[d][key] for d in dates])
    origin=np.array([q["origin"] for q in data])
    change=(b-a)[:,0]
    years=np.array([d.year for d in days])
    overall=np.ones(len(y),bool)
    masks=[("calendar",overall),("up",change>0),("down",change<0),("same",change==0),
           ("direct",np.array([q["category"]=="direct"for q in data])),
           ("prior",np.array([q["old"]!="-"for q in data])),
           ("trim",days>=date(PERIODS[meta["period"]][0],1,4))]
    masks.extend((o,origin==o)for o in ("replace","first","hold"))
    if len(set(years))>1:
        masks.extend(("omit_"+str(year),years!=year) for year in sorted(set(years)))
    masks.extend(("year_"+str(year),years==year)for year in sorted(set(years)))
    for scope,mask in masks:
        d=summarize(dict(meta,scope=scope),a,b,y,groups,mask)
        if mask.any():
            old5=(.05-y[mask])**2
            d.update(events=int(y[mask].sum()),mean_old=a[mask].mean(),mean_new=b[mask].mean(),
                     gain_vs_05=old5.mean()-d["new_mse"],old_vs_05=old5.mean()-d["old_mse"])
        if scope=="calendar":
            d.update(prior_valid=int(sum(origin!="first")-sum(r["old"]=="-" and r["origin"]=="hold"for r in data)),
                     shared_files=len(common),uncertain=int(flags("disputed").sum()),conflict=int(flags("conflict").sum()),
                     unavailable=int((flags("edited")<0).sum()),empty=int(flags("empty").sum()))
        results["x_details"].append(d)
    for tag in ("code","scaled","start","edited","catalog_matched"):
        alt=flags(tag if tag!="catalog_matched" else "edited").reshape(-1,1)
        change_y=np.where(alt>=0,y if tag=="catalog_matched" else alt,np.nan)
        z=summarize(dict(meta,version=tag),a,b,change_y,groups,overall)
        z.update(events=int(np.nansum(change_y)) if z["verified"] else None)
        results["x_labels"].append(z)
    for ver in ("disputed","wide"):
        mask=flags(ver)
        tag=dict(meta,version=ver)
        z=bound(tag,a,b,y,mask,groups,(0,1))
        results["x_bounds"].append(z)
        if special:
            certificate(tag,a,b,y,dates,mask,z,results)
    costs=decisions(meta,a,b,y)
    results["x_costs"].extend(costs)
    results["x_actions"].append(dict(meta,days=len(y),events=int(y.sum()),changed=int(sum(change!=0)),
            lower=sum(r["gain"]>1e-12 for r in costs),higher=sum(r["gain"]< -1e-12 for r in costs),
            different=sum(r["added"]+r["removed"]>0 for r in costs),
            beats_constant_baselines=sum(r["new_cost"]<min(r["never_cost"],r["always_cost"])-1e-12 for r in costs)))
