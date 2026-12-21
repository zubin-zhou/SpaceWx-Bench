"""Construct the four-task decision records from forecast-only inputs.

Run issue.py before score.py. Never publish the D1/D3 decision ledger.
"""
import argparse
from collections import defaultdict, Counter
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path

HERE = Path(__file__).resolve().parent
PFX = "companions/updates/forecasts/registered/"
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
DATE = "%Y-%m-%dT%H:%M:%SZ"
ALPHA = datetime(2013, 1, 1)
DATES = tuple(ALPHA + j * DAY for j in range(5021))
PERIODS = {"2013-19": (2013, 2019), "2020-22": (2020, 2022),
           "2023-25": (2023, 2025), "2026-Q3": (2026, 2026)}
EVENING = ("E3", "M2", "P2", "E2", "M1", "P1", "E1")
FIELDS = "task comparison date group issue old new origin baseline offered aligned category".split()


def need(flag, msg):
    if not flag:
        raise ValueError(msg)


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def get(p):
    return json.loads(p.read_bytes())


def save(p, content):
    with p.open("x", encoding="utf8", newline="\n") as f:
        json.dump(content, f, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def rows(p):
    with p.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def parse(time):
    d = datetime.strptime(time, DATE)
    need(d.strftime(DATE) == time, "Malformed UTC time")
    return d


def stamp(time):
    return time.strftime(DATE)


def inputs():
    spec = HERE / "inputs.json"
    need(sha(spec) == "f51db900f2043e749cd86448ee4cb13774b230b8554ce93f37e3f89e1a2b3d86", "Input lock")
    lock = get(spec)
    need(sha(HERE / "DESIGN.md") == lock["design"], "Changed design")
    return lock


def checked(root, key, expected):
    need(key in expected and sha(root/key) == expected[key], "Changed input " + key)
    return root/key


def status(old, new):
    if not new:
        return "hold"
    return "replace" if old else "first"


def ahat(fit, value):
    return fit["intercept"] + (value - fit["mean"][0]) / fit["scale"][0] * fit["slopes"][0]


def sim_fields(registered, main, full):
    """Read only the pre-outcome ledger. A released input gap does not remove a test target."""
    lock = inputs()
    pred = checked(registered, "predictions.csv", lock["private"])
    ready = get(checked(full, PFX+"seal.json", lock["full"]))
    pfile = checked(full, PFX+"predictions.csv", lock["full"])
    manifest = get(checked(full, PFX+"projection.json", lock["full"]))
    need(ready["predictions"] == manifest["original_predictions_sha256"] == sha(pred), "Seal")
    need(manifest["public_predictions_sha256"] == sha(pfile), "Projection")
    windows = {v["orbit"]: (parse(v["start_utc"]), parse(v["end_utc"]))
               for v in rows(checked(main, "experiments/revision/orbits.csv", lock["main"]))}
    folds = {(r["task"], r["fold"], r["lead"]): r for r in ready["folds"]}
    days = {}
    counted = Counter()
    for m, shown in zip(rows(pred), rows(pfile), strict=True):
        if m["task"] == "Dst":
            continue
        need("truth" not in m and all(shown[k] == m[k] for k in shown if k != "ridge_update"), "Row projection")
        loc = m["task"]
        t = parse(m["issue_utc"])
        y = parse(m["target_utc"])
        h = int(m["lead"])
        group = m["group"]
        need(h in (24,48,72) and t + h*HOUR == y and t.hour == t.minute == t.second == 0, "Simulated lead")
        card = folds[loc, m["fold"], h]
        need(parse(card["last_ready"]) < parse(card["cutoff"]) <= t, "Feedback clock")
        q = {k: float(m[k]) if m[k] else None for k in ["strict","flex","base","current","constant","last"]}
        need(all(k is None or isfinite(k) for k in q.values()), "Non-finite forecast")
        need(q["strict"] is None or q["strict"] == q["flex"], "Gate")
        if loc == "Wind":
            need(m["fold"] == group == str(t.year) and card["source"] == loc, "Fold mismatch")
            need(q["flex"] is not None and ((q["strict"] is not None) == (m["gaps"] == "0")), "Wind gate")
            need(q["current"] == (float(shown["ridge_update"]) if shown["ridge_update"] else q["base"]), "Field projection")
        else:
            start,end = windows[group]
            need(start <= t-25*HOUR and y+HOUR <= end, "Orbit window")
            need(group.startswith(loc+"_") and t-25*HOUR >= parse(card["cutoff"]), "Orbit clock")
            need(loc != card["source"] and all(k.startswith(card["source"]+"_") for k in card["train_orbits"]), "Transfer")
            need(q["base"] == 400 and q["current"] == q["last"], "Transfer fallback")
            if q["flex"] is not None:
                need(abs(ahat(card["fit"],q["last"]) - q["flex"]) < 1e-9, "Transfer fit")
        key = (loc, y, h)
        need(key not in days, "Repeated target-lead")
        q.update(time=t, group=group, fit=card.get("fit"), magnetic=bool(shown["ridge_update"]))
        days[key] = q
        counted[loc,h] += 1
    need(counted == {(name,h): v for name,counts in (("Wind",(692,692,692)),("solo",(522,522,522)),
             ("psp",(818,807,796))) for h,v in zip((24,48,72),counts)}, "Roster")
    return days


def sim_rows(registered, main, full):
    days = sim_fields(registered,main,full)
    for (loc,y,h),q in sorted(days.items()):
        t, group = q["time"],q["group"]
        kind = ("complete" if q["strict"] is not None else
                "field" if loc=="Wind" and q["magnetic"] else "partial" if q["flex"] is not None else "no_last")

        def emit(name, a, b, old, new, earlier=None, eligible=True, category=kind):
            return (loc,name,y.date().isoformat(),group,stamp(t),
                    stamp(earlier) if earlier is not None and old else ("current" if old else "-"),
                    stamp(t) if new else "-",status(old,new),format(a,".17g"),format(b,".17g"),
                    int(eligible), category)
        if loc == "Wind":
            field = q["current"]
            yield emit("field_filled_"+str(h),field,q["flex"],True,True)
            yield emit("field_strict_"+str(h),field,q["strict"] if q["strict"] is not None else field,
                       True,q["strict"] is not None)
            yield emit("persist_field_"+str(h),q["base"],field,True,True)
            if h != 24:
                continue
            need((loc,y,48) not in days,"Wrong cadence")
        for lead in ([72] if loc=="Wind" else [k for k in (72,48) if k>h]):
            r = days.get((loc,y,lead))
            tag = str(lead)+"_"+str(h)
            if r:
                need(r["time"]<t and (loc=="Wind" or r["group"]==group),"Stale target")
            for gate in (["strict"] if loc=="Wind" else ["strict","flex"]):
                for backup in ("base","current"):
                    old = r is not None and r[gate] is not None
                    new = q[gate] is not None
                    a = r[gate] if old else q[backup]
                    b = q[gate] if new else a
                    yield emit(gate+"_"+backup+"_"+tag,a,b,old,new,r["time"] if old else None,r is not None)
            if loc=="Wind":
                old = r is not None and r["strict"] is not None
                a = r["strict"] if old else q["base"]
                for name,key in (("offer_field","current"),("offer_filled","flex")):
                    yield emit(name,a,q[key],old,True,r["time"] if old else None,r is not None)
            elif lead==72 and h==24 and r and r["flex"] is not None and q["flex"] is not None:
                # Compare inputs and prediction maps separately. Each hybrid is evaluated at t.
                u00,u11 = r["flex"],q["flex"]
                u01,u10 = ahat(r["fit"], q["last"]),ahat(q["fit"], r["last"])
                for name,x,z in (("read",u00,u01),("map",u00,u10),("both",u00,u11),
                                 ("read_last",u10,u11),("map_last",u01,u11)):
                    yield emit(name,x,z,True,True,r["time"] if name in ("both","map","read") else t)


def valid_report(when, nominal, at, inclusive):
    """Validate a whole-report choice against both the nominal and release clocks."""
    return nominal <= at and (when <= at if inclusive else when < at)


def select(opts,at,cap,inclusive):
    # Nominal precedence. A late prior issue may still be used at the later decision.
    found = [i for i,v in opts.items() if i<=cap and valid_report(v[0],v[1],at,inclusive)]
    return max(found,default=-1)


def messages(main):
    lock = inputs()
    def load(p):
        return rows(checked(main,"experiments/"+p,lock["main"]))

    tdf = {}
    for file in ("decade/messages.csv","kp/wire.csv"):
        for r in load(file):
            if r["state"] != "chosen":
                continue
            t = parse(r["scheduled_utc"])
            need(t not in tdf and t.hour in (0,12) and t.minute==30,"DAYTDF slot")
            tdf[t] = r
    later = {(parse(r["target_utc"]),int(r["cycle"])):r for r in load("flare/forecasts.csv") if r["archive"]=="iem"}
    need(len(later)==5476 and len(tdf)==6326,"Bulletin input counts")
    sets = defaultdict(list)
    for r in load("evening/editions.csv"):
        if r["product"]=="DAYDSF" and r["state_x"]!="absent":
            sets[parse(r["nominal_utc"])].append(r)
    dsf = {}
    for slot,records in sets.items():
        arrival = lambda r:max(r["issued_utc"], r["wmo_utc"])
        first = min(map(arrival,records))
        tied = [r for r in records if arrival(r)==first]
        if len({(r["x1"],r["x2"],r["x3"])for r in tied})>1:
            continue
        chosen = min(tied,key=lambda r:(r["wmo_utc"],r["issued_utc"],r["sha256"],int(r["occurrence"])))
        need(chosen["state_x"]=="first" and slot.hour==22, "Evening edition")
        dsf[slot] = chosen
    service = defaultdict(dict)
    for file in ("kp/data/updates.csv","kp/data-2026/updates.csv"):
        for r in load(file):
            u = parse(r["target_utc"])
            day = u.replace(hour=0)
            cycle = int(r["cycle"])
            need(u.hour%3==0 and u.hour not in service[day,cycle],"NCEI grid")
            service[day,cycle][u.hour] = r
    need(len(service)==5476,"NCEI slots")
    return tdf,later,dsf,service


def day_cases(main):
    tdf,later,dsf,ncei = messages(main)
    for day in DATES:
        kp,printed,old,radio = {},{},{},{}
        for j in range(4):
            slot = day - timedelta(minutes=2850 - 720*j)
            k = (1,2,4,5)[j]
            d = 2-j//2
            if day.year>=2023:
                group = [ncei[day,j][h] for h in range(0,24,3)]
                need(len({(v["file"],v["issued_utc"],v["scheduled_utc"])for v in group})==1 and
                     group[0]["scheduled_utc"]==stamp(slot), "NCEI file")
                if all(v["kp_thirds"] for v in group):
                    old[k] = (parse(group[0]["issued_utc"]),slot,
                              tuple(int(v["kp_thirds"]) for v in group),group[0]["file"])
                else:
                    need(not any(v["kp_thirds"]for v in group),"Partial NCEI day")
                q = later[day,j]
                need(q["scheduled_utc"]==stamp(slot) and (q["state"]=="absent")== (slot not in tdf),"Day link")
            if slot not in tdf:
                continue
            item = tdf[slot]
            release = parse(item["issued_utc"])
            wire = parse(item["wmo_utc"])
            v = tuple(int(item[f"day{d}_h{h:02d}"]) for h in range(0,24,3))
            need(min(v)>=0 and max(v)<=27,"Kp domain")
            if day.year<2023:
                pct = item["r3_day"+str(d)]
            else:
                need(q["message"]==item["member"] and q["archive_utc"]==item["wmo_utc"] and
                     q["issued_utc"]==item["issued_utc"], "Conflicting bulletin clocks")
                pct = q["r3_pct"]
            kp[k] = (max(release,wire),slot,v,item["member"])
            printed[k] = (release,slot,v,item["member"])
            if pct:
                radio[k] = (max(release,wire),slot,(int(pct),),item["member"])
        for k,delta in [(0,3),(3,2),(6,1)]:
            slot = day - timedelta(days=delta)+22*HOUR
            r = dsf.get(slot)
            if r:
                radio[k] = (max(parse(r["issued_utc"]),parse(r["wmo_utc"])),slot,
                            (int(r[f"x{delta}"]),),r["member"]+"#"+r["sha256"]+"#"+r["occurrence"])
        need(all(0<=v[2][0]<=100 for v in radio.values()), "Probability domain")
        twice = {k:v for k,v in radio.items() if k in (1,2,4,5)}
        region = next(label for label,(a,b)in PERIODS.items()if a<=day.year<=b)

        def pair(task, name, pool, deadline, early, final, edge=True):
            i = select(pool,deadline,early,edge)
            j = select(pool,deadline,final,edge)
            need(deadline<=day and i<=early<final and j>=i and (i==j or j>early),"Future slot")
            a = pool[i][2] if i>=0 else ((6,)*8 if task=="Kp" else (5,))
            b = pool[j][2] if j>=0 else a
            fmt = lambda q:" ".join(map(str,q))
            def who(k):
                return (EVENING[k]+"/"+stamp(pool[k][0])+"/"+pool[k][3]) if k>=0 else "-"
            return (task,name,day.date().isoformat(),region,stamp(deadline),who(i),who(j) if i!=j else "-",
                    status(i>=0,j!=i),fmt(a),fmt(b),1,"direct" if i==early and j==final else "other")

        for k,delta in ((2,2130),(4,1410),(5,690)):
            due = day-timedelta(minutes=delta-5)
            yield pair("Kp",EVENING[k],kp,due,2 if k==4 else k-1,k)
            yield pair("X",EVENING[k],twice,due,2 if k==4 else k-1,k)
        for slack in (0,60):
            yield pair("Kp","P1_grace"+str(slack),kp,day-timedelta(minutes=690-slack),4,5)
        if day.year>=2023:
            for label,copy in (("NCEI",old),("IEM",printed)):
                yield pair("Kp",label+"_printed",copy,day-timedelta(minutes=685),4,5)
        yield pair("X","48_24",radio,day,3,6,False)
        yield pair("X","72_48",radio,day-DAY,0,3,False)
        yield pair("X","72_24",radio,day,0,6,False)


def write_ledger(path, records):
    counts = Counter()
    keys = set()
    with path.open("x", encoding="utf8", newline="") as io:
        w = csv.writer(io,lineterminator="\n")
        w.writerow(FIELDS)
        for r in records:
            need(len(r)==len(FIELDS) and r[:3] not in keys, "Repeated case or field mismatch")
            keys.add(r[:3])
            counts[r[0]] += 1
            w.writerow(r)
    return dict(rows=dict(counts),sha256=sha(path))


def issue(main,out,registered=None,full=None):
    out.mkdir(parents=True)
    versions = {"inputs":sha(HERE/"inputs.json"),"source":sha(HERE/"issue.py")}
    if registered:
        versions["sim"] = write_ledger(out/"sim.csv", sim_rows(registered,main,full))
    versions["reports"] = write_ledger(out/"reports.csv", day_cases(main))
    save(out/"issued.json",versions)
    print("Sealed", versions)


if __name__=="__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("main", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--registered", type=Path)
    ap.add_argument("--full", type=Path)
    args=ap.parse_args()
    need(bool(args.full)==bool(args.registered),"Supply both private-run and main roots or neither")
    issue(args.main,args.out,args.registered,args.full)
