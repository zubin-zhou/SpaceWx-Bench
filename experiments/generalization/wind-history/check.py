"""Wind controls with an alternative fixed-width reader and direct block resampling."""
import argparse
from datetime import datetime,timedelta
import json
from pathlib import Path
from zipfile import ZipFile

import numpy as np
from threadpoolctl import threadpool_limits
from inputs import read,save,digest,check,stamp
from forecast import window,training,predict

EPOCH = datetime(1970,1,1)
H = timedelta(hours=1)


def key(yr,m=1,d=1):
    return (datetime(yr,m,d)-EPOCH)//H


def parse(folder,start,stop):
    first = key(start)
    matrix = np.full((key(stop+1)-first,4),np.nan)
    for y in range(start,stop+1):
        for line in (folder/f"wind_merged_hr{y}.txt").read_bytes().splitlines():
            t = key(int(line[:4]))-first+24*(int(line[4:8])-1)+int(line[8:11])
            speed,density = float(line[64:72]),float(line[112:119])
            matrix[t,1] = speed if speed>0 and speed!=99999.9 else np.nan
            matrix[t,2] = density if density>0 and density!=999.99 else np.nan
        for month in range(1,13):
            for s in (folder/f"{y}{month:02}_wind_mag_1hour.asc").read_bytes().splitlines():
                try:
                    dt = datetime(int(s[:4]),*(int(s[j:j+3]) for j in range(4,16,3)))
                except ValueError:
                    continue
                if dt.month!=month or dt.year!=y or float(s[112:118])<=0:
                    continue
                i = (dt-EPOCH)//H-first
                mag,bz = float(s[66:76]),float(s[56:66])
                matrix[i,0] = mag if mag>=0 else np.nan
                matrix[i,3] = bz if bz> -1.e30 else np.nan
    return matrix


def lags(data,t):
    return np.column_stack([data[t-j,k] for k in range(4) for j in range(2,26)])


def ridge(x,y,test):
    # Equivalent unstandardized diagonal penalty, via an augmented least-squares fit.
    mean = x.mean(axis=0)
    mat = np.vstack([x-mean,np.diag(x.std(axis=0))])
    rhs = np.r_[y-y.mean(),np.zeros(x.shape[1])]
    beta = np.linalg.lstsq(mat,rhs,rcond=None)[0]
    return np.nan_to_num(test-mean)@beta+y.mean()


