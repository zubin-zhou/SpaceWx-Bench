"""Replay the entire physical point-estimate family from annual and orbit sums.

Uses no observation files, individual decisions, trained models, or fitting libraries.
"""
import argparse
import csv
import json
import math
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from statistics import fmean

TASKS={"Wind","psp","solo"}


def read(path):
    with path.open(encoding="utf8",newline="")as io:
        return list(csv.DictReader(io))


def write(path,seq):
    keys=list(dict.fromkeys(k for r in seq for k in r))
    with path.open("x",encoding="utf8",newline="")as io:
        c=csv.DictWriter(io,keys,lineterminator="\n")
        c.writeheader()
        for r in seq:
            c.writerow({k:format(v,".12g")if isinstance(v,float)else v for k,v in r.items()})


def ok(x,y,message):
    if not math.isclose(float(x),float(y),abs_tol=2e-8,rel_tol=6e-9):
        raise ValueError(str((message,x,y)))


def summarize(key,seq):
    task,name,part=key
    n=sum(int(q["scheduled"])for q in seq)
    obs=sum(int(q["verified"])for q in seq)
    val=dict(task=task,comparison=name,part=part,groups=len(seq),scheduled=n,verified=obs,
             affected=sum(int(q["affected"])for q in seq))
    def pooling(fields,denom="verified"):
        s=lambda v:math.fsum(float(v[k])for k in fields)
        return (math.fsum(map(s,seq))/sum(int(v[denom])for v in seq) if task=="Wind"else
                fmean(s(r)/int(r[denom]) for r in seq))
    for col in ("gain","mae_gain","half","finish","residual"):
        val[col]=pooling([col])
    v=pooling(["movement"],"scheduled")
    val["calendar_movement"]=v
    for direction in ("low","high"):
        val["absolute_"+direction]=pooling(["mae_gain","missing_mae_"+direction],"scheduled")
        if task!="Wind":
            for support in ("standard","wide"):
                val[support+"_"+direction]=pooling(["gain","missing_"+support+"_"+direction],"scheduled")
    if task=="Wind":
        intercept=pooling(["gain","wind_offset"],"scheduled")
        rate=pooling(["wind_rate"],"scheduled")
        val.update(offset=intercept,rate=rate)
        if rate<0 and intercept>0:
            val["full_below"]=-intercept/rate
        if rate<0 and intercept+v/2>0:
            val["half_below"]=-(intercept+v/2)/rate
    else:
        for support in ("standard","wide"):
            val[support+"_half_low"]=.5*val[support+"_low"]+.25*v
    return val


def effect(task,name,part,metric,sums):
    def score(k,field="gain",scope=part):
        return sums[task,k,scope][field]
    if name=="matched_plasma":
        return (score("paired_24")-score("paired_72")if metric=="24_minus_72"else score("paired_"+metric))
    if name=="strict_both_72_24":
        k={"magnetic":4,"plasma":2,"fit":1}[metric]
        # Mean marginal increments, collected by subset size rather than permutation.
        def player(s):
            return score("hybrid_"+str(s))
        return sum((player(i+k)-player(i))/(3 if i in (0,7-k)else 6)for i in range(8)if not (i&k))
    if name=="relaxed_direct_72_24":
        if metric=="joint":
            return score("both",scope="total")
        x="read"if metric=="reading"else "map"
        return .5*(score(x,scope="total")+score(x+"_last",scope="total"))
    return score(name,"gain"if metric=="mse_gain"else metric)


def replay(file,out,bands=None,absolute=None,fractions=None):
    if sha256(file.read_bytes()).hexdigest()!="cbefcbd59c63b92ae3404a8a2776f8a8834a17f5554ef18c7c221c04cf269e76":
        raise ValueError("Changed grouped results")
    groups=defaultdict(list)
    for row in read(file):
        groups[row["task"],row["comparison"],row["part"]].append(row)
    summarized={key:summarize(key,items)for key,items in groups.items()}
    deleted=[]
    by={}
    for task in ("Wind","psp","solo"):
        for level in sorted({r["unit"]for key,items in groups.items()if key[0]==task for r in items}):
            by[task,level]={key:summarize(key,[v for v in seq if v["unit"]!=level])for key,seq in groups.items()
                            if key[0]==task}
            for role in ("strict_base_72_24","strict_current_72_24"):
                deleted.append(dict(by[task,level][task,role,"total"],omit=level))
    out.mkdir(parents=True)
    write(out/"regrouped.csv",list(summarized.values()))
    write(out/"regrouped_omit.csv",deleted)
    if bands is None:
        return
    rows=[]
    for r in read(bands):
        if r["task"]not in TASKS or r["width"]!="28":
            continue
        meta={k:r[k]for k in ("task","comparison","part","metric")}
        value=effect(r["task"],r["comparison"],r["part"],r["metric"],summarized)
        ok(value,r["estimate"],"Group reweighting")
        omits=[effect(r["task"],r["comparison"],r["part"],r["metric"],s)for (m,_),s in by.items()if m==r["task"]]
        rows.append(dict(meta,estimate=value,omit_group_min=min(omits),omit_group_max=max(omits)))
    ok(len(rows),72,"Physical family size")
    checks=0
    for r in read(absolute):
        key=r["task"],r["comparison"],r["part"]
        if key not in summarized or r["support"]=="125-1000":
            continue
        z=summarized[key]
        for direction in ("low","high"):
            ok(z["absolute_"+direction],r["gain_"+direction],"Absolute range")
            checks+=1
    for r in read(fractions):
        if r["task"]in ("solo","psp"):
            z=summarized[r["task"],r["comparison"],"total"]
            for direction in ("low","high"):
                ok(z[r["version"]+"_"+direction],r["gain_"+direction],"Orbit extremes")
                checks+=1
    write(out/"physical_points.csv",rows)
    with (out/"groups_check.json").open("x",encoding="utf8",newline="\n")as io:
        json.dump(dict(groups=sum(map(len,groups.values())),columns=len(rows),bounds=checks),
                  io,indent=2,sort_keys=True)
        io.write("\n")
    print("Regrouped",len(rows),"columns and checked",checks,"bound endpoints")


if __name__=="__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    for key in ("file","out"):
        ap.add_argument(key,type=Path)
    ap.add_argument("--results",type=Path)
    args=ap.parse_args()
    paths=[]if not args.results else [args.results/(v+".csv")for v in ("stress_bands","absolute","fractions")]
    replay(args.file,args.out,*paths)
