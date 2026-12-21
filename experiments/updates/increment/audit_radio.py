"""Check D6 summaries, substitutions and all simultaneous bands independently."""
from argparse import ArgumentParser
from collections import defaultdict
from datetime import date, datetime, timedelta
import json
from pathlib import Path

import numpy as np

from review import Reviewer, by, check, draws, rows, verify_bands

DAYS = [date(2024,1,1)+timedelta(days=i) for i in range(1004)]
YEAR = np.array([d.year for d in DAYS])
LEADS = [21,45,69]
PANEL = "target_utc lead decision_utc"
TESTS = [f"{h}_{x}_plus-vs-{x}" for x in "HP" for h in (LEADS if x=="H" else LEADS[:2])]
STRESS = [f"{h}_{x}_plus-vs-{x}" for x in "GQ" for h in (LEADS if x=="G" else LEADS[:2])]
AUX = ([s.replace("_plus","_"+q) for q in ("innovation","copy") for s in TESTS]
       + [f"{h}_S_plus-vs-S" for h in LEADS])
MORE = (STRESS+[s.split("-vs-")[0]+"-vs-"+b for b in ("trend","x","half") for s in TESTS+STRESS]
        + [f"{h}_f-vs-x" for h in LEADS])


def date_mask(period):
    return np.ones(1004,dtype=bool) if period=="all" else YEAR == int(period)


def split(tag):
    left, right = tag.split("-vs-")
    h, new = left.split("_",1)
    return int(h), new, right