def audit_inputs(rows,folder,start,qa):
    begin,end = start+2,start+4
    first = key(start)
    t = np.array([day*24 for day in range((key(begin)-first)//24,(key(end+1)-first)//24-3,2)])
    u = np.arange(48,key(end+1)-first,48)
    v = parse(folder,start,end)
    test = lags(v,t)
    check(len(t)==len(rows)==547 and all(stamp(k+first)==r["issue_utc"] and stamp(k+first+72)==r["target_utc"]
          for r,k in zip(rows,t)),"Independent time grid")
    col = lambda name: np.array([float(r[name]) if r[name] else np.nan for r in rows])
    check(np.array_equal(col("missing_cells"),np.isnan(test).sum(axis=1)),"Wind missing counts")
    cap = None
    for yr in range(begin,end+1):
        cut = key(yr-1,12,5)-first
        i = (t+first>=key(yr))&(t+first<key(yr+1))
        t0 = u[u+74<cut]
        x = lags(v,t0)
        y = v[t0+72,0]
        ok = ~np.isnan(x).any(axis=1) & np.isfinite(y)
        x,y = x[ok],y[ok]
        if cap is None:
            cap = float(y.max())
        p = test[i]
        field = ridge(x[:,:24],y,p[:,:24])
        filled = ridge(x,y,p)
        last = np.where(np.isnan(p[:,0]),y.mean(),p[:,0])
        field[np.isnan(p[:,:24]).any(axis=1)] = np.nan
        c = np.isfinite(p).all(axis=1)
        verify = dict(strict=np.where(c,filled,np.nan),filled=filled,field=field,persistence=last,
                      strong=np.where(np.isnan(field),last,field),mean=np.full(i.sum(),y.mean()))
        for k,pred in verify.items():
            np.testing.assert_allclose(col(k)[i],pred,atol=1e-7,rtol=0,equal_nan=True)
            qa["maximum_fit_difference"] = max(qa["maximum_fit_difference"],float(np.nanmax(abs(col(k)[i]-pred))))
        altered = v.copy()
        altered[cut:] = 4242.
        xa,ya,_ = training(first,altered,u+first,yr)
        check(np.array_equal(x,xa) and np.array_equal(y,ya),"Wrong fit data or cutoff")
        # At every t the production window function must work on the observed prefix alone.
        prefixes = np.vstack([window(v[:k-1],np.array([k])) for k in t[i]])
        check(np.array_equal(prefixes,p,equal_nan=True),"Changed on temporal truncation")
        repeated = predict(xa,ya,prefixes)
        for k,r in repeated.items():
            np.testing.assert_allclose(col(k)[i],r,atol=1e-10,rtol=0,equal_nan=True)
        qa["prefix_windows"] += int(i.sum())
        qa["folds"] += 1
    return v[t+72,0],cap


def cases(rows,original):
    def get(name):
        return np.array([float(r[name]) if r[name] else np.nan for r in rows])
    if original:
        x = {k:get(k+"_nt") for k in ("filled","strict","field","persistence","strong","mean")}
    else:
        x = {k:get(k) for k in ("filled","strict","field","persistence","strong","mean")}
    return x


def check_range(x,z,y,cap,row,qa):
    missing = np.isnan(y)
    agree = (x==z)
    check(int(row["unknowns_with_effect"])==int((missing & ~agree).sum()),"Unknown count")
    def limits(h):
        low = np.where(missing,0.,y)
        high = np.where(missing,h,y)
        a = (x-low)**2-(z-low)**2
        b = (x-high)**2-(z-high)**2
        return np.array([np.minimum(a,b).mean(),np.maximum(a,b).mean()])
    q = limits(cap)
    np.testing.assert_allclose([float(row[k]) for k in ("lower_at_cap","upper_at_cap")],q,atol=1e-7,rtol=0)
    np.testing.assert_allclose(float(row["cap"]),cap,atol=1e-10,rtol=0)
    # Check the full affine envelope away from the reported diagnostic cap.
    for h in [0.,1.,2*cap,500.]:
        stated = [float(row["intercept"])+float(row[s])*h for s in ("lower_slope","upper_slope")]
        np.testing.assert_allclose(stated,limits(h),atol=1e-7,rtol=0)
    c = limits(0.)[0]
    d = (z-x)[missing]
    winner = "A" if c< -1e-9 and (d<=0).all() else "B" if c>1e-9 and (d>=0).all() else (
             "tie" if abs(c)<=1e-9 and (d==0).all() else "unresolved")
    check(winner==row["uncapped"],"Uncapped order")
    if row["first_tie_cap"]:
        point = float(row["first_tie_cap"])
        check(abs(limits(point)).min()<1.e-7,"Reported cap does not touch a tie")
        if point>1.e-6:
            lo,hi = limits(point/2)
            check(hi<0 or lo>0,"Reported tie is not first")
    else:
        check(winner in ("A","B"),"Missing cap")
    qa["ranges"] += 1


def bands(x):
    return np.percentile(x,[2.5,97.5]) if x is not None else [None,None]


def verify(rows,era,y,model,cap,summ,cells,ranges,qa):
    def verify_number(row,k,ref):
        if ref is None:
            check(row[k]=="",k)
        else:
            diff = abs(float(row[k])-ref)
            check(diff<1e-7,f"Wrong {k} in {era}")
            qa["maximum_score_difference"] = max(qa["maximum_score_difference"],float(diff))
    dates = [datetime.fromisoformat(r["issue_utc"][:19]) for r in rows]
    yr = np.array([d.year for d in dates])
    good = np.isfinite(y)
    blocks = {}
    for j,d in enumerate(dates):
        ix = (d-datetime(d.year,1,1)).days//27
        blocks.setdefault((d.year,ix),[]).append(j)
    rng = np.random.default_rng(314159)
    counts = np.zeros((2000,len(y)),dtype="int16")
    for period in sorted(set(yr)):
        groups = [v for (a,_),v in blocks.items() if a==period]
        draws = rng.integers(len(groups),size=(2000,len(groups)))
        for k,indices in enumerate(groups):
            counts[:,indices] = (draws==k).sum(axis=1)[:,None]
    def boot(a,b,m):
        q = counts[:,m]
        roots = [np.sqrt((q@((p[m]-y[m])**2))/q.sum(axis=1)) for p in (a,b)]
        return roots[0]-roots[1]
    def rmse(v,m):
        return np.linalg.norm(v[m]-y[m])/np.sqrt(m.sum())
    for contrast in ("control","models"):
        pa,pb = (model[k] for k in (("filled","strict") if contrast=="control" else ("strict","field")))
        issued_a,issued_b = map(np.isfinite,(pa,pb))
        baseline = None
        for rule in (("persistence","strong","mean") if contrast=="control" else ("persistence","mean")):
            x,z = (np.where(np.isfinite(p),p,model[rule]) for p in (pa,pb))
            key = era,contrast,rule
            check_range(x,z,y,cap,ranges.pop(key),qa)
            if era=="original":
                continue
            if baseline is None:
                baseline = (x,z)
            for period in ["all"]+[str(k) for k in sorted(set(yr))]:
                sel = yr==int(period) if period!="all" else np.ones(len(y),bool)
                m = sel & good
                common = m & issued_a & issued_b
                scores = summ.pop((*key,period))
                for n,val in dict(scheduled=sel.sum(),measured=m.sum(),common=common.sum(),
                                   issued_a=(issued_a&sel).sum(),issued_b=(issued_b&sel).sum()).items():
                    check(int(scores[n])==val,"Wrong "+n)
                a,b = (rmse(p,m) for p in (x,z))
                da,db = (rmse(p,common) for p in (pa,pb))
                gap = a-b
                delta = gap-(rmse(baseline[0],m)-rmse(baseline[1],m))
                sample = direct = change = None
                omitted = []
                if period=="all":
                    sample = boot(x,z,m)
                    direct = boot(pa,pb,common)
                    change = sample-boot(*baseline,m)
                    for k in set(yr):
                        remain = m&(yr!=k)
                        omitted.append(rmse(x,remain)-rmse(z,remain))
                terms = dict(service_a=a,service_b=b,gap=gap,direct_a=da,direct_b=db,direct_gap=da-db,
                             change=delta,omit_low=min(omitted,default=None),omit_high=max(omitted,default=None))
                for prefix,q in [("",sample),("direct_",direct),("change_",change)]:
                    terms[prefix+"lo"],terms[prefix+"hi"] = bands(q)
                for k,val in terms.items():
                    verify_number(scores,k,val)
                qa["rows"] += 1
                for n,cell in enumerate(("both","a_only","b_only","neither")):
                    ix = sel & (issued_a==(n<2)) & (issued_b==(n%2==0))
                    hit = ix&good
                    r = cells.pop((*key,period,cell))
                    check((int(r["scheduled"]),int(r["measured"]))==(ix.sum(),hit.sum()),"Cell size")
                    total = np.sum((x[hit]-y[hit])**2-(z[hit]-y[hit])**2)/m.sum()
                    verify_number(r,"mse_contribution",total)
                    qa["cells"] += 1


def run(old,recent,out,calendar):
    def group(name,cols):
        data = read(out/name)
        obj = {tuple(r[c] for c in cols):r for r in data}
        check(len(data)==len(obj),"Repeated entry")
        return obj
    status = json.loads((out/"scoring.json").read_bytes())
    check(digest(out/"forecast-seal.json")==status["seal"],"Changed issuance seal")
    for n,h in status["outputs"].items():
        check(digest(out/n)==h,"Scores changed")
    key = ["era","contrast","fallback"]
    summ = group("summary.csv",key+["period"])
    parts = group("contributions.csv",key+["period","cell"])
    ranges = group("limits.csv",key)
    qa = dict(rows=0,cells=0,ranges=0,prefix_windows=0,folds=0,maximum_score_difference=0.,
              maximum_fit_difference=0.)
    for era,folder,start in [("historical",old,2005),("recent",recent,2021)]:
        rows = read(out/(era+"-forecasts-local.csv"))
        y,cap = audit_inputs(rows,folder,start,qa)
        verify(rows,era,y,cases(rows,False),cap,summ,parts,ranges,qa)
    by_issue = read(calendar/"input-grid/d1/ledger.csv")
    f = read(calendar/"input-grid/d1/features.csv")
    y = np.array([float(r["truth_nt"] or "nan") for r in by_issue])
    with ZipFile(calendar/"kit/r2/public_manifest.zip") as zf:
        starts = json.loads(zf.read("folds.json"))["c1_wind_b72"]["2023"]["target_valid_fit_origins_utc"]
    obs = parse(recent,2010,2022)
    cap = max(obs[(datetime.fromisoformat(day[:19])-datetime(2010,1,1))//H+72,0] for day in starts)
    p = cases(by_issue,True)
    p["field"][[any(x=="" for x in list(row.values())[1:25]) for row in f]] = np.nan
    verify(by_issue,"original",y,p,cap,summ,parts,ranges,qa)
    check(not summ and not parts and not ranges,"Unchecked numbers")
    save(out/"audit.json",qa)
    print(qa)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("old","recent","out","calendar"):
        p.add_argument("--"+k,type=Path,required=True)
    with threadpool_limits(limits=1):
        run(**vars(p.parse_args()))
