"""One-command offline score and audit. A successful run ends with verified.json."""
from argparse import ArgumentParser
import csv
from decimal import Decimal
from hashlib import sha256
import json
import os
from pathlib import Path
import platform
import re
import subprocess
import sys

for key in ("OPENBLAS_NUM_THREADS","OMP_NUM_THREADS","NUMEXPR_NUM_THREADS","MKL_NUM_THREADS"):
    os.environ[key]="1"

import numpy as np

from locked import HERE, PLAN, load, must, save, sha, verify

TABLES = {
    "storm":"risks case_mix mix matched deleted intervals masks",
    "wind":"severity intervals support",
    "radio":"support comparisons identity intervals deletions",
    "stress":"routes levels scores route_parts influence intervals",
    "timing":"origin screen",
    "entrant/results":"scores bands",
}
TOKEN = re.compile(r"[+-]?\d+\.\d+\Z")


def signatures(dirs):
    """Compare normalized cells separately from the strict byte comparison."""
    out = {}
    for name,fields in TABLES.items():
        for item in fields.split():
            p = dirs[name]/(item+".csv")
            m = sha256()
            n = 0
            with p.open(encoding="ascii",newline="") as f:
                for record in csv.reader(f,strict=True):
                    for s in record:
                        if TOKEN.fullmatch(s):
                            x = Decimal(s).quantize(Decimal("0.000001"))
                            s = format(x,"f") if x else "0"
                        m.update(s.encode("ascii")+b"\0")
                    m.update(b"\n")
                    n += 1
            out[f"{name}/{p.name}"] = dict(sha256=sha(p),rows=n-1,rounded=m.hexdigest())
    return out


def compare_refit(original, folder, filename):
    def read(path):
        with path.open(encoding="ascii",newline="") as f:
            return list(csv.reader(f,strict=True))
    first,second = read(original/filename),read(folder/filename)
    must(len(first)==len(second)==3013 and first[0]==second[0],"Refit shape")
    peak = 0.
    for u,v in zip(first[1:],second[1:],strict=True):
        must(u[:3]==v[:3],"Refit alignment")
        for x,y in zip(u[3:],v[3:],strict=True):
            err=abs(float(x)-float(y))
            must(err < 1e-8,"Different refit prediction")
            peak = max(peak,err)
    return dict(max_error=peak,identical=first==second)


def execute(out,refit):
    verify(HERE/"protocol.md",PLAN)
    expected = load(HERE/"expected.json")
    for k,digest in expected["inputs"].items():
        verify(HERE.parent/k,digest)
    original = HERE/"data/radio"
    out.mkdir(exist_ok=False,parents=True)
    logs = out/"logs"
    logs.mkdir()
    done = []
    def run(name,program,*args):
        with (logs/(name+".txt")).open("xb") as log:
            completed = subprocess.run([sys.executable,"-B",str(HERE/(program+".py")),*map(str,args)],
                                       stdout=log,stderr=subprocess.STDOUT)
        if completed.returncode:
            raise RuntimeError(f"{name} failed. See {logs/(name+'.txt')}")
        done.append(name)
        print(f"{len(done):02d} {name}",flush=True)

    r = HERE.parent/"radio/data"
    f = HERE.parent/"refresh/data"
    menu = out/"menu"
    views = out/"views"
    run("menu","supply","supply",menu)
    run("views","supply","split",menu,"--out",views)
    run("apply","estimate",views,out/"applied","--apply",original/"estimates.json")
    applied = compare_refit(original,out/"applied","predictions.csv")
    rebuilt = {}
    if refit:
        run("refit","estimate",views,out/"trained")
        run("translated","translate",views,out/"translated")
        rebuilt["level"] = compare_refit(original,out/"trained","predictions.csv")
        rebuilt["offset"] = compare_refit(original,out/"translated","translated.csv")
    run("equations","audit_fits",r,menu,views,original,original,out/"equations.json",
        *(["--solve"] if refit else []))
    run("storm","score_storm",out/"storm")
    run("wind","wind_support","score",out/"wind")
    run("radio","score_radio",menu,views,out/"radio")
    run("stress","stress_radio",menu,views,out/"stress")
    run("timing","support_radio",menu,views,out/"timing")
    run("audit_storm","audit_storm",f,HERE/"data",out/"storm",out/"wind",out/"audit_storm.json")
    run("audit_radio","audit_radio",r,menu,views,original,original,out/"radio",out/"stress",out/"timing",
        out/"audit_radio.json")
    run("entrant","demonstrate",views,out/"entrant")
    run("adversarial","negatives",menu,views,original,out/"negative")
    details = signatures({key:out/key for key in TABLES})
    save(out/"tables.json",details)
    reference = expected["tables"]
    must(set(reference)==set(details),"Incomplete result tables")
    differences = []
    for k,e in reference.items():
        v = details[k]
        must(e["rows"]==v["rows"] and e["rounded"]==v["rounded"],f"Different values {k}")
        if e["sha256"]!=v["sha256"]:
            differences.append(k)
    fields = {k:load(out/(k+".json"))["fields"] for k in ("audit_storm","audit_radio")}
    must(fields==dict(audit_storm=29768,audit_radio=120412),"Independent verification incomplete")
    check = load(out/"negative/checks.json")
    report = dict(plan=PLAN, inputs=len(expected["inputs"]), python=sys.version.split()[0],
                  numpy=np.__version__, platform=platform.system(), stages=done, tables=len(details),
                  rows=sum(x["rows"] for x in details.values()), strict_differences=differences,
                  checked_fields=fields, tested_bad_inputs=len(check["rejected"]),
                  example=load(out/"entrant/check.json"), apply=applied, refits=rebuilt,
                  implementation=sha(HERE/"replay.py"), manifest=sha(HERE/"expected.json"))
    save(out/"verified.json",report)
    print(json.dumps(report,sort_keys=True))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--refit",action="store_true",help="Also train both Ridge specifications and solve by SVD")
    opts=p.parse_args()
    execute(opts.output.resolve(),opts.refit)
