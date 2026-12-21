"""Freeze the analytic and phase-specific Dst choices before evaluating delivery losses."""
import numpy as np

from files import (PLAN, BENCH, EPS, check, cli, data, designs, digest, inputs, now, quarterly,
                   read, retention, save, stamp, write)


def select(t,x,r,origin,series,q):
    valid = (t>=q-365*24) & (t<q-28*24)
    tv = t[valid]
    check(len(tv)==2696 and tv[-1]+26<q-27*24 and stamp(0)=="1970-01-01T00:00:00Z",
          "Issue clock and embargo")
    pos = tv-origin
    check(pos.min()>=2 and pos.max()+24<len(series),"Unavailable outcome")
    py, y = series[pos-2],series[pos+24]
    tree, ridge = x[valid],r[valid]
    check(np.isfinite([y,py,ridge]).all() and not np.isinf(tree).any(),"Invalid input")
    available = np.isfinite(tree)
    tc = np.where(available,(tree-y)**2,0.)
    rc,pc = (ridge-y)**2,(py-y)**2
    decisions = []
    choose = lambda gap: "T" if gap is not None and gap < -EPS else "R"
    for pct,days,phase in designs():
        keep = available*retention(tv,pct,days,phase)
        n = float(keep.sum())
        common = float(np.mean(tc[available]-rc[available])) if not days and n else (
                 float(keep@(tc-rc)/n) if n else None)
        fallback = float(np.mean(keep*tc+(1.-keep)*pc-rc))
        control = float(np.mean(keep*tc+(1.-keep)*rc-rc))
        check(abs(control-(common or 0.)*n/len(tv)) < 1.e-8, "Ridge control")
        if choose(control)!=choose(common):
            check(min(abs(control),abs(common or 0.))<=EPS,"Tie rule")
        decisions.append(dict(pct=pct,days=days,phase=phase,available=int(available.sum()),
                              delivered=n,common_gap_mse=common,service_gap_mse=fallback,
                              control_gap_mse=control,common=choose(common),service=choose(fallback),
                              ridge_control=choose(control)))
    return decisions


def main(a):
    a.out.mkdir(exist_ok=False,parents=True)
    path = a.run/"decision/choices.csv"
    prior = read(path)
    check(digest(path)==data(a.run/"decision/choice-seal.json")["choices"],"Original decisions")
    out = []
    n = 0
    for era in BENCH:
        t,x,r,origin,y = inputs(a,era)
        for year,quarter,q,end in quarterly(era):
            k,cut = np.searchsorted(t,q),q-origin-27*24
            choices = select(t[:k],x[:k],r[:k],origin,y[:cut],q)
            # No test issues or values should enter. Also contaminate the embargo.
            xx,rr,yy = x.copy(),r.copy(),y.copy()
            xx[k:],rr[k:],yy[cut:] = np.inf,np.inf,np.inf
            check(select(t,xx,rr,origin,yy,q)==choices,"Future values changed selections")
            meta = dict(era=era,year=year,quarter=quarter,valid_first=stamp(q-365*24),
                        valid_last=stamp(q-28*24-3),test_first=stamp(q),test_last=stamp(end-3))
            row = prior[n]
            check(all(row[k]==str(v) for k,v in meta.items()) and
                  int(row["common_n"])==choices[0]["available"] and
                  all(row[k]==choices[0][k] for k in ("common","service")), "p=0 disagreement")
            for c in choices:
                check((c["days"] or c["common"]==row["common"]), "Common changed at constant rate")
                out.append(dict(**meta,**c))
            n += 1
    check(len(prior)==n==92 and len(out)==9200,"Missing design")
    write(a.out/"choices.csv",out)
    save(a.out/"choice-seal.json",dict(plan=PLAN,source=digest(path),created_utc=now(),
         original=n,choices=len(out),future_checks=len(out),sha256=digest(a.out/"choices.csv")))
    print("Sealed 9,200 decisions. All original choices and future-value checks passed.")


if __name__=="__main__":
    main(cli(__doc__))
