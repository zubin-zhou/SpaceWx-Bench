"""Compare several forecast files on the same scheduled targets, with two common fallbacks."""
import argparse
import math
from pathlib import Path
import numpy as np

from evaluate import Calendar, TASKS, check, digest, ledger, save, submission
from possible_winners import analyze
from review_priority import priorities


def score(run, task, entries, alternate=None, wind_cap=None, review_hours=None, near_first=False, review_decision=False):
    target = TASKS[task]
    rows,y,choices = ledger(run,target)
    names = [k for k,_ in entries]
    check(len(names)>=2 and len(set(names))==len(names),"Use at least two unique entry names")
    if target=="wind":
        check(wind_cap is not None and math.isfinite(wind_cap) and wind_cap>=0,
              "Set --wind-cap for unknown D1 targets. Use policies for unbounded D1 pair checks.")
        limits = [0.,float(wind_cap)]
        keys = ["persistence","training-mean"]
    else:
        check(wind_cap is None,"A Wind cap is only defined for D1")
        if target=="dst":
            check(np.isfinite(y).all(),"The D2 evaluation requires complete Dst verification")
            # These limits are irrelevant when all outcomes are known.
            limits = [float(y.min()),float(y.max())]
            keys = ["persistence","persistence"]
        else:
            limits = [125.,1000.]
            keys = ["fixed-400","last-then-400"]
    if alternate:
        choices["alternate"] = submission(alternate,rows,total=True)
        keys[1] = "alternate"
    predictions = np.column_stack([submission(Path(p),rows) for _,p in entries])
    served = np.isfinite(predictions)
    fallbacks = np.column_stack([choices[k] for k in keys])
    completed = np.where(served[:,None,:],predictions[:,None,:],fallbacks[:,:,None])
    cal = Calendar(target,rows)
    scheduled = cal.weights(np.ones(len(y),bool))
    check(not near_first or keys[0] != keys[1], "Use --alternate to compare two fallbacks on D2")
    result = analyze(names,completed,y,scheduled,limits,[r["target_utc"] for r in rows],
                     near_first=near_first)
    observed = np.isfinite(y)
    common = observed & np.all(served,axis=1)
    wc,wo = cal.weights(common),cal.weights(observed)
    def rmse(x,w):
        mask = w>0
        return float(np.sqrt(w[mask]@(x[mask]-y[mask])**2)) if mask.any() else None
    methods = {}
    for i,(k,p) in enumerate(entries):
        methods[k] = dict(sha256=digest(Path(p)),issued=int(served[:,i].sum()),
                          measured_issued=int((served[:,i]&observed).sum()),
                          common_rmse=rmse(predictions[:,i],wc),
                          measured_service_rmse=[rmse(completed[:,j,i],wo) for j in range(2)])
    # Repeating the primary rule is useful in the complete D2 case. Display
    # that policy only once, without implying a second intervention.
    if keys[0]==keys[1]:
        keys.pop()
        result["policies"].pop()
        result.pop("joint")
        for model in methods.values():
            model["measured_service_rmse"].pop()
    if observed.all():
        result["limits"] = None
    report = dict(task=task,scheduled=len(y),measured=int(observed.sum()),common=int(common.sum()),
                unit="km/s" if cal.space else "nT",fallbacks=keys,
                alternate_sha256=digest(alternate) if alternate else None,
                methods=methods,ranking=result)
    if review_hours is not None:
        ids = [r["target_utc"] for r in rows]
        x = completed[:,:len(keys)]
        report["review"] = {
            loss: priorities(x,scheduled,~observed,ids,loss=loss,limits=box,budget=review_hours)
            for loss,box in (("mse",limits),("mae",None))}
    if review_decision:
        from decision_intervals import review
        report["one_verification"] = review(
            names,completed,y,scheduled,limits,[r["target_utc"] for r in rows])
    return report


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task",choices=TASKS,required=True)
    p.add_argument("--entry",nargs=2,metavar=("NAME","CSV"),action="append",required=True)
    p.add_argument("--alternate",type=Path)
    p.add_argument("--wind-cap",type=float)
    p.add_argument("--near-first", action="store_true", help="Compute excess MSE and RMSE bounds for joint winner pairs")
    p.add_argument("--review-decision",action="store_true",
                   help="Which single reading could certify both first places under bounded MSE?")
    p.add_argument("--review-hours",type=int,help="Prioritize up to K missing verifications")
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a = p.parse_args()
    report = score(a.run,a.task,a.entry,a.alternate,a.wind_cap,a.review_hours,a.near_first,a.review_decision)
    a.out.parent.mkdir(parents=True,exist_ok=True)
    save(a.out,report)
