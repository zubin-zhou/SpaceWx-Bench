"""Refit the registered and expanded training supports. Seal before scoring."""
import argparse
import csv
from datetime import datetime, timezone
import json
from pathlib import Path

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from membership import ROOT, TASKS, HOUR, clock, digest, inputs, read, require, sources, utc

HERE = Path(__file__).resolve().parent
PLAN = "040e3c1366d7a3f6816df3c2e505210ec04066bd8e70aaa2d56c88f5692715b7"
MEMBERSHIP = "f576180b90de9794b3cca34a9651ae2b63d291916a9b89205f195e72ea8a64b4"
COUNTS = {
    "wind-field-grid": [(1428,122,0), (1579,144,0), (1734,171,0), (1824,262,79)],
    "dst-grid": [(73606,1840,5), (81653,2553,0), (89553,3437,0)],
    "psp-to-solo-grid": [(119,51,0)],
    "solo-to-psp-grid": [(84,18,0)]
}
ROUTES = {
    "wind-field-grid": ("input-grid/d1","filled.csv","strict.csv"),
    "dst-grid": ("dst-grid/examples","native_tree.csv","strict_tree.csv"),
    "psp-to-solo-grid": ("input-grid/d3","solo-relaxed_ar_kms.csv","solo-ar_kms.csv"),
    "solo-to-psp-grid": ("input-grid/d3","psp-relaxed_ar_kms.csv","psp-ar_kms.csv")
}


def read_rows(file):
    with file.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def write_rows(file, rows):
    with file.open("x", encoding="utf8",newline="\n") as f:
        w = csv.DictWriter(f,fieldnames=list(rows[0]),lineterminator="\n")
        w.writeheader()
        for row in rows:
            require(list(row)==w.fieldnames, "Inconsistent columns")
            w.writerow(row)


def save(file, data):
    with file.open("x",encoding="utf8",newline="\n") as f:
        json.dump(data,f,indent=2,allow_nan=False)
        f.write("\n")


def fit(task, x, y, group, test):
    if task=="wind-field-grid":
        center = np.nanmean(x, axis=0)
        require(np.isfinite(center).all(),"Empty lag column")
        matrix = np.asfortranarray(np.where(np.isnan(x),center,x))
        scale = StandardScaler()
        model = Ridge(alpha=1.).fit(scale.fit_transform(matrix),y)
        v = np.asfortranarray(np.where(np.isnan(test),scale.mean_,test))
        return model.predict(scale.transform(v))
    if task=="dst-grid":
        options = read(inputs.R2/"toolkit/tree_parameters.json")
        require(not options["early_stopping"] and options["random_state"]==0, "Tree settings")
        return HistGradientBoostingRegressor(**options).fit(x,y).predict(test)
    require(x.shape[1]==1 and np.isfinite(x).all(),"AR training window")
    _, idx, count = np.unique(group,return_inverse=True,return_counts=True)
    weights = 1./count[idx]
    weights /= weights.sum()
    mean, value = weights@x[:,0], weights@y
    scale = np.sqrt(weights@((x[:,0]-mean)**2))
    z = (x[:,0]-mean)/scale
    slope = (weights*z)@(y-value)/((weights*z)@z+.01)
    return value + (test[:,0]-mean)/scale*slope


def cases(run,task,key):
    spec = next(s for s in read(run/"folds/folds.json")["tasks"][task] if s["fold"]==key)
    path = run/"folds"/task/(key+".npz")
    require(digest(path)==spec["sha256"],"Fold bytes")
    with np.load(path, allow_pickle=False) as z:
        t = z["test_time"]
        features = z["test_x"][:,::-1,:].transpose(0,2,1).reshape(len(t),-1)
    broad = np.ones(len(t), bool)
    if key=="transfer":
        broad = np.isfinite(features[:,0])
        narrow = broad & (np.isfinite(features[:,:6]).sum(axis=1)>=4) & (np.isfinite(features).sum(axis=1)>=18)
        features = features[:,:1]
    else:
        narrow = np.isfinite(features).all(axis=1)
    return t,features,broad,narrow,clock(spec["fit_cutoff_utc"])


