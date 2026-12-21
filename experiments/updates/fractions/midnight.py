"""First-edition midnight routing. No verification files are opened."""
from pathlib import Path
import sys, argparse
from collections import Counter, defaultdict
from datetime import timedelta
sys.path.insert(0, str(Path(__file__).resolve().parent))
from issue import (HERE, DATES, DAY, HOUR, PERIODS, EVENING, stamp, inputs,
                   checked, rows, need, parse, select, status, save, sha, write_ledger)

TDF = (1,2,4,5)
CAP = {72:0,48:3,24:6}
SOURCES = {"PRE_TDF":("DAYPRE","DAYTDF"), "PRE":("DAYPRE",), "TDF":("DAYTDF",),
           "DSF_TDF":("DAYDSF","DAYTDF")}
LAGS = (3000,2850,2130,1560,1410,690,120)


def candidates(main):
    def read(key):
        return rows(checked(main,"experiments/"+key,inputs()["main"]))

    data = defaultdict(dict)
    def insert(day,k,p,nominal,printed,wire,value,identifier):
        if day<DATES[0] or day>DATES[-1]:
            return
        need(day-timedelta(minutes=LAGS[k])==nominal and
             (k in TDF)==(p=="DAYTDF"), "Misaligned source")
        need(0<=int(value)<=100 and k not in data[day,p], "Repeated or invalid probability")
        data[day,p][k] = (max(parse(printed),parse(wire)),nominal,int(value),identifier)
    for r in read("decade/messages.csv"):
        if r["state"]=="chosen" and r["radio"]=="ok":
            t=parse(r["scheduled_utc"])
            for n in (1,2):
                y=t.replace(hour=0,minute=0)+n*DAY
                if y.year<=2022:
                    insert(y, (1 if n==2 else 4)+int(t.hour==12), "DAYTDF",t,
                           r["issued_utc"],r["wmo_utc"],r["r3_day"+str(n)],r["member"])
    for r in read("flare/forecasts.csv"):
        if r["archive"]=="iem" and r["state"]=="ok":
            insert(parse(r["target_utc"]),TDF[int(r["cycle"])],"DAYTDF",parse(r["scheduled_utc"]),
                   r["issued_utc"],r["archive_utc"],r["r3_pct"],r["message"])
    by=defaultdict(list)
    for r in read("evening/editions.csv"):
        if r["state_x"]!="absent":
            by[r["product"],parse(r["nominal_utc"])].append(r)
    support=Counter()
    for (p,t),group in sorted(by.items()):
        need(p in ("DAYDSF","DAYPRE") and t.hour==22, "Evening file")
        first=min(max(r["wmo_utc"],r["issued_utc"])for r in group)
        g=[r for r in group if max(r["wmo_utc"],r["issued_utc"])==first]
        if len({(r["x1"],r["x2"],r["x3"]) for r in g})>1:
            continue
        q=min(g,key=lambda r:(r["wmo_utc"],r["issued_utc"],r["sha256"],int(r["occurrence"])))
        need(q["state_x"]=="first","Edition precedence")
        support[p]+=1
        for n in (1,2,3):
            insert(t.replace(hour=0)+n*DAY,3*(3-n),p,t,q["issued_utc"],q["wmo_utc"],q["x"+str(n)],
                   q["member"]+"#"+q["sha256"]+"#"+q["occurrence"])
    need(support=={"DAYDSF":2,"DAYPRE":4867}, "Edition counts")
    return data


def make(main):
    data=candidates(main)
    for day in DATES:
        era=next(s for s,(a,b)in PERIODS.items()if a<=day.year<=b)
        for name,src in SOURCES.items():
            pool = {k:v for p in src for k,v in data[day,p].items()}
            for h,l in ((72,48),(48,24),(72,24)):
                due=day+DAY-l*HOUR
                j=select(pool,due,CAP[l],False)
                def desc(q):
                    if q<0:
                        return "-"
                    return EVENING[q]+"/"+stamp(pool[q][0])+"/"+pool[q][3]
                for rule,when in (("cap",due),("own",day+DAY-h*HOUR)):
                    i=select(pool,when,CAP[h],False)
                    need(i<=j and when<=due<=day and (j<0 or pool[j][0]<due), "Deadline order")
                    code=f"{name}.{h}_{l}.{rule}"
                    yield ("X",code,day.date().isoformat(),era,stamp(due),desc(i),
                           desc(j) if j!=i else "-",status(i>=0,i!=j),
                           str(pool[i][2] if i>=0 else 5),str(pool[j][2] if j>=0 else 5),1,
                           "direct" if i==CAP[h] and j==CAP[l] else "other")


def issue(main,out):
    out.mkdir(parents=True)
    report={"source":sha(HERE/"midnight.py"),"followup":sha(HERE/"FOLLOWUP.md"),
            "cases":write_ledger(out/"midnight.csv",make(main))}
    save(out/"midnight.json",report)
    print(report)


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("main",type=Path)
    ap.add_argument("out",type=Path)
    issue(**vars(ap.parse_args()))
