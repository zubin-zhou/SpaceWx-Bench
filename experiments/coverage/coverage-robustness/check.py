"""Verify policy contrasts through the original public calendar CLI and direct ledger arithmetic."""
import argparse
import csv
from collections import defaultdict,Counter
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import statistics
import subprocess
import sys

import numpy as np


def read(path):
    with path.open(encoding="utf-8",newline="") as stream:
        return list(csv.DictReader(stream))


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def demand(v,msg):
    if not v:
        raise ValueError(msg)


def load(f):
    return json.loads(f.read_bytes())


def key(row):
    return row["issue_utc"],row["target_utc"]


def table(f):
    return {key(row):float(row["prediction"]) for row in read(f)}


def submit(f,lookup):
    with f.open("x",encoding="utf-8",newline="") as o:
        w=csv.writer(o,lineterminator="\n")
        w.writerow(["issue_utc","target_utc","prediction"])
        w.writerows([*k,v] for k,v in lookup.items())


def run(args,folder):
    src=args.run/"input-grid"
    data=args.study
    digest_table=load(data/"manifest.json")["outputs"]
    for n,h in digest_table.items():
        demand(digest(data/n)==h,n)
    reports=load(data/"comparisons.json")
    d1,d3=src/"d1",src/"d3"
    dst=args.run/"dst-grid"
    base=dst/"examples"
    tasks={"wind":"wind-field-grid","solo":"psp-to-solo-grid","psp":"solo-to-psp-grid","dst":"dst-grid"}
    gaps=[]
    cli_calls=0
    cells=0
    expected={}
    def verify(*pairs):
        for v,q in pairs:
            diff=abs(v-q)
            demand(diff<1.e-7,(v,q))
            gaps.append(diff)
    def compare_cli(label,a,b):
        nonlocal cli_calls
        out=folder/(label+".json")
        command=[sys.executable,"-B",args.root/"reproduce/run_calendar.py","compare","--task",tasks[target],
                 "--run",args.run,"--a",a,"--b",b,"--out",out]
        subprocess.run(command,check=True)
        cli_calls+=1
        return load(out)["calendar_summary"]
    for name,rep in reports.items():
        target,arm=name.split("_",1)
        if target=="wind":
            rows=read(d1/"ledger.csv")
            paths=(d1/"filled.csv",d1/"strict.csv") if arm=="control" else (d1/"strict.csv",data/"wind-field24.csv")
            ycol="truth_nt"
            def fallback(r,k):
                return float(r[{"persistence":"persistence_nt","training-mean":"mean_nt","field-ridge":"strong_nt"}[k]])
            if arm=="models":
                requested={key(r):float(r['strong_nt']) for r in rows if r['reason']!="magnetic_gaps"}
                demand(requested==table(paths[1]),"Field-only forecasts or membership changed")
        elif target=="dst":
            rows=read(dst/"inputs/grid.csv")
            paths={"control":(base/"native_tree.csv",base/"strict_tree.csv"),
                   "models":(base/"strict_tree.csv",args.ridge),
                   "native-models":(base/"native_tree.csv",args.ridge)}[arm]
            ycol="truth_nt"
            ridge=table(args.ridge)
            def fallback(r,k):
                return float(r["latest_dst"]) if k=="persistence" else ridge[key(r)]
        else:
            rows=[r for r in read(d3/"ledger.csv") if r["in_domain"]=="1" and r["mission"]==target]
            strict=d3/(target+"-ar_kms.csv")
            paths=(d3/(target+"-relaxed_ar_kms.csv"),strict) if arm=="control" else (strict,data/(target+"-median12.csv"))
            ycol="truth_kms"
            def fallback(r,k):
                return float(r["latest_kms"] or "400") if k=="last-then-400" else 400.
            if arm=="models":
                expected={}
                for r in read(d3/(target+"-features.csv")):
                    values=[float(x) for n,x in r.items() if n.startswith("vr_t_minus_") and int(n.rsplit("_",1)[-1])<=13 and x]
                    if len(values)>=9:
                        expected[key(r)]=float(np.median(values))
                demand(table(paths[1])==expected,"Median issuance or feature mismatch")
        a,b=map(table,paths)
        official=compare_cli(name,*paths)
        verify((official["issued_a"],len(a)),(official["issued_b"],len(b)),
               (official["common_verified"],rep["common"]["n"]),
               (official["common_rmse_a"],rep["common"]["a"]),(official["common_rmse_b"],rep["common"]["b"]))
        counts=Counter(r.get("orbit","calendar") for r in rows if r[ycol])
        for j,(policy,v) in enumerate(rep["policies"].items()):
            if not j:
                check=official
            else:
                fa=folder/(name+policy+"-a.csv")
                fb=folder/(name+policy+"-b.csv")
                for item,path in ((a,fa),(b,fb)):
                    submit(path,{key(r):item.get(key(r),fallback(r,policy)) for r in rows})
                check=compare_cli(name+policy,fa,fb)
            score=v["policy"]
            verify((check["policy_rmse_a"],score["a"]),(check["policy_rmse_b"],score["b"]),
                   (check["policy_delta"],score["delta"]),(check["lower95"],score["ci"][0]),
                   (check["upper95"],score["ci"][1]),(check["unverified_with_different_predictions"],v["unobserved_different"]))
            if v["scheduled_mse_bounds"]:
                verify((check["d3_full_mse_lower"],v["scheduled_mse_bounds"][0]),
                       (check["d3_full_mse_upper"],v["scheduled_mse_bounds"][1]))
            sums=defaultdict(float)
            freq=Counter()
            for r in rows:
                t=key(r)
                cell={(True,True):"both",(True,False):"a_only",(False,True):"b_only",(False,False):"neither"}[(t in a,t in b)]
                freq[cell]+=1
                if not r[ycol]:
                    continue
                y=float(r[ycol])
                weight=1/(len(counts)*counts[r.get("orbit","calendar")])
                sums[cell]+=weight*((a.get(t,fallback(r,policy))-y)**2-(b.get(t,fallback(r,policy))-y)**2)
                sums[cell+"_mass"]+=weight
                freq[cell+"_obs"]+=1
            for label,group in v['cells'].items():
                verify((freq[label],group['scheduled']),(freq[label+"_obs"],group["observed"]),
                       (sums[label],group["mse_contribution"]),(sums[label+"_mass"],group["weight"]))
                cells+=1
    # Exercise malformed extra forecasts and empty intersections in the new interface.
    from evaluate import compare
    valid=table(d1/"filled.csv")
    single=dict(list(valid.items())[:1])
    partial=folder/"partial.csv"
    submit(partial,single)
    empty=folder/"empty.csv"
    submit(empty,{})
    common=compare(args.run,"wind",empty,partial)["common"]
    demand(common["n"]==0 and common["delta"] is None and common["ci"] is None,"Undefined overlap")
    bad=folder/"bad.csv"
    submit(bad,{("invalid","clock"):1.0})
    invalid=folder/"nonfinite.csv"
    submit(invalid,{next(iter(single)):float("nan")})
    duplicate=folder/"duplicate.csv"
    duplicate.write_bytes(partial.read_bytes()+partial.read_bytes().splitlines(keepends=True)[1])
    errors=0
    for x,alt in [(partial,partial),(bad,None),(invalid,None),(duplicate,None)]:
        try:
            compare(args.run,"wind",x,partial,alt)
        except ValueError:
            errors+=1
    demand(errors==4,"Invalid submissions accepted")
    # Restrict the joint sample to two of six target orbits, keeping all
    # scheduled dates for the fallback comparison.
    solo=[r for r in read(d3/"ledger.csv") if r["in_domain"]=="1" and r["mission"]=="solo"]
    first_two=sorted(set(r["orbit"] for r in solo))[:2]
    subset={key(r):float(r["latest_kms"]) for r in solo if r["orbit"] in first_two and r["latest_kms"]}
    one,two=folder/"constant.csv",folder/"subset.csv"
    submit(one,{key(r):400. for r in solo})
    submit(two,subset)
    target="solo"
    compare_cli("subset",one,two)
    original=load(folder/"subset.json")["paired_forecast_scores"]
    new=compare(args.run,target,one,two)["common"]
    demand(new["groups"]==2 and new["ci"] is not None,"Partial orbit interval")
    verify(*zip(new["ci"],original["a_minus_b_rmse_ci95"]))
    return dict(status="passed",numeric_checks=len(gaps),max_abs_error=max(gaps),tolerance=1.e-7,
                original_scorer_runs=cli_calls,coverage_cells=cells,invalid_files_rejected=errors,
                empty_overlap_checked=True,two_orbit_overlap_checked=True,studies=len(reports),manifest_sha256=digest(data/"manifest.json"))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("run","study","out"):
        p.add_argument("--"+arg,type=Path,required=True)
    p.add_argument("--ridge",type=Path)
    p.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2])
    args=p.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=args.out.parent) as tmp:
        summary=run(args,Path(tmp))
    with args.out.open("x",encoding="utf-8",newline="\n") as dest:
        dest.write(json.dumps(summary,indent=2)+"\n")
    print(summary)
