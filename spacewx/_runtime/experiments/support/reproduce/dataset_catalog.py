"""Inspect the three public datasets or check their local reconstructions, without a network."""
import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
TASKS={"D1":["wind-field-grid"],"D2":["dst-grid"],"D3":["psp-to-solo-grid","solo-to-psp-grid"]}
FILES={"D1":"input-grid/d1/ledger.csv","D2":"dst-grid/inputs/grid.csv","D3":"input-grid/d3/ledger.csv"}


def require(ok,message):
    if not ok:
        raise ValueError(message)


def rows(file):
    with file.open("r",encoding="utf8",newline="") as f:
        return list(csv.DictReader(f,strict=True))


def check_ledger(dataset,task,roster,meta,ledger):
    gate = {"D1":"complete","D2":"legacy_member","D3":"legacy_member"}[dataset]
    truth = "truth_kms" if dataset=="D3" else "truth_nt"
    if dataset=="D3":
        ledger=[r for r in ledger if r["mission"]==meta["test_source"] and r["in_domain"]=="1"]
    require(len(ledger)==len(roster), "Ledger size "+task)
    cells=Counter()
    for a,b in zip(ledger,roster,strict=True):
        require((a["issue_utc"],a["target_utc"])==(b["issue_utc"],b["target_utc"]), "Ledger key "+task)
        require(a[gate] in ("0","1"), "Invalid gate "+task)
        cells["input_pass" if a[gate]=="1" else "input_fail",
              "verified" if a[truth] else "unverified"]+=1
    for group in ("input_pass","input_fail"):
        for quality in ("verified","unverified"):
            require(cells[group,quality]==meta[group][quality],"Input and verification counts "+task)
    if dataset=="D3":
        require(len({r["orbit"] for r in ledger})==meta["folds"][0]["test_orbits"],"Orbit count "+task)


def check_folds(dataset,task,meta,folder,index):
    import numpy as np
    fold=index["tasks"][task]
    require(len(fold)==len(meta["folds"]),"Fold count "+task)
    for f,info in zip(fold,meta["folds"],strict=True):
        require([f[k] for k in ("fold","train_n","test_n","fit_cutoff_utc","latest_training_target")]==
                [info[k] for k in ("fold","training","scheduled","cutoff","last_training_target")],"Split "+task)
        require(f["source"]==meta["train_source"] and f["channels"]==meta["channels"],"Fields "+task)
        name=folder/task/(f["fold"]+".npz")
        require(sha256(name.read_bytes()).hexdigest()==f["sha256"],"Local fold digest "+task)
        with np.load(name,allow_pickle=False) as z:
            start=np.datetime_as_string(np.datetime64(int(z["tr_time"][0]),"ns"),unit="s")+"Z"
            require(start==info["first_training_issue"],"Start time "+task)
            if dataset=="D3":
                require(len(np.unique(z["tr_group"]))==info["training_orbits"] and
                        len(np.unique(z["test_group"]))==info["test_orbits"],"Orbit split "+task)


def inspect(dataset=None,calendar=None,folds=None,root=ROOT):
    doc=json.loads((root/"benchmark/datasets.json").read_bytes())
    require(doc["version"]=="calendar-v1" and set(doc["datasets"])==set(TASKS)
            and doc["clock"]=="UTC" and doc["history_offsets_hours"]==list(range(-25,-1))
            and doc["csv_columns"]==["issue_utc","target_utc","prediction"],"Unexpected dataset version")
    idx=json.loads((folds/"folds.json").read_bytes()) if folds else None
    summary=[]
    for key,names in TASKS.items():
        if dataset is not None and key!=dataset:
            continue
        entry=doc["datasets"][key]
        require(set(entry["tasks"])==set(names), "Task set "+key)
        old=rows(calendar/FILES[key]) if calendar else None
        for task in names:
            t=entry["tasks"][task]
            require(t["template"]=="origins/"+task+".csv","Template name")
            template=root/"benchmark"/t["template"]
            require(sha256(template.read_bytes()).hexdigest()==t["template_sha256"],"Template digest "+task)
            data=rows(template)
            require(t["scheduled"]==len(data)==sum(f["scheduled"] for f in t["folds"]),"Wrong counts")
            require(t["verified"]==t["input_pass"]["verified"]+t["input_fail"]["verified"] and
                    sum(t["input_pass"].values())+sum(t["input_fail"].values())==len(data),"Invalid partition")
            require(data[0]["issue_utc"]==t["first_issue"] and data[-1]["issue_utc"]==t["last_issue"],"Span")
            prior=None
            for r in data:
                require(list(r)==doc["csv_columns"] and not r["prediction"],"Template columns "+task)
                issue,target=(datetime.strptime(r[k],"%Y-%m-%dT%H:%M:%SZ") for k in ("issue_utc","target_utc"))
                require(target-issue==timedelta(hours=entry["lead_hours"]),"Lead "+task)
                if prior is not None:
                    spacing=timedelta(hours=entry["candidate_spacing_hours"])
                    require(issue>prior and (issue-prior==spacing or
                            (key=="D3" and not (issue-prior)%spacing)),"Spacing "+task)
                prior=issue
            if calendar:
                check_ledger(key,task,data,t,old)
            if folds:
                check_folds(key,task,t,folds,idx)
            summary.append(dict(dataset=key,task=task,lead_h=entry["lead_hours"],
                                scheduled=t["scheduled"],verified=t["verified"],
                                missing=t["scheduled"]-t["verified"],splits=len(t["folds"])))
    require(summary,"No selected tasks")
    return summary


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dataset",choices=TASKS)
    p.add_argument("--calendar",type=Path,help="Compare the public catalog to local ledgers")
    p.add_argument("--folds",type=Path,help="Also check local split metadata and arrays (requires NumPy)")
    args=p.parse_args()
    for item in inspect(args.dataset,args.calendar,args.folds):
        print("{dataset}  {task:22} +{lead_h} h  scheduled {scheduled:4}  verified {verified:4}  missing {missing:3}  splits {splits}".format(**item))