def issue_date(t,h):
    return t-timedelta(days=(h+3)//24)


def material(data, directory, frozen, level):
    old = by(rows(frozen/"predictions.csv"),PANEL)
    extra = by(rows(level/"translated.csv"),PANEL)
    check(len(old)==len(extra)==3012,"Forecast keys")
    actual = {r["date"]:int(r["flux"]) for r in rows(data/"daily.csv")
              if r["primary"]=="1" and r["date"] >= "2023-01-01"}
    menu = by(rows(directory/"menu.csv"),PANEL)
    abs_loss, support, settings = {}, {}, {}
    for h in LEADS:
        points = []
        for t in DAYS:
            u = issue_date(t,h)
            k = (str(t)+"T20:00:00Z",str(h),str(u)+"T23:00:00Z")
            r = menu[k]
            p = {s:float(v) for s,v in {**old[k],**extra[k]}.items() if s not in PANEL.split()}
            p["trend"] = p["x"]
            if int(r["pair"]):
                p["trend"] -= int(r[f"lag{(t-u).days}"])/2
            points.append(p)
            settings[t,h] = (k,r,p)
        for s in points[0]:
            abs_loss[h,s] = np.abs([q[s]-actual[str(t)] for t,q in zip(DAYS,points,strict=True)])
        a = [settings[t,h][1] for t in DAYS]
        pair = np.array([x["pair"]=="1" for x in a])
        prior = np.array([x["old1_absent"]=="0" or x["old2_absent"]=="0" for x in a])
        support[h] = dict(calendar=np.ones(1004,bool),pair=pair,both=prior&pair,prior=prior)
    return actual,abs_loss,support,settings


def check_support(audit,actual,support,settings,table):
    check(len(by(table,"period lead"))==12,"Support")
    for r in table:
        h = int(r["lead"])
        mask = date_mask(r["period"])
        eligible = support[h]["pair"] & mask
        paired = [(d, settings[d,h][1]) for d,g in zip(DAYS,eligible,strict=True) if g]
        changes = sum(int(s["x"]) != actual[str(issue_date(t,h))] for t,s in paired)
        flags = {i:sum(int(r[i]) for _,r in paired) for i in paired[0][1] if i.endswith("_absent")}
        audit.test("support",r,scheduled=mask.sum(),pair=len(paired),prior=(mask&support[h]["prior"]).sum(),
                   both=(mask&support[h]["both"]).sum(),revised=changes,**flags)


def score_tables(audit,support,loss,base,stress):
    for role,table,n in [("regular",rows(base/"comparisons.csv"),552),
                         ("stress",rows(stress/"scores.csv"),424),
                         ("identity",rows(base/"identity.csv"),56)]:
        check(len(by(table,"contrast sample period"))==n, "Score rows")
        for r in table:
            h,left,right = split(r["contrast"])
            ok = date_mask(r["period"]) & support[h][r["sample"]]
            x,y = loss[h,left][ok],loss[h,right][ok]
            b,c = np.mean(x),np.mean(y)
            sx,sy = np.linalg.norm(x)/np.sqrt(len(x)),np.linalg.norm(y)/np.sqrt(len(y))
            if role=="regular":
                audit.test(role,r,lead=h,update=left,base=right,n=len(x),update_mae=b,
                           base_mae=c,mae=b-c,pct=(b/c-1)*100,update_rmse=sx,base_rmse=sy,rmse=sx-sy,
                           improved=(x<y).sum(),worse=(x>y).sum(),tied=(x==y).sum())
            elif role=="stress":
                audit.test(role,r,n=len(x),new=b,base=c,diff=b-c,pct=(b/c-1)*100,rmse_new=sx,rmse_base=sy)
            else:
                raw,latest = loss[h,"f"][ok].mean(),loss[h,"x"][ok].mean()
                audit.test(role,r,n=len(x),f_minus_x=raw-latest,new_minus_f=b-raw,base_minus_x=c-latest,
                           increment=b-c)
    for kind, table, tags in [("deletions",rows(base/"deletions.csv"),TESTS),
                              ("influence",rows(stress/"influence.csv"),MORE+TESTS)]:
        check({r["contrast"] for r in table}==set(tags) and len(table)==len(tags),"Deletion set")
        for r in table:
            h,left,right = split(r["contrast"])
            delta = loss[h,left]-loss[h,right]
            years = {f"without_{t}":np.mean(delta[t!=YEAR]) for t in (2024,2025,2026)}
            lo = float(np.delete(delta,delta.argmax()).mean())
            hi = float(np.delete(delta,delta.argmin()).mean())
            if kind=="deletions":
                audit.test(kind,r,all=float(delta.mean()),delete_day_low=lo,delete_day_high=hi,**years)
            else:
                audit.test(kind,r,all=float(delta.mean()),delete_min=lo,delete_max=hi,
                           best_day=str(DAYS[delta.argmin()]),worst_day=str(DAYS[delta.argmax()]),**years)


def inference(audit,loss,base,stress,support):
    a,b,c = rows(base/"intervals.csv"),rows(stress/"intervals.csv"),rows(support/"origin.csv")
    check((len(a),len(b),len(c))==(72,188,112),"Band counts")
    for unit in ("day","origin_day"):
        for width in (28,56):
            by_lead = {}
            universe = set()
            for h in LEADS:
                blocks = defaultdict(list)
                for i,t in enumerate(DAYS):
                    if unit == "origin_day":
                        t = max(issue_date(t,h), DAYS[0])
                    group = (t.year, (t.toordinal()-date(t.year,1,1).toordinal())//width)
                    blocks[group].append(i)
                    universe.add(group)
                by_lead[h] = blocks
            order = sorted(universe)
            w = draws([len([u for u in order if u[0]==k]) for k in (2024,2025,2026)],141464)
            values,boots = {}, {}
            for tag in TESTS+AUX+MORE:
                h,left,right = split(tag)
                diff = loss[h,left]-loss[h,right]
                groups = [by_lead[h][k] for k in order]
                means = np.array([diff[ix].sum() for ix in groups])
                sizes = np.array(list(map(len, groups)))
                values[tag] = diff.mean()
                boots[tag] = w@means/(w@sizes)
            groups = ([(a,"increments",TESTS),(a,"controls",AUX),(a,"all",TESTS+AUX),
                       (b,"stress",MORE),(b,"combined",TESTS+AUX+MORE)]
                      if unit=="day" else [(c,"origin",TESTS+AUX+MORE)])
            for table,code,keys in groups:
                verify_bands(audit,table,{k:values[k] for k in keys},{k:boots[k] for k in keys},
                             code,width,unit,"bands_"+code)


def level_summary(audit, views, frozen, level, tables):
    initial = json.loads((frozen/"estimates.json").read_bytes())
    equiv = json.loads((level/"offsets.json").read_bytes())
    def slope(m, field):
        k = m["names"].index(field)
        return m["coef"][k]/m["scale"][k]
    check(len(by(tables,"year lead"))==9,"Missing shift controls")
    for r in tables:
        key = r["year"]+"-"+r["lead"]
        x,y = [np.array([int(row["x"]) for row in rows(views/key/fn) if row["pair"]=="1"])
               for fn in ("train.csv","test.csv")]
        first = initial[key]
        audit.test("levels",r,train_n=len(x),test_n=len(y),train_mean=x.mean(),train_sd=x.std(),
                   test_mean=y.mean(),test_sd=y.std(),H_x=slope(first["H"],"x"),
                   H_plus_x=slope(first["H_plus"],"x"),H_step=slope(first["H_plus"],"step"),
                   G_step=slope(equiv[key]["G_plus"],"step"))


def messages(data):
    all_docs = rows(data/"documents.csv")
    rsga = {v["origin"]:v["issued_utc"] for v in all_docs if v["kind"]=="RSGA" and v["status"]=="ready"}
    records = {v["doc"]:v for v in all_docs if v["kind"]=="DAYPRE" and v["status"]=="ready"}
    day = defaultdict(list)
    for spot in rows(data/"values.csv"):
        doc = spot["doc"]
        if doc in records and spot["flux"] and int(spot["flux"]) > 0:
            m = records[doc]
            check(m["eligible_utc"]==max(m["issued_utc"],m["archive_utc"])[:-3]+"59Z","Transmission")
            day[spot["date"]].append((m["issued_utc"],m["archive_utc"],doc,m["eligible_utc"],
                                      m["origin"],int(spot["flux"])))
    return rsga,day


def routes(audit,data,actual,inputs,level,stress,support):
    rsga,report = messages(data)
    trace = by(rows(stress/"routes.csv"),"route lead target")
    check(len(trace)==6024,"Missing routes")
    forecasts = json.loads((level/"offsets.json").read_bytes())
    series,screened = {},{}
    for rule in ("available","earlier_print"):
        for h in LEADS:
            for t in DAYS:
                key,r,vals = inputs[t,h]
                y = actual[str(t)]
                start = str(issue_date(t,h))
                f,x = int(vals["f"]),int(vals["x"])
                valid = int(r["pair"])
                issue = rsga[start] if valid else ""
                eligible = sorted([z for z in report[str(t)] if z[3] <= key[2] and
                                   (rule=="available" or z[0]<issue)],key=lambda z:z[:2],reverse=True)
                def select(seq):
                    if not seq:
                        return None
                    best = [z for z in seq if z[:2]==seq[0][:2]]
                    if len({v[5] for v in best}) > 1:
                        return None
                    return min(best,key=lambda z:z[2])
                wire = select(eligible)
                use = bool(valid and wire)
                st = "no_pair" if not valid else "absent" if not wire else "equal" if f==wire[5] else "different"
                same,orig = int(use and wire[0]==issue),int(use and wire[4]==start)
                raw = wire[5] if use else x
                new = dict(direct=f,G_plus=vals["G_plus"],Q_plus=vals["Q_plus"])
                prev = dict(direct=raw)
                coeff = forecasts[f"{t.year}-{h}"]
                for label in ("G_plus","Q_plus"):
                    cf = coeff[label]
                    i = cf["names"].index("step")
                    # A single changed field in a linear model has a closed-form contribution.
                    alt = vals[label]+(raw-f)*cf["coef"][i]/cf["scale"][i]
                    prev[label] = alt if use else vals[label[0]]
                line = trace[rule,str(h),str(t)]
                audit.test("routes",line,stop=key[2],issue=issue,status=st,daypre=wire[2] if wire else "",
                           daily_print=wire[0] if wire else "",eligible=wire[3] if wire else "",
                           same_issue=same,same_origin=orig,x=x,f=f,daily=wire[5] if wire else "",**prev,
                           **{"rsga_"+p:q for p,q in new.items()})
                series[rule,h,t] = (st,same,orig,int(wire is not None),
                                    {k:(abs(v-y),abs(prev[k]-y)) for k,v in new.items()})
                if rule=="available":
                    screened_item = select([z for z in eligible if 50<=z[5]<1000])
                    alt = screened_item[5] if screened_item and valid else x
                    change = int(wire!=screened_item)
                    screened[h,t] = np.array([valid,int(valid and not 50<=f<1000),change,valid*change,
                                               valid*change*int(screened_item is not None),
                                               abs(f-y)-abs(raw-y),abs(f-y)-abs(alt-y)])
    parts = rows(stress/"route_parts.csv")
    check(len(by(parts,"period route lead arm group"))==320, "Missing route components")
    for r in parts:
        subset = [series[r["route"],int(r["lead"]),t]
                  for t,m in zip(DAYS,date_mask(r["period"]),strict=True) if m]
        chosen = [p for p in subset if r["group"]=="all" or p[0]==r["group"]]
        new = [q[4][r["arm"]][0] for q in chosen]
        old = [q[4][r["arm"]][1] for q in chosen]
        total = sum(new)-sum(old)
        audit.test("parts",r,calendar=len(subset),n=len(chosen),has_daily=sum(p[3] for p in chosen),
                   same_issue=sum(p[1] for p in chosen),same_origin=sum(p[2] for p in chosen),
                   rsga_mae=float(np.mean(new)) if new else "",other_mae=float(np.mean(old)) if old else "",
                   sum_sfu=float(total),part_sfu=float(total/len(subset)))
    items = rows(support/"screen.csv")
    check(len(by(items,"period lead"))==12,"Missing sensitivity")
    for r in items:
        seq = [screened[int(r["lead"]),t] for t,k in zip(DAYS,date_mask(r["period"]),strict=True) if k]
        x = np.sum(seq,axis=0)
        audit.test("screen",r,n=len(seq),pair=x[0],rsga_screened=x[1],daypre_changed=x[2],
                   changed_on_pair=x[3],reselected_on_pair=x[4],raw_sum=x[5],screened_sum=x[6],
                   raw=x[5]/len(seq),screened=x[6]/len(seq))


def run(data,menu,views,frozen,level,base,stress,support):
    a = Reviewer()
    actual,loss,availability,settings = material(data,menu,frozen,level)
    check_support(a,actual,availability,settings,rows(base/"support.csv"))
    score_tables(a,availability,loss,base,stress)
    level_summary(a,views,frozen,level,rows(stress/"levels.csv"))
    inference(a,loss,base,stress,support)
    routes(a,data,actual,settings,level,stress,support)
    return a.report()


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("data","menu","views","frozen","level","base","stress","support","out"):
        p.add_argument(arg,type=Path)
    x = p.parse_args()
    report = run(x.data,x.menu,x.views,x.frozen,x.level,x.base,x.stress,x.support)
    with x.out.open("x",encoding="ascii",newline="\n") as f:
        json.dump(report,f,indent=2,sort_keys=True,allow_nan=False)
        f.write("\n")
    print(report)
