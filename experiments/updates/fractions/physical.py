"""Fixed-calendar diagnostics. The same verification is used on the two sides of each comparison."""
import itertools
from datetime import date
import numpy as np
from issue import need, rows
from family import add
from score import summarize, mean_orbit, bound, squared


def earliest(values, original):
    """Fewest changes to offset a strictly positive total. Use only negative leverages."""
    if original<=0:
        return (0,original,None)
    a=original
    for j,q in enumerate(values):
        if q>=0:
            break
        old=a
        a+=q
        if a<=0:
            return (j+1,a,old)
    return (None,a,None)


def field_limits(meta,a,b,y,result):
    unknown=np.isnan(y[:,0])
    d=(b-a)[:,0]
    g=np.where(unknown,0,y[:,0])
    start=np.mean(d*(2*g-a[:,0]-b[:,0]))
    rate=2*np.sum(d[unknown & (d<0)])/len(y)
    v=np.mean(d*d)
    item=dict(meta,scheduled=len(y),free=int(unknown.sum()),affected=int(sum(unknown & (d!=0))),
              movement=v,low_intercept=start,low_slope=rate)
    for key,t in (("full",1),("half",.5)):
        val=t*(start+(1-t)*v)
        sign=("never" if val<=0 else "all_finite" if rate==0 else "below_cap")
        item[key]=sign
        if sign=="below_cap":
            item[key+"_upper"]=-val/(t*rate)
    result["wind_limits"].append(item)


def wind(data,hybrid,truth,results,cases):
    def yof(seq):
        return np.array([[float(truth["Wind",r["target"][:10]] or "nan")]for r in seq])
    meta=dict(task="Wind",period="all")
    for h in (24,48,72):
        seq=[r for r in data if int(r["lead"])==h]
        days=np.array([date.fromisoformat(q["target"][:10]) for q in seq])
        groups=np.array([r["fold"]for r in seq])
        good=np.array([r["complete"]=="1"for r in seq])
        y=yof(seq)
        need(len(seq)==692 and list(days)==sorted(set(days)), "Lead-specific Wind panel")
        pred={k:np.array([[float(q[k])]for q in seq])for k in ("b","mag","plasma","all","persistence","mean","current")}
        nested=[("mag","all"),("b","mag"),("plasma","all")]
        other=[(r,s)for r in ("persistence","mean") for s in ("b","mag","plasma","all","current")]
        for j,(a,b) in enumerate(nested+other+[("current","all")]):
            label=dict(meta,comparison=f"{a}_to_{b}_{h}",part="complete")
            for key,mask in (("complete",good),("calendar",np.ones(len(y),bool)),("gappy",~good)):
                x=summarize(dict(label,part=key),pred[a],pred[b],y,groups,mask)
                results["nested"].append(x)
                if j<3:
                    field_limits(dict(label,part=key),pred[a][mask],pred[b][mask],y[mask],results)
                    for year in sorted(set(groups)):
                        results["nested_omit"].append(summarize(dict(label,part=key,omit_fold=year),
                                                               pred[a],pred[b],y,groups,mask & (groups!=year)))
            if j<3:
                valid=good & np.isfinite(y[:,0])
                loss=((pred[a]-y)**2-(pred[b]-y)**2)[valid]
                add(cases,label,days,groups,valid,loss,["mse_gain"])
        if h==24:
            roster=days,groups
    days,groups=roster
    hm=[date.fromisoformat(q["target"][:10])for q in hybrid]
    good=np.isin(days,hm)
    need(list(days[good])==hm and len(hm)==457, "Matched Wind pairs")
    y=yof(hybrid)
    valid=np.isfinite(y[:,0])
    order=("magnetic","plasma","fit")
    pred={s[1:]:np.array([[float(r[s])]for r in hybrid]) for s in hybrid[0] if s.startswith("f")}
    need(len(pred)==8, "Factorial design")
    within=np.array([v["same_fold"]=="1"for v in hybrid])
    meta.update(comparison="strict_both_72_24",part="attribution")
    masks=[("pairs",np.ones(len(y),bool)),("same_fold",within)]
    for key,mask in masks:
        for name,a in pred.items():
            results["hybrid"].append(summarize(dict(meta,scope=key,bits=name),pred["000"],a,y,groups[good],mask))
    for metric,power in (("mse",2),("mae",1)):
        loss={k:np.abs(a-y)**power for k,a in pred.items()}
        credits=[]
        for path in itertools.permutations(range(3)):
            state="000"
            pathid=">".join(order[k]for k in path)
            piece=np.full((len(y),3),np.nan)
            for step,which in enumerate(path):
                nxt=state[:which]+"1"+state[which+1:]
                piece[:,which]=(loss[state]-loss[nxt])[:,0]
                for key,mask in masks:
                    results["orders"].append(dict(meta,scope=key,metric=metric,path=pathid,
                         step=step+1,factor=order[which],start=state,end=nxt,verified=int(sum(mask & valid)),
                         marginal=piece[mask & valid,which].mean()))
                state=nxt
            credits.append(piece)
        credit=np.mean(credits,axis=0)
        total=(loss["000"]-loss["111"])[:,0]
        need(np.allclose(credit[valid].sum(axis=1),total[valid],atol=1e-8),"Unallocated effect")
        for key,mask in masks:
            check=mask & valid
            val=credit[check].mean(axis=0)
            results["contributions"].append(dict(meta,scope=key,metric=metric,scheduled=int(sum(mask)),
                  verified=int(sum(check)),**dict(zip(order,val)),total=total[check].mean()))
        if power==2:
            eligible=good.copy()
            eligible[good]=valid
            add(cases,meta,days,groups,eligible,credit[valid],order)