def validate(run,task,results):
    times = [r["issue_utc"] for r in results]
    require(times==[str(utc(t)) for t in inputs.schedule(task)], "Test calendar")
    folder, a, b = ROUTES[task]
    error = 0.
    for file,flag in ((a,"serve"),(b,"strict")):
        old = read_rows(run/"calendar"/folder/file)
        direct = [r for r in results if r[flag]]
        require(len(old)==len(direct)>0,"Direct support")
        for r, s in zip(old,direct,strict=True):
            require((r["issue_utc"],r["target_utc"])==(s["issue_utc"],s["target_utc"]), "Issue drift")
            diff = abs(float(r["prediction"])-s["registered"])
            require(diff<1.e-8, "Registered fit changed")
            error = max(error,diff)
    return error


def forecast(run,cache,out):
    require(digest(HERE/"protocol.md")==PLAN and digest(HERE/"membership.py")==MEMBERSHIP, "Design changed")
    out.mkdir(parents=True,exist_ok=False)
    training, forecasts = [], {k:[] for k in TASKS}
    for task,key,t,x,y,g,base,add,tail,ready in sources(run,cache):
        require((int(base.sum()),int(add.sum()),int((add&tail).sum())) ==
                COUNTS[task][TASKS[task].index(key)], "Registered counts")
        require(np.array_equal(base,ready & np.isfinite(y)) and not (base & add).any(), "Membership")
        require(set(g[base])==set(g[base|add]), "New group")
        test,v,serve,strict,cutoff = cases(run,task,key)
        delay = 25 if key=="transfer" else 75
        require(np.all(t+delay*HOUR<=cutoff) and cutoff<=test.min(), "Time leakage")
        selections = {"registered":base,"expanded":base|add,"bracketed":base|(add&~tail)}
        result = {}
        for name,mask in selections.items():
            if name=="bracketed" and not (add&tail).any():
                result[name]=result["expanded"]
                continue
            require(np.isfinite(y[mask]).all(), "Missing fit outcome")
            with threadpool_limits(limits=1):
                values = fit(task,x[mask],y[mask],g[mask],v[serve])
            require(np.isfinite(values).all(),"Nonfinite forecast")
            pred = np.full(len(test),np.nan)
            pred[serve] = values
            result[name]=pred
        lead = 72 if task=="wind-field-grid" else 24
        for i,stamp in enumerate(test):
            forecasts[task].append(dict(task=task,fold=key,issue_utc=utc(stamp),target_utc=utc(stamp+lead*HOUR),
                                        serve=int(serve[i]),strict=int(strict[i]),
                                        **{k:float(a[i]) if serve[i] else "" for k,a in result.items()}))
        identity = inputs.replay.array_hash
        training.append(dict(task=task,fold=key,candidates=len(t),registered=int(base.sum()),added=int(add.sum()),
                             later=int((add&tail).sum()),missing_label=int((~np.isfinite(y)).sum()),
                             ineligible_with_label=int((np.isfinite(y)&~base&~add).sum()),
                             groups=len(set(g[base|add])),first=utc(t[0]),last=utc(t[-1]),cutoff=utc(cutoff),
                             registered_sha256=identity(t[base],"<i8"),added_sha256=identity(t[add],"<i8"),
                             bracketed_sha256=identity(t[selections["bracketed"]],"<i8")))
        print(task,key,"registered",int(base.sum()),"added",int(add.sum()),flush=True)
    errors = {task:validate(run,task,rows) for task,rows in forecasts.items()}
    rows = [r for group in forecasts.values() for r in group]
    require(len(training)==9 and len(rows)==10792,"Incomplete experiment")
    write_rows(out/"membership.csv",training)
    write_rows(out/"forecasts.csv",rows)
    save(out/"forecast-seal.json",dict(created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
         plan=PLAN, membership_program=MEMBERSHIP, forecast_program=digest(Path(__file__)),
         old_fit_max_difference=errors, rows=len(rows), folds=len(training),
         sha256={k:digest(out/k) for k in ("membership.csv","forecasts.csv")}))
    print("Sealed all direct predictions and issuance masks",errors,flush=True)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--cache",type=Path)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    forecast(args.run,args.cache or args.run/"inputs",args.out)
