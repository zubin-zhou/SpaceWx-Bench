"""Score the fixed validation choices under the announced forecast delivery interventions."""
from collections import defaultdict
import numpy as np

from files import (PLAN, BENCH, EPS, check, cli, data, designs, digest, inputs, now, quarterly,
                   read, retention, save, stamp, write)


LOSSES = ("common","service","unchanged","fixed_t","fixed_r","oracle")


def score_panel(a,era,book):
    t,x,r,start,values = inputs(a,era)
    y,py = values[t-start+24],values[t-start-2]
    ok = np.isfinite(x)
    direct = np.where(ok,(x-y)**2,0.)
    persist, ridge = (py-y)**2,(r-y)**2
    check(np.isfinite([direct,persist,ridge]).all(),"Nonfinite losses")
    rows = []
    for year,quarter,q,end in quarterly(era):
        ix = (t>=q) & (t<end)
        n = int(ix.sum())
        check(n==(end-q)//3,"Test clock")
        prior = book[era,year,quarter,0,0,0]
        for pct,days,phase in designs():
            record = book.pop((era,year,quarter,pct,days,phase))
            check(record["test_first"]==stamp(q) and record["test_last"]==stamp(end-3),"Test key")
            use = ok[ix]*retention(t[ix],pct,days,phase)
            losses = dict(T=float((use*direct[ix]+(1.-use)*persist[ix]).mean()),
                          R=float(ridge[ix].mean()))
            common,service = record["common"],record["service"]
            picks = dict(common=common,service=service,unchanged=prior["service"],
                         fixed_t="T",fixed_r="R",oracle=min(losses,key=losses.get))
            rows.append(dict(era=era,year=year,quarter=quarter,pct=pct,days=days,phase=phase,
                             n=n,initial=int(ok[ix].sum()),delivered=float(use.sum()),
                             empty=int(float(record["delivered"])==0.),
                             control_change=int(record["ridge_control"]!=common),
                             common_change=int(common!=prior["common"]),
                             service_change=int(service!=prior["service"]),
                             **{k:picks[k] for k in ("common","service","unchanged")},
                             **{k+"_mse":losses[picks[k]] for k in LOSSES}))
    return rows


def totals(rows):
    n = sum(r["n"] for r in rows)
    def total(key):
        return sum(r[key] for r in rows)
    different = [r for r in rows if r["common"]!=r["service"]]
    scores = {k:float(np.sqrt(sum(r[k+"_mse"]*r["n"] for r in rows)/n)) for k in LOSSES}
    return dict(quarters=len(rows),n=n,initial=total("initial"),delivered=total("delivered"),
                coverage=total("delivered")/n,empty=total("empty"),control_change=total("control_change"),
                common_change=total("common_change"),service_change=total("service_change"),
                common_t=sum(r["common"]=="T" for r in rows),service_t=sum(r["service"]=="T" for r in rows),
                different=len(different),affected=sum(r["n"] for r in different),
                service_wins=sum(r["service_mse"]-r["common_mse"] < -EPS for r in different),
                common_wins=sum(r["common_mse"]-r["service_mse"] < -EPS for r in different),
                **scores,gap=scores["service"]-scores["common"],
                vs_unchanged=scores["service"]-scores["unchanged"])


def annual(rows):
    by = defaultdict(list)
    for r in rows:
        by[r["year"]].append([r["n"],r["n"]*r["service_mse"],r["n"]*r["common_mse"]])
    return np.array([np.sum(by[y],axis=0) for y in sorted(by)])


def uncertainty(rows,base):
    a,b = annual(rows),annual(base)
    check(np.array_equal(a[:,0],b[:,0]), "Annual membership")
    n = len(a)
    def gap(arr):
        size,m1,m2 = arr.sum(axis=1).T
        return np.sqrt(m1/size)-np.sqrt(m2/size)
    out = {}
    for tag,block in (("year",1),("two",2),("omit",0)):
        if block:
            rng = np.random.default_rng(314159)
            starts = rng.integers(n,size=(10000,(n+block-1)//block))
            ix = ((starts[:,:,None]+np.arange(block))%n).reshape(10000,-1)[:,:n]
        else:
            ix = np.array([np.delete(np.arange(n),i) for i in range(n)])
        g,old = gap(a[ix]),gap(b[ix])
        for key,values in (("gap",g),("change",g-old)):
            low,high = np.quantile(values,[.025,.975] if block else [0.,1.]) if n>=5 else (None,None)
            out[key+"_"+tag+"_lo"] = low
            out[key+"_"+tag+"_hi"] = high
    return out


def combine(era,rows):
    groups = defaultdict(list)
    for r in rows:
        groups[r["pct"],r["days"],r["phase"]].append(r)
    by_scenario = []
    rotations = []
    baseline = groups[0,0,0]
    ref = totals(baseline)
    gaps = defaultdict(list)
    intervals = tuple(uncertainty(baseline,baseline))
    for pct,days,phase in designs():
        block = groups[pct,days,phase]
        result = totals(block)
        if days:
            extra = {k:None for k in intervals}
        else:
            extra = uncertainty(block,baseline)
        by_scenario.append(dict(era=era,pct=pct,days=days,phase=phase,**result,
                                change=result["gap"]-ref["gap"],**extra))
        if days:
            gaps[pct,days].append(result["gap"])
    for (pct,days),values in gaps.items():
        merged = totals([r for i in range(days) for r in groups[pct,days,i]])
        exact = totals(groups[pct,0,0])
        check(len(values)==days and merged["delivered"]==days*exact["delivered"] and
              all(abs(exact[k]-merged[k]) < 1.e-9 for k in ("fixed_t","fixed_r")), "Fixed services")
        rotations.append(dict(era=era,pct=pct,days=days,negative=sum(g<0. for g in values),
                         minimum=min(values),median=float(np.median(values)),maximum=max(values),
                         **merged,change=merged["gap"]-ref["gap"]))
    return by_scenario,rotations


def main(a):
    src = a.out/"choices.csv"
    seal = data(a.out/"choice-seal.json")
    check(seal["sha256"]==digest(src) and seal["plan"]==PLAN and
          seal["source"]==digest(a.run/"decision/choices.csv"),"Changed decision record")
    key = lambda d:(d["era"],*(int(d[k]) for k in ("year","quarter","pct","days","phase")))
    book = {key(r):r for r in read(src)}
    check(len(book)==seal["choices"]==9200,"All decisions must be unique")
    tables = dict(quarters=[],comparisons=[],rotations=[])
    for era in BENCH:
        rows = score_panel(a,era,book)
        stats,pooled = combine(era,rows)
        for k,v in zip(tables,(rows,stats,pooled)):
            tables[k].extend(v)
    check(not book and list(map(len,tables.values()))==[9200,300,18],"Missing scores")
    docs = {}
    for k,v in tables.items():
        path = a.out/(k+".csv")
        write(path,v)
        docs[path.name] = digest(path)
    save(a.out/"scores.json",dict(created_utc=now(),plan=PLAN,seal=digest(a.out/"choice-seal.json"),
                                  outputs=docs))
    print("Wrote all analytic and phase comparisons. Use check.py before interpreting them.")


if __name__=="__main__":
    main(cli(__doc__))