def transfer(meta,a,b,y,g,origin,results):
    m=meta["comparison"]
    unknown=np.isnan(y[:,0])
    for version,support in (("standard",(125,1000)),("wide",(0,1500))):
        if version=="standard":
            need(np.all((y[~unknown]>=125)&(y[~unknown]<=1000)),"Outside speed support")
        masks=[("calendar","-",np.ones(len(a),bool))]
        if version=="standard":
            masks.extend(("omit",level,g!=level) for level in sorted(set(g)))
            if m.startswith(("strict","flex")):
                masks.extend(("availability",key,origin==key)for key in ("first","replace","hold"))
        for mode,k,mask in masks:
            if not mask.any():
                continue
            label=dict(meta,version=version,scope=mode,unit=k)
            z=bound(label,a[mask],b[mask],y[mask],unknown[mask],g[mask],support)
            z["calendar_orbits"]=len(set(g[mask]))
            z["slope_low_at_zero"]=z["gain_low"]+z["movement"]
            z["slope_low_at_one"]=z["gain_low"]-z["movement"]
            v=summarize(meta,a,b,y,g,mask)
            for name in ("gain","half","finish","movement","verified","orbits","mae_gain"):
                z["observed_"+name]=v.get(name)
            results["transfer"].append(z)
            if mode!="calendar" or m!="strict_base_72_24":
                continue
            lo,hi=support
            delta=b[:,0]-a[:,0]
            mid=(b[:,0]+a[:,0])/2
            active=unknown & (delta!=0)
            need(np.all((mid[active]>=lo)&(mid[active]<=hi)), "Midpoint outside speed support")
            w=np.array([1/(len(set(g))*sum(g==q))for q in g])
            fixed=np.sum(w[~unknown]*2*delta[~unknown]*(y[~unknown,0]-mid[~unknown]))
            worst=w*2*delta*(np.where(delta>0,lo,hi)-mid)
            eff=np.sort(worst[active])
            count,remaining,before=earliest(eff,fixed)
            need(abs(fixed+eff.sum()-z["gain_low"])<1e-7,"Adverse contributions")
            results["transfer_tips"].append(dict(label,free=int(sum(unknown)),affected=int(sum(active)),
                known_part=fixed,min_changes=count,prior=before,remaining=remaining,
                most_adverse=z["gain_low"],all_midpoints_feasible=1))


def attribution(loc,curves,results,cases):
    a,b,y,days,g=curves["both"]
    valid=np.isfinite(y[:,0])
    for name,(x,z,_,d,k)in curves.items():
        need(np.array_equal(days,d) and np.array_equal(g,k), "Unpaired factors")
    for metric,p in (("mse",2),("mae",1)):
        loss={k:(abs(x-y)**p-abs(v-y)**p)[:,0]for k,(x,v,*_)in curves.items()}
        effects=np.column_stack(((loss["read"]+loss["read_last"])/2,
                                 (loss["map"]+loss["map_last"])/2,loss["both"]))
        need(np.allclose(effects[valid,0]+effects[valid,1],effects[valid,2],atol=1e-7),"Speed allocation")
        meta=dict(task=loc,comparison="relaxed_direct_72_24",period="all",part="attribution")
        for level in ["none",*sorted(set(g))]:
            keep=valid & (g!=level)
            m=mean_orbit(effects[keep],g[keep]).mean(axis=0)
            results["transfer_effects"].append(dict(meta,metric=metric,omit=level,verified=int(sum(keep)),
                orbits=len(set(g[keep])),reading=m[0],mapping=m[1],total=m[2]))
        if p==2:
            add(cases,meta,days,g,valid,effects[valid],["reading","mapping","joint"])
