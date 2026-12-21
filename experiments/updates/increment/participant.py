"""Export isolated D6 model inputs and compare two keyed sets of predictions."""
from argparse import ArgumentParser
from datetime import datetime, timezone
import math
from pathlib import Path

import numpy as np

from estimate import ORDER, VIEWS, problem
from locked import HEADER, HERE, KEY, LEADS, OBS, load, must, read, save, sha, verify, write
from supply import labels
from uncertainty import bands, weights

RETURN = KEY+("as_of_utc","prediction")
MISSING = ("other1","other2")


def project(row,arm,older):
    return {k:v for k,v in row.items() if not k.startswith(MISSING)
            and (k != "step" or arm=="plus") and (older or not k.startswith("old"))}


def export(views,out,older):
    cfg = load(verify(views/"views.json",VIEWS))
    out.mkdir(exist_ok=False,parents=True)
    registry = {}
    for tag in ORDER:
        train,test,meta = problem(views/tag,tag,cfg["folds"][tag],True)
        for arm in ("base","plus"):
            dest = out/tag/arm
            dest.mkdir(parents=True)
            data = dict(arm=arm,cutoff=meta["cutoff"],older=older)
            for name,rows in (("train",train),("test",test)):
                items = [project(r,arm,older) for r in rows]
                must(("step" in items[0]) == (arm=="plus"), "Treatment mismatch")
                must(set(items[0]) <= set(HEADER) | (set(OBS) if name=="train" else set()),"Columns")
                file = dest/(name+".csv")
                write(file,items)
                data[name] = sha(file)
            save(dest/"task.json",data)
            registry[f"{tag}/{arm}"] = sha(dest/"task.json")
    save(out/"arms.json",dict(views=VIEWS,older=older,folds=registry))


def validate(rows,returned):
    received = {}
    for r in returned:
        must(tuple(r)==RETURN, "Prediction schema")
        key = tuple(r[k] for k in KEY)
        must(key not in received, "Duplicate prediction")
        received[key] = r
    must(len(rows)==len(received),"Incomplete submission")
    result = []
    for data in rows:
        key = tuple(data[k] for k in KEY)
        must(key in received,"Off-calendar prediction")
        r = received[key]
        t = r["as_of_utc"]
        must(t == datetime.fromisoformat(t).strftime("%Y-%m-%dT%H:%M:%SZ")
             and data["latest_release"] <= t <= data["decision_utc"], "Information cutoff")
        x = float(r["prediction"])
        must(math.isfinite(x) and math.isfinite(x*x),"Nonfinite prediction")
        must(int(data["pair"]) or x==float(data["x"]), "Wrong fallback")
        result.append(x)
    return result


def collect(views,submissions):
    cfg = load(verify(views/"views.json",VIEWS))
    points = {h:[] for h in LEADS}
    for tag in ORDER:
        _,test,meta = problem(views/tag,tag,cfg["folds"][tag],False)
        arms = [validate(test,read(submissions/tag/(name+".csv"))) for name in ("base","plus")]
        for r,a,b in zip(test,*arms,strict=True):
            x = int(r["x"])
            points[meta["lead"]].append((r["target_utc"],int(r["pair"]),a,b,x,x+int(r["step"])/2))
    return points


def score(views,submissions,data,out):
    panel = collect(views,submissions)
    y = labels(data)  # Validation above does not read any test outcome.
    report,columns,names = [],[],[]
    for h,records in panel.items():
        times = [r[0] for r in records]
        must(len(times)==len(set(times))==1004,"Target calendar")
        ds = [datetime.fromisoformat(x) for x in times]
        yrs = np.array([d.year for d in ds])
        valid = np.array([bool(r[1]) for r in records])
        values = np.array([r[2:] for r in records])
        loss = np.abs(values-np.array([int(y[t]["observed"]) for t in times])[:,None])
        for ref,k in [("base",0),("persistence",2),("half",3)]:
            names.append(f"{h}_plus-vs-{ref}")
            change = loss[:,1]-loss[:,k]
            columns.append(change)
            for period in ("all","2024","2025","2026"):
                sel = np.ones(len(ds),bool) if period=="all" else yrs==int(period)
                report.append(dict(period=period,lead=h,reference=ref,n=int(sel.sum()),
                                   pairs=int((sel&valid).sum()),baseline=float(loss[sel,k].mean()),
                                   update=float(loss[sel,1].mean()),delta=float(change[sel].mean()),
                                   paired_only=float(change[sel&valid].mean())))
    group = np.column_stack(columns)
    bounds = []
    for width in (28,56):
        lengths,nums,sums = [],[],[]
        for year in sorted(set(yrs)):
            day = np.array([(d.timetuple().tm_yday-1)//width for d in ds if d.year==year])
            nums.extend(np.bincount(day))
            lengths.append(int(day.max()+1))
            sums.extend(group[yrs==year][day==b].sum(0) for b in range(lengths[-1]))
        w = weights(lengths,141464)
        draws = (w@np.asarray(sums))/(w@np.asarray(nums))[:,None]
        bounds.extend(bands("participant",names,group.mean(0),draws,width))
    out.mkdir(exist_ok=False,parents=True)
    write(out/"scores.csv",report)
    write(out/"bands.csv",bounds)
    receipts = {f"{tag}/{arm}.csv":sha(submissions/tag/(arm+".csv"))
                for tag in ORDER for arm in ("base","plus")}
    save(out/"receipt.json",dict(views=VIEWS,files=receipts,keys=3012))
    for r in report:
        if r["reference"]=="base" and r["period"]=="all":
            print(r["lead"],"h",r["n"],"paired keys, change",round(r["delta"],4),"sfu")


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    q = p.add_subparsers(dest="action",required=True)
    first = q.add_parser("export")
    first.add_argument("views",type=Path)
    first.add_argument("out",type=Path)
    first.add_argument("--older",action="store_true",help="Allow earlier same-target guidance in both arms")
    last = q.add_parser("score")
    last.add_argument("views",type=Path)
    last.add_argument("submissions",type=Path)
    last.add_argument("out",type=Path)
    last.add_argument("--data",type=Path,default=HERE.parent/"radio/data")
    a = p.parse_args()
    if a.action=="export":
        export(a.views,a.out,a.older)
    else:
        score(a.views,a.submissions,a.data,a.out)
