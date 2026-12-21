"""Post hoc full-calendar sensitivity of training effects, after seeing measured comparisons."""
import argparse
from pathlib import Path

import numpy as np

from fit_support import PLAN, read, digest, require, save, read_rows, write_rows
from score_support import Calendar, TARGETS, ledger, sealed


def ranges(target,rows,y,a,b,keep):
    # The two training policies agree outside the chosen cell, including
    # issues where neither serves and both use the same backup.
    a, b = np.where(keep,a,0.),np.where(keep,b,0.)
    require(np.isfinite(a+b).all(),"Missing policy forecast")
    measured = np.isfinite(y)
    clock = Calendar(target,rows)
    w = clock.weights(np.ones(len(y),bool))
    known = clock.weights(measured)
    active = ~measured & (a!=b)
    require(clock.space or target=="wind" or measured.all(),"Unspecified bounds")
    lo = 125. if clock.space else 0.
    hi = 1000. if clock.space else np.maximum(lo,np.maximum(a,b))
    lower,upper = np.where(measured,y,lo),np.where(measured,y,hi)
    mass = lambda u:(a-u)**2-(b-u)**2
    absdiff = lambda u:np.abs(a-u)-np.abs(b-u)
    def ends(f):
        # The squared difference is affine. The absolute difference is monotone.
        x,z = f(lower),f(upper)
        return float(w@np.minimum(x,z)),float(w@np.maximum(x,z))

    ml,mh = ends(mass)
    al,ah = ends(absdiff)
    if target=="wind" and active.any():
        # For nonnegative fields the slope at +infinity has sign b-a.
        if (b[active]<a[active]).any(): ml="unbounded"
        if (b[active]>a[active]).any(): mh="unbounded"
    if clock.space:
        require(np.allclose([ml,mh],clock.bounds(a,b,y),atol=1e-8,rtol=0.),"Endpoint arithmetic")
    # Check MAE extrema independently by evaluating at both projected forecasts.
    candidates = [np.clip(q,lower,upper) for q in (a,b)]
    vals = np.array([absdiff(q) for q in candidates])
    require(np.allclose([al,ah],[w@vals.min(axis=0),w@vals.max(axis=0)],rtol=0.,atol=1e-9),"MAE extrema")
    return dict(missing=int((~measured).sum()),active_unknown=int(active.sum()),
                measured_mse=float(known@mass(lower)),full_mse_lower=ml,full_mse_upper=mh,
                measured_mae=float(known@absdiff(lower)),full_mae_lower=al,full_mae_upper=ah)


def audit(run,out):
    fc = sealed(out)
    previous = read(out/"checks.json")
    require(previous["status"]=="passed" and previous["design"]==PLAN and
            all(digest(out/k)==h for k,h in previous["outputs"].items()),"Check the training scores first")
    cells=read_rows(out/"cells.csv")
    report=[]
    for task,target in TARGETS.items():
        rows,y,_ = ledger(run/"calendar",target)
        direct=[r for r in fc if r["task"]==task]
        for left,right in zip(rows,direct,strict=True):
            require(left["issue_utc"]==right["issue_utc"] and left["target_utc"]==right["target_utc"],
                    "Schedule drift")
        serve,strict = [np.array([int(r[k]) for r in direct],bool) for k in ("serve","strict")]
        model=lambda k:np.array([float(r[k] or "nan") for r in direct])
        for mode in (["expanded","bracketed"] if target in ("wind","dst") else ["expanded"]):
            group = [r for r in cells if r["task"]==task and r["training"]==mode]
            for cell,include in (("service",serve),("interaction",serve & ~strict)):
                row = ranges(target,rows,y,model(mode),model("registered"),include)
                for backup in {r["fallback"] for r in group}:
                    total = sum(float(r["mse_contribution"]) for r in group if r["fallback"]==backup
                                and (cell=="service" or r["cell"]=="a-only"))
                    require(abs(total-row["measured_mse"])<1e-8,"Measured interaction")
                report.append(dict(task=task,training=mode,contrast=cell,**row))
    require(len(report)==12,"Post hoc coverage")
    write_rows(out/"scheduled.csv",report)
    save(out/"scheduled-check.json",dict(status="passed",scope="post hoc",checks=digest(out/"checks.json"),
        rows=len(report),sha256=digest(out/"scheduled.csv")))
    print("Checked all training and issuance interactions on full calendars.")


if __name__ == "__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    audit(args.run,args.out)
