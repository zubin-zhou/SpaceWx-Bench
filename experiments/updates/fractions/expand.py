"""Score the sealed follow-up. See FOLLOWUP.md for its exploratory status."""
from pathlib import Path
from datetime import date
from collections import defaultdict
from argparse import ArgumentParser
import sys
import numpy as np
from threadpoolctl import threadpool_limits

sys.path.insert(0,str(Path(__file__).resolve().parent))
from issue import HERE, sha, need, get, save, rows
from score import (TRANSFER, audit_ledger, verification, breakup, primary, table, summarize)
from physical import wind, field_limits, transfer, attribution
from family import expand, original
from profiles import profiles
from radio import radio, detail


def audit(ledger,mid,refit,initial):
    audit_ledger(ledger,bool(refit))
    need(sha(HERE/"progress.json")=="01f10ebdbe1c8a5bd58dac34d415fb5fbb3ffb37cc9f46ecd3cae2bde215b0d0",
         "Follow-up record mismatch")
    seal=get(HERE/"progress.json")
    for k,v in seal["phase1_digest"].items():
        if k.startswith("src/"):
            need(sha(HERE/k[4:])==v,"Earlier study or design drift")
    summary=get(initial/"verification.json")
    if refit:
        need(sha(initial/"verification.json")==seal["phase1_digest"]["runs/run1/verification.json"], "Initial result")
    for k,v in summary["files"].items():
        need(sha(initial/k)==v,"Initial statistics changed")
    obj=get(mid/"midnight.json")
    need(sha(HERE/"midnight.py")==obj["source"] and
         sha(mid/"midnight.csv")==obj["cases"]["sha256"]=="8e3f192730c98bf5edd5905be5523b846c3bd1058ce5b1fc25cbc071c55858dc",
         "Changed midnight decisions")
    if refit:
        record=get(refit/"wind.json")
        need(record["source"]==sha(HERE/"wind.py"), "Wind code")
        for file,key in (("nested","7eb04535358f6430a5b13725b4edd06dd0a1f6b40d4ff0ac28e4cce62ebd3525"),
                         ("hybrid","ddc10494c530c3358c68ac6d2066480134be78dd04c9c0d9dd41a235b51fe5ee")):
            need(sha(refit/(file+".csv"))==record[file]["sha256"]==key, "Changed Wind decisions")


def run(main,ledger,mid,initial,out,refit=None,registered=None,full=None,supplement=None):
    audit(ledger,mid,refit,initial)
    sim,kp,estimate,x=verification(main,registered,full)
    detail(main,x)
    out.mkdir(parents=True)
    results=defaultdict(list)
    cases=[]
    if registered:
        wind(list(rows(refit/"nested.csv")),list(rows(refit/"hybrid.csv")),sim,results,cases)
    panels=defaultdict(list)
    curves=defaultdict(dict)
    for file in ([ledger/"sim.csv"] if registered else [])+[ledger/"reports.csv",mid/"midnight.csv"]:
        for v in rows(file):
            key=v["task"],v["comparison"],v["group"]if v["task"] in ("Kp","X") else "all"
            panels[key].append(v)
    for (k,n,period),data in sorted(panels.items()):
        meta=dict(task=k,comparison=n,period=period)
        d=[r["date"]for r in data]
        days=np.array([date.fromisoformat(t)for t in d])
        groups=np.array([q["group"]for q in data])
        need(d==sorted(set(d)),"Target ordering")
        def field(key):
            return np.array([[float(s)for s in r[key].split()]for r in data])/{"Kp":3,"X":100}.get(k,1)
        a,b=field("baseline"),field("offered")
        if k=="Kp":
            y=np.array([kp[q]for q in d])/3
        elif k=="X":
            y=np.array([[x[q]["flux"]]for q in d],float)
        else:
            y=np.array([[float(sim[k,q] or "nan")]for q in d])
        need(a.shape==b.shape==y.shape,"Common support")
        for part,(u,v,w) in (breakup(a,b,y) if k=="Kp" else {"total":(a,b,y)}).items():
            if primary(k,n,part):
                original(cases,dict(meta,part=part),days,groups,u,v,w)
        origin=np.array([v["origin"] for v in data])
        if k=="Kp" and (n.startswith("P1") or n.endswith("_printed")):
            alt=np.array([estimate[q]for q in d])/3 if d[0]in estimate else None
            profiles(meta,data,b,y,alt,days,groups,cases,results)
        if k=="X" and "." in n:
            if n.startswith("DSF_TDF.") and n.endswith(".cap"):
                source=panels[k,n.split(".")[1],period]
                need(len(source)==len(data) and all(all(r[q]==u[q] for q in r if q!="comparison")
                      for r,u in zip(data,source,strict=True)), "DAYDSF / DAYTDF replication")
            radio(meta,data,a,b,y,days,groups,x,results,cases)
        if k=="Wind":
            field_limits(meta,a,b,y,results)
            if n.startswith("strict_"):
                total=int(np.isfinite(y).sum())
                for mode in ("first","replace","hold"):
                    z=summarize(dict(meta,scope=mode),a,b,y,groups,origin==mode)
                    z["contribution"]=z["gain"]*z["verified"]/total
                    z["mae_contribution"]=z["mae_gain"]*z["verified"]/total
                    results["wind_service"].append(z)
        if k in TRANSFER:
            transfer(meta,a,b,y,groups,origin,results)
            if n in ("read","map","both","read_last","map_last"):
                curves[k][n]=(a,b,y,days,groups)
    for loc,vals in sorted(curves.items()):
        attribution(loc,vals,results,cases)
    expand(cases,initial,out,supplement)
    for filename,records in sorted(results.items()):
        table(out/(filename+".csv"),records)
    report=dict(original=sha(initial/"verification.json"),midnight=sha(mid/"midnight.csv"),
                files={q.name:sha(q)for q in sorted(out.glob("*.csv"))},
                simulated="private run" if registered else "supplement maxima")
    save(out/"follow.json",report)
    print(len(panels),"panels",len(report["files"]),"tables",sha(out/"follow.json"))


if __name__=="__main__":
    ap=ArgumentParser(description=__doc__)
    for name in ("main","ledger","mid","initial","out"):
        ap.add_argument(name,type=Path)
    for name in ("refit","registered","full","supplement"):
        ap.add_argument("--"+name,type=Path)
    p=ap.parse_args()
    need(bool(p.registered)==bool(p.full)==bool(p.refit)!=bool(p.supplement),"Run either public or private")
    with threadpool_limits(limits=1):
        run(**vars(p))
