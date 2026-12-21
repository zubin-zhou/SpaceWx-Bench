"""Independent construction of matched services and grouped loss sums for Wind and transfer.

No released row contains an hourly observation, a copied persistence value or a joined truth.
"""
from collections import defaultdict,Counter
from datetime import datetime,timedelta
from pathlib import Path
from hashlib import sha256
from math import fsum,isclose
import argparse
import csv
import json

H=timedelta(hours=1)


def check(flag,msg):
    if not flag:
        raise ValueError(msg)


def equal(x,y,msg):
    check(isclose(float(x),float(y),rel_tol=7e-9,abs_tol=1e-8),msg)


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def rows(f):
    with f.open(encoding="utf8",newline="")as fp:
        yield from csv.DictReader(fp)


def dump(file,items):
    with file.open("x",encoding="utf8",newline="")as fp:
        writer=csv.DictWriter(fp,list(items[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows({k:(format(v,".15g")if isinstance(v,float)else v)
                          for k,v in r.items()}for r in items)


def input_rows(registered,materials):
    file=registered/"evaluation.csv"
    check(sha(file)in ("a8f39b47b57972a2ed91c4324eb36a03fbe335fd53b1b4e67ebd80304a648ef8",
          "7ae901366e543f9188e232810ef21bb517f955db414e08c9de833a0ee43e0311"),"Simulation outcomes")
    seal=materials/"companions/updates/forecasts/registered/seal.json"
    spec=json.loads((Path(__file__).resolve().parent/"inputs.json").read_bytes())
    check(sha(seal)==spec["full"]["companions/updates/forecasts/registered/seal.json"],"Fit information")
    records={}
    for r in rows(file):
        if r["task"]!="Dst":
            key=r["task"],r["target_utc"][:10],int(r["lead"])
            check(key not in records, "Duplicate registered row")
            records[key]=r
    cards={(v["task"],int(v["lead"])):v["fit"]for v in json.loads(seal.read_bytes())["folds"]
           if v["task"]in ("solo","psp")}
    return records,cards


def recompute(r,records,cards):
    loc,y,n=r["task"],r["date"],r["comparison"]
    parse=lambda t:datetime.fromisoformat(t.replace("Z","+00:00"))
    h=int((parse(y+"T00:00:00Z")-parse(r["issue"]))/H)
    now=records[loc,y,h]
    check(now["group"]==r["group"] and now["issue_utc"]==r["issue"],"Mismatched origin")
    old=records.get((loc,y,72))
    def ar(lead,input_row):
        model=cards[loc,lead]
        return model["intercept"]+(float(input_row["last"])-model["mean"][0])*model["slopes"][0]/model["scale"][0]
    if n in ("map","read","map_last","read_last","both"):
        check(h==24 and old["flex"] and now["flex"] and old["group"]==now["group"], "AR pairing")
        choices={"read":((72,old),(72,now)), "map":((72,old),(24,old)), "both":((72,old),(24,now)),
                 "read_last":((24,old),(24,now)), "map_last":((72,now),(24,now))}
        a,b=[ar(k,t)for k,t in choices[n]]
        origin="replace"
    elif n.startswith(("field_", "persist_")):
        check(n.split("_")[-1]==str(h),"Lead")
        origin="replace"
        a=now["current"]
        if n.startswith("field_filled"):
            b=now["flex"]
        elif n.startswith("persist_field"):
            a,b=now["base"],now["current"]
        else:
            b=now["strict"]or a
            origin="replace"if now["strict"]else "hold"
    else:
        offer=n.startswith("offer")
        gate,back,u,v=n.split("_")if not offer else ("strict","base","72","24")
        check(int(v)==h and int(u)>h,"Non-prior issue")
        old=records.get((loc,y,int(u)))
        check((old is not None)==(r["aligned"]=="1")and
              (old is None or old["group"]==now["group"] or loc=="Wind"),"Aligned support")
        eligible=old is not None and bool(old[gate])
        a=old[gate] if eligible else now[back]
        update=now[("current" if n=="offer_field"else "flex")if offer else gate]
        b=update or a
        origin=("replace"if eligible else "first")if update else "hold"
    check(r["origin"]==origin,"First coverage")
    if "baseline" in r:
        equal(a,r["baseline"],"Hold choice")
        equal(b,r["offered"],"Update choice")
    return float(a),float(b),float(now["truth"])if now["truth"]else None


def aggregate(key,triples):
    task,comparison,part,unit=key
    known=[(a,b,y)for a,b,y in triples if y is not None]
    missing=[(a,b)for a,b,y in triples if y is None and a!=b]
    check(len(known)>=5,"Avoid releasing tiny groups")
    def mae(a,b,y):
        return abs(y-a)-abs(y-b)
    def mse(a,b,y):
        return (y-a)*(y-a)-(y-b)*(y-b)
    def limits(lo,hi):
        values=[sorted([mse(a,b,y) for y in (lo,hi)]) for a,b in missing]
        return [fsum(x[j]for x in values)for j in (0,1)]
    # Bounds on absolute differences do not require a finite upper limit.
    maelo=fsum(mae(a,b,a if task!="Wind"else max(0.,a)) for a,b in missing)
    maehi=fsum(mae(a,b,b if task!="Wind"else max(0.,b)) for a,b in missing)
    low,high=limits(125,1000)if task!="Wind"else ("","")
    wide_low,wide_high=limits(0,1500)if task!="Wind"else ("","")
    return dict(task=task,comparison=comparison,part=part,unit=unit,
         scheduled=len(triples),verified=len(known),affected=len(missing),
         gain=fsum(mse(a,b,y) for a,b,y in known),mae_gain=fsum(mae(a,b,y) for a,b,y in known),
         half=fsum(mse(a,(b+a)/2,y) for a,b,y in known),finish=fsum(mse((a+b)/2,b,y) for a,b,y in known),
         residual=fsum(2*(y-b)*(b-a)for a,b,y in known),movement=fsum((b-a)*(b-a) for a,b,y in triples),
         missing_mae_low=maelo,missing_mae_high=maehi,missing_standard_low=low,missing_standard_high=high,
         missing_wide_low=wide_low,missing_wide_high=wide_high,
         wind_offset=fsum(mse(a,b,0)for a,b in missing)if task=="Wind"else "",
         wind_rate=2*fsum(min(b-a,0)for a,b in missing)if task=="Wind"else "")


def export(registered,materials,ledger,refit,out):
    data,maps=input_rows(registered,materials)
    groups=defaultdict(list)
    if ledger.is_dir():
        ledger=ledger/"sim.csv"
        check(sha(ledger)=="ef057685c43a97ace8082ebd39d90c02778e921d0b7064d8de92f4c0bede7e39","Simulation ledger")
    else:
        check(sha(ledger)=="0425513a0473001bbc00d7b6f40c3c07c9a92f71564e40dc0a8aa5e97deb287c","Key projection")
    check(sha(refit/"nested.csv")=="7eb04535358f6430a5b13725b4edd06dd0a1f6b40d4ff0ac28e4cce62ebd3525"
          and sha(refit/"hybrid.csv")=="ddc10494c530c3358c68ac6d2066480134be78dd04c9c0d9dd41a235b51fe5ee","Refit ledger")
    checks=Counter()
    for r in rows(ledger):
        a,b,y=recompute(r,data,maps)
        unit=r["date"][:4]if r["task"]=="Wind"else r["group"]
        groups[r["task"],r["comparison"],"total",unit].append((a,b,y))
        checks[r["task"]]+=1
    nested={}
    for r in rows(refit/"nested.csv"):
        t=r["target"][:10]
        h=int(r["lead"])
        y=data["Wind",t,h]["truth"]
        v=float(y)if y else None
        if r["complete"]=="1":
            for a,b in (("mag","all"),("b","mag"),("plasma","all"),("b","all")):
                groups["Wind",f"{a}_to_{b}_{h}","complete",t[:4]].append((float(r[a]),float(r[b]),v))
            nested[t,h]=(float(r["mag"]),float(r["all"]),v)
    for r in rows(refit/"hybrid.csv"):
        t=r["target"][:10]
        y=nested[t,24][2]
        check(y==nested[t,72][2],"One Wind truth")
        for h in (24,72):
            groups["Wind",f"paired_{h}","complete",t[:4]].append(nested[t,h])
        for i in range(8):
            groups["Wind","hybrid_"+str(i),"attribution",t[:4]].append((float(r["f000"]),float(r[f"f{i:03b}"]),y))
    check(checks=={"Wind":8996,"psp":10957,"solo":8289},"Private routes")
    out.mkdir(parents=True)
    entries=[aggregate(k,v)for k,v in sorted(groups.items())]
    dump(out/"groups.csv",entries)
    check(sha(out/"groups.csv")=="cbefcbd59c63b92ae3404a8a2776f8a8834a17f5554ef18c7c221c04cf269e76","Changed grouped sums")
    print(len(entries),"grouped sums",dict(checks),sha(out/"groups.csv"))

if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for k in ("registered","materials","ledger","refit","out"):
        ap.add_argument(k,type=Path)
    export(**vars(ap.parse_args()))
