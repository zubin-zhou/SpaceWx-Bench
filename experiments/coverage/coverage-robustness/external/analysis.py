"""Task-preserving orbit weights, paired sampling and full-calendar bounds."""
import math
import numpy as np

GROUPS=("both","a_only","b_only","neither")


def require(test,msg):
    if not test:
        raise ValueError(msg)


def gap(draws):
    return np.sqrt(draws[...,0])-np.sqrt(draws[...,1])


def summarize(panel,rows):
    names=sorted({r["orbit"] for r in rows})
    result=[]; groups=[]; detail=[]
    for method in ("strict","ridge"):
        base=None
        for fallback in ("400","last_then_400"):
            records=[]; delta=np.zeros(4); counts=np.zeros(4,dtype=int)
            masses=np.zeros(4); expected=[]; common=[]; limits=[]
            for oid in names:
                dates=[r for r in rows if r["orbit"]==oid]
                contributing=[]; paired=[]; unknown=0; bounds=[]; extra=0
                assigned=[]
                for r in dates:
                    a,b=r["relaxed"],r[method]
                    c=float(r["latest"]) if fallback=="last_then_400" and r["latest"] else 400.
                    idx=2*int(not a)+int(not b)
                    u,v=float(a or c),float(b or c)
                    if method=="strict" and idx==0:
                        require(u==v,"Both forecasts must match for controlled arms")
                    y=r["truth"]
                    if math.isfinite(y):
                        x=(u-y)**2; z=(v-y)**2
                        contributing.append([x,z])
                        if idx==0:
                            paired.append([x,z])
                        if idx==1:
                            extra+=1
                        assigned.append((idx,x-z))
                        bounds.append([x-z,x-z])
                    else:
                        unknown+=int(u!=v)
                        vals=[(u-v)*(u+v-2*t) for t in (125.,1000.)]
                        bounds.append([min(vals),max(vals)])
                if contributing:
                    expected.append(np.mean(contributing,axis=0))
                    for idx,diff in assigned:
                        counts[idx]+=1
                        masses[idx]+=1/len(contributing)
                        delta[idx]+=diff/len(contributing)
                if paired:
                    common.append(np.mean(paired,axis=0))
                limits.append(np.mean(bounds,axis=0))
                records.append(dict(panel=panel,b=method,fallback=fallback,orbit=oid,scheduled=len(dates),
                                    measured=len(contributing),shared_measured=len(paired),extra_measured=extra,
                                    differing_unknown=unknown,
                                    measured_mse_gap=float(expected[-1][0]-expected[-1][1]) if contributing else "",
                                    lower_mse=float(limits[-1][0]),upper_mse=float(limits[-1][1])))
            k=len(expected)
            require(k and common,"No measured or common cases")
            require(counts[2]==0, "Strict-only forecasts are impossible here")
            data=np.array(expected)
            x,z=data.mean(axis=0)
            lo,hi=np.mean(limits,axis=0)
            np.testing.assert_allclose(delta.sum()/k,x-z,rtol=0,atol=1.e-7)
            np.testing.assert_allclose(masses.sum()/k,1.,rtol=0,atol=1.e-10)
            p,q=np.sqrt(np.mean(common,axis=0))
            resample=np.random.default_rng(20261212).integers(k,size=(10000,k))
            draws=gap(data[resample].mean(axis=1))
            point=float(gap(data.mean(axis=0)))
            if base is None:
                base=(point,draws)
            ci=np.quantile(draws,[.025,.975]) if k>=2 else ["",""]
            change_ci=np.quantile(draws-base[1],[.025,.975]) if k>=2 else ["",""]
            by_orbit=[r for r in records if r["measured"]]
            for row in records:
                row["omit_rmse_gap"]=""
            if k>=2:
                deleted=gap((data.sum(axis=0)-data)/(k-1))
                for r,val in zip(by_orbit,deleted):
                    r["omit_rmse_gap"]=float(val)
            for i,g in enumerate(GROUPS):
                groups.append(dict(panel=panel,b=method,fallback=fallback,group=g,
                                   measured=int(counts[i]),weight=float(masses[i]/k),
                                   weighted_mse_contribution=float(delta[i]/k)))
            detail.extend(records)
            result.append(dict(
                panel=panel,b=method,fallback=fallback,orbits=len(names),measured_orbits=k,
                shared_orbits=len(common),extra_orbits=sum(r["extra_measured"]>0 for r in records),
                scheduled=len(rows),measured=int(counts.sum()),issued_a=sum(bool(r["relaxed"]) for r in rows),
                issued_b=sum(bool(r[method]) for r in rows),shared_measured=int(counts[0]),
                new_measured=int(counts[1]),neither_measured=int(counts[3]),
                differing_unknown=sum(r["differing_unknown"] for r in records),
                shared_rmse_a=float(p),shared_rmse_b=float(q),shared_difference=float(p-q),
                rmse_a=math.sqrt(x),rmse_b=math.sqrt(z),diff=point,lo95=ci[0],hi95=ci[1],
                fallback_shift=point-base[0],shift_lo95=change_ci[0],shift_hi95=change_ci[1],
                lower_mse=lo,upper_mse=hi,
                full_calendar="relaxed" if hi < -1.e-9 else method if lo>1.e-9 else "unresolved",
                scope="descriptive_small_orbit_count" if k<6 else "historical_pointwise"))
    return result,groups,detail
