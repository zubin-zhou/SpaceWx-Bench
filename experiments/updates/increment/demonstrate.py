"""End-to-end integration test of a third model rule with no imported benchmark code."""
from argparse import ArgumentParser
from pathlib import Path
import subprocess
import sys

import numpy as np

from locked import HERE, KEY, LEADS, index, must, read, save, sha
from participant import export, score


def run(views, data, out, example=HERE/"example.py"):
    export(views,out/"tasks",True)
    tasks = out/"tasks"
    destinations = out/"predictions"
    for y in (2024,2025,2026):
        for h in LEADS:
            name = f"{y}-{h}"
            for side in ("base","plus"):
                dest = destinations/name/(side+".csv")
                dest.parent.mkdir(parents=True,exist_ok=True)
                subprocess.run([sys.executable,"-IB",str(example.resolve()),
                                str((tasks/name/side).resolve()),str(dest.resolve())],
                               cwd=tasks/name/side,check=True)
    score(views,destinations,data,out/"results")
    return destinations


def independent_check(views,data,out):
    data_y = {r["date"]:int(r["flux"]) for r in read(data/"daily.csv")
              if r["primary"]=="1" and r["date"] >= "2024-01-01"}
    table = index(out/"results/scores.csv", ("period","lead","reference"))
    used,checked,err = set(),0,0.
    for h in LEADS:
        all_years = []
        for y in (2024,2025,2026):
            name = f"{y}-{h}"
            test = list(read(views/name/"test.csv"))
            base,plus = [list(read(out/"tasks"/name/q/"test.csv")) for q in ("base","plus")]
            preds = [index(out/"predictions"/name/(q+".csv"),KEY) for q in ("base","plus")]
            for r,u,v in zip(test,base,plus,strict=True):
                must({k:v[k] for k in v if k!="step"}==u and "step" in v and v["step"]==r["step"],
                     "Views differ in more than the treatment")
                must(not any(k.startswith(("other","label","observed")) for k in v),"Forbidden inputs")
                key = tuple(r[k] for k in KEY)
                must(key not in used,"Duplicated result")
                used.add(key)
                current = int(r["x"])
                f = current+int(r["step"])
                available = [current+int(r[o]) for o in ("old1","old2") if r[o+"_absent"]=="0"]
                prior = available[0] if available and r["pair"]=="1" else current
                expected = [(3*current+prior)/4,(current+prior+2*f)/4]
                must([float(q[key]["prediction"]) for q in preds] == expected, "Entrant result")
                truth = data_y[key[0][:10]]
                all_years.append((y,int(r["pair"]),*[abs(x-truth) for x in [*expected,current,(current+f)/2]]))
        x = np.array(all_years)
        for year in (None,2024,2025,2026):
            block = x if not year else x[x[:,0]==year]
            for j,name in ((2,"base"),(4,"persistence"),(5,"half")):
                row=table[str(year or "all"),str(h),name]
                u,v=block[:,3],block[:,j]
                vals = [len(u),block[:,1].sum(),u.mean(),v.mean(),(u-v).mean(),(u-v).sum()/block[:,1].sum()]
                keys = ("n","pairs","update","baseline","delta","paired_only")
                err = max(err,max(abs(float(row[k])-a) for k,a in zip(keys,vals,strict=True)))
                checked+=1
    must(err<1e-8 and checked==len(table)==36 and len(used)==3012, "Entrant score discrepancy")
    save(out/"check.json",dict(keys=len(used),predictions=2*len(used),summaries=checked,tolerance=1e-8,
                               example=sha(HERE/"example.py"),author_run=True))
    print("Example audit",len(used),"keys",checked,"summaries",err)


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("views",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--data",type=Path,default=HERE.parent/"radio/data")
    p.add_argument("--model",type=Path,default=None,help="A trusted Python file accepting INPUT OUTPUT")
    args = p.parse_args()
    run(args.views,args.data,args.out,args.model or HERE/"example.py")
    if not args.model:
        independent_check(args.views,args.data,args.out)
