"""Reconstruct the delivery experiment without the original selector or scoring functions.

Use the alternate fixed-width OMNI reader. Represent a probability by four equally
weighted copies of the roster, and express a phase as a set of withheld UTC residues.
"""
from collections import defaultdict
from datetime import datetime, timedelta
import math
import numpy as np

from files import PLAN, check, cli, data, digest, read, save
from verify import read_omni, clock, fmt

TOL = 1.e-9
METHODS = ("common","service","unchanged","fixed_t","fixed_r","oracle")
YEARS = {"early":(1976,1984),"historical":(1998,2009),"recent":(2024,2025)}


def matches(row,obj,stat):
    check(set(row)==set(obj),"Fields differ "+repr(set(row)^set(obj)))
    stat["fields"] += len(obj)
    for k,v in obj.items():
        if v is None:
            check(not row[k],"Nonempty "+k)
        elif isinstance(v,str):
            check(row[k]==v,"Category "+k)
        else:
            diff = abs(float(row[k])-v)
            check(diff<(1.e-8 if isinstance(v,(float,np.floating)) else 1.e-12), "Value "+k)
            stat["max_discrepancy"] = max(float(diff),stat["max_discrepancy"])


def planned(days,visible):
    n = len(days)
    for j in range(4):
        expected = np.broadcast_to(visible,(4,n)).copy()
        expected[:j] = False
        yield (25*j,0,0),expected
        if not j:
            continue
        for length in (4,28):
            seen = np.zeros(n,int)
            for offset in range(length):
                excluded = [(i-offset)%length for i in range(j*(length//4))]
                use = visible & ~np.isin(days%length,excluded)
                seen += use
                yield (25*j,length,offset),use[None,:]
            check(np.array_equal(seen,visible*(length-j*(length//4))),"Unequal phase exposure")


def resample(annual,baseline):
    n = len(annual)
    delta = {}
    for label,block in (("year",1),("two",2),("omit",0)):
        if n<5:
            for x in ("gap","change"):
                delta[x+"_"+label+"_lo"] = delta[x+"_"+label+"_hi"] = None
            continue
        if not block:
            counts = 1-np.eye(n)
        else:
            draws = np.random.default_rng(314159).integers(0,n,(10000,math.ceil(n/block)))
            counts = np.zeros((10000,n))
            for i in range(n):
                counts[np.arange(10000),(draws[:,i//block]+i%block)%n] += 1
        def gap(a):
            size,sse,cse = (counts@a).T
            return np.sqrt(sse/size)-np.sqrt(cse/size)
        sg,bg = gap(annual),gap(baseline)
        for tag,v in (("gap",sg),("change",sg-bg)):
            low,high = np.percentile(v,[2.5,97.5] if block else [0.,100.])
            delta[tag+"_"+label+"_lo"] = low
            delta[tag+"_"+label+"_hi"] = high
    return delta


def summarize(records):
    n = sum(r["n"] for r in records)
    res = {k:sum(r[k] for r in records) for k in
           ("n","initial","delivered","empty","control_change","common_change","service_change")}
    res.update(quarters=len(records),coverage=res["delivered"]/n)
    discord = [r for r in records if r["common"]!=r["service"]]
    res.update(different=len(discord),affected=sum(r["n"] for r in discord))
    for k,other in (("service","common"),("common","service")):
        res[k+"_t"] = sum(r[k]=="T" for r in records)
        res[k+"_wins"] = sum(r[other+"_mse"]-r[k+"_mse"]>TOL for r in discord)
    for k in METHODS:
        res[k] = math.sqrt(math.fsum(r[k+"_mse"]*r["n"] for r in records)/n)
    res["gap"] = res["service"]-res["common"]
    res["vs_unchanged"] = res["service"]-res["unchanged"]
    return res


def check_panel(a,era,files,stat):
    choices,scores,totals,pooled,original,old_summary = files
    root = {"early":a.cache/"decision","historical":a.cache/"early",
            "recent":a.run/"calendar/dst-grid/source/omni"}[era]
    origin,obs = read_omni(era,root)
    src = a.run/"decision" if era=="early" else a.expected/"dst-history"
    path = src/(era+"-models.csv")
    check(digest(path)==data(a.run/"decision/forecast-seal.json")["forecasts"][era],"Forecast changed")
    models = read(path)
    begin,last = YEARS[era]
    start = datetime(begin-1,1,1)
    issue = [start+timedelta(hours=3*i) for i in range(len(models))]
    check(all(r["issue_utc"]==fmt(t) and r["target_utc"]==fmt(t+timedelta(days=1))
              for t,r in zip(issue,models)),"Hours not sequential")
    index = {x:i for i,x in enumerate(issue)}
    d = np.array([(x-datetime(1970,1,1)).days for x in issue])
    hours = np.array([clock(v)-origin for v in issue])
    y = obs[hours+24,0]
    available = np.isfinite(obs[hours[:,None]-np.arange(2,26)[None,:]]).all(axis=(1,2))
    tree = np.array([float(r["strict"] or "nan") for r in models])
    ridge = np.array([float(r["ridge"]) for r in models])
    check(np.array_equal(available,np.isfinite(tree)), "Input mask")
    er = np.square(ridge-y)
    et = np.square(tree-y)
    ep = np.square(obs[hours-2,0]-y)
    check(np.isfinite(er).all() and np.isfinite(ep).all(),"Missing index")
    select = lambda x:"T" if x is not None and x < -TOL else "R"
    groups = defaultdict(list)
    views = []
    for year in range(begin,last+1):
        for quarter in (1,2,3,4):
            test = datetime(year,3*quarter-2,1)
            stop = min(datetime(last,12,31),datetime(year+int(quarter==4),(3*quarter)%12+1,1))
            left, right = test-timedelta(days=365),test-timedelta(days=28)
            v = slice(index[left],index[right])
            w = slice(index[test],index.get(stop,len(issue)))
            prior = original.pop((era,year,quarter))
            check(len(er[v])==2696 and issue[v.stop-1]+timedelta(hours=26)<test-timedelta(days=27),
                  "Information set")
            views.append((year,quarter,test,stop,left,right,v,w,prior))
    for (pct,days,phase),served in planned(d,available):
        meta = dict(era=era,pct=pct,days=days,phase=phase)
        count = served.shape[0]
        b = np.where(served,et,ep)
        rc = np.where(served,et,er)
        for year,quarter,test,stop,left,right,v,w,prior in views:
            tag = (era,year,quarter,pct,days,phase)
            active = served[:,v]
            mass = float(active.sum()/count)
            direct = float(np.broadcast_to(et[v]-er[v],active.shape)[active].mean()) if mass else None
            service = float(b[:,v].mean()-er[v].mean())
            control = float(rc[:,v].mean()-er[v].mean())
            check(abs(control-(direct or 0.)*mass/2696)<1.e-8,"Ridge control")
            cd,sw,sc = select(direct),select(service),select(control)
            if pct==0:
                check((cd,sw)==(prior["common"],prior["service"]),"Original selection")
            cf = dict(**meta,year=year,quarter=quarter,valid_first=fmt(left),
                      valid_last=fmt(right-timedelta(hours=3)),test_first=fmt(test),
                      test_last=fmt(stop-timedelta(hours=3)),available=int(available[v].sum()),
                      delivered=mass,common_gap_mse=direct,service_gap_mse=service,
                      control_gap_mse=control,common=cd,service=sw,ridge_control=sc)
            matches(choices.pop(tag),cf,stat)
            u,z = float(b[:,w].mean()),float(er[w].mean())
            def mse(k):
                return u if k=="T" else z
            known = dict(**meta,year=year,quarter=quarter,n=len(er[w]),initial=int(available[w].sum()),
                         delivered=float(served[:,w].sum()/count),empty=int(mass==0),
                         control_change=int(sc!=cd),common_change=int(cd!=prior["common"]),
                         service_change=int(sw!=prior["service"]),common=cd,service=sw,
                         unchanged=prior["service"],common_mse=mse(cd),service_mse=mse(sw),
                         unchanged_mse=mse(prior["service"]),fixed_t_mse=u,fixed_r_mse=z,
                         oracle_mse=min(u,z))
            matches(scores.pop(tag),known,stat)
            groups[pct,days,phase].append(known)
    def annual(rows):
        m = np.array([[r["n"],r["n"]*r["service_mse"],r["n"]*r["common_mse"]] for r in rows])
        return m.reshape(-1,4,3).sum(axis=1)
    base = summarize(groups[0,0,0])
    old = old_summary.pop((era,))
    for k,h in (("gap","gap"),("common","common"),("service","service"),
                ("fixed_t","always_t"),("fixed_r","always_r"),("n","n"),
                ("different","disagreements"),("affected","affected")):
        check(abs(base[k]-float(old[h]))<1.e-8, "Original summary")
    first = annual(groups[0,0,0])
    results = {}
    for (pct,length,phase),rows in groups.items():
        result = summarize(rows)
        results[pct,length,phase] = result
        intervals = resample(annual(rows),first) if not length else {k:None for k in resample([],[])}
        target = dict(era=era,pct=pct,days=length,phase=phase,**result,
                      change=result["gap"]-base["gap"],**intervals)
        matches(totals.pop((era,pct,length,phase)),target,stat)
    for pct in (25,50,75):
        for length in (4,28):
            items = [results[pct,length,i] for i in range(length)]
            gaps = [r["gap"] for r in items]
            result = summarize([r for h in range(length) for r in groups[pct,length,h]])
            for k in ("common","service","unchanged","fixed_t","fixed_r"):
                check(abs(np.mean([v[k]**2 for v in items])-result[k]**2)<1.e-7,"Pooling")
            for k in ("fixed_t","fixed_r","coverage","unchanged"):
                check(abs(results[pct,0,0][k]-result[k])<1.e-8,"Balanced exposure")
            target = dict(era=era,pct=pct,days=length,**result,change=result["gap"]-base["gap"],
                          negative=sum(g<0 for g in gaps),minimum=min(gaps),maximum=max(gaps),
                          median=float(np.median(gaps)))
            matches(pooled.pop((era,pct,length)),target,stat)


def main(a):
    receipt = data(a.out/"scores.json")
    seal = data(a.out/"choice-seal.json")
    check(receipt["plan"]==seal["plan"]==PLAN and receipt["seal"]==digest(a.out/"choice-seal.json")
          and seal["sha256"]==digest(a.out/"choices.csv") and seal["created_utc"]<=receipt["created_utc"],
          "Changed decision seal")
    for key,h in receipt["outputs"].items():
        check(digest(a.out/key)==h,"Changed results")
    def book(path,keys,n):
        rows = read(path)
        records = {(r["era"],*(int(r[k]) for k in keys.split())):r for r in rows}
        check(len(records)==len(rows)==n,"Duplicate or missing key")
        return records
    detail = "year quarter pct days phase"
    tables = [book(a.out/"choices.csv",detail,9200),book(a.out/"quarters.csv",detail,9200),
              book(a.out/"comparisons.csv","pct days phase",300),book(a.out/"rotations.csv","pct days",18),
              book(a.run/"decision/choices.csv","year quarter",92),book(a.run/"decision/summary.csv","",3)]
    stats = dict(fields=0,max_discrepancy=0.)
    for era in YEARS:
        check_panel(a,era,tables,stats)
    check(not any(tables),"Residual rows")
    save(a.out/"checks.json",dict(status="passed",plan=PLAN,choices=9200,test_quarters=9200,
         independent_mask_checks=3*3*2,**stats,inputs_sha256=digest(a.out/"scores.json"),
         files={**receipt["outputs"],"choices.csv":seal["sha256"]}))
    print("Verified all delivery tests.",stats)


if __name__=="__main__":
    main(cli(__doc__))
