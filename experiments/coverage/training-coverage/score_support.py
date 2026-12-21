"""Score only a completed training-support forecast seal on the original calendars."""
import argparse
from datetime import datetime, timezone
from pathlib import Path
import sys

import numpy as np

from fit_support import PLAN, MEMBERSHIP, ROOT, HERE, TASKS, read_rows, read, require, write_rows, save, digest

sys.path.insert(0,str(ROOT/"experiments/coverage-robustness"))
from evaluate import Calendar, ledger, submission, TASKS as TARGETS, interval


def sealed(out):
    lock = read(out/"forecast-seal.json")
    require(lock["plan"]==PLAN==digest(HERE/"protocol.md")
            and lock["membership_program"]==MEMBERSHIP==digest(HERE/"membership.py")
            and lock["forecast_program"]==digest(HERE/"fit_support.py"),"Source changed")
    require(lock["sha256"] == {k:digest(out/k) for k in ("membership.csv","forecasts.csv")},
            "Forecasts changed after seal")
    fc = read_rows(out/"forecasts.csv")
    require(len(fc)==lock["rows"]==10792 and set(r["task"] for r in fc)==set(TASKS),"Roster changed")
    return fc


def pair(cal, a, b, y, measured, drop):
    w = cal.weights(measured & ~drop)
    require(w.sum()>0, "No verifying cases")
    return np.sqrt(w@((a-np.where(measured,y,0.))**2))-np.sqrt(w@((b-np.where(measured,y,0.))**2))


def score(run, out):
    fc = sealed(out)
    results, cells, omissions = [], [], []
    for task,target in TARGETS.items():
        rows,y,back = ledger(run/"calendar",target)
        if target=="wind":
            del back["training-mean"]
        elif target=="dst":
            back["dst-ridge"] = submission(run/"dst-ridge/ridge.csv",rows,total=True)
        measured = np.isfinite(y)
        cal = Calendar(target,rows)
        old = [r for r in fc if r["task"]==task]
        keys = lambda group: [(r["issue_utc"],r["target_utc"]) for r in group]
        require(keys(old)==keys(rows),"Schedule mismatch")
        serve, strict = [np.array([int(r[k]) for r in old],dtype=bool) for k in ("serve","strict")]
        require((~strict | serve).all(), "Strict-only issue")
        groups = np.array([r["orbit"] if cal.space else r["issue_utc"][:4] for r in rows])
        excluded = {name:groups==name for name in np.unique(groups)}
        if target=="dst":
            storm = np.array([r["episode_id"]=="2024-05-10T19:00:00Z" for r in rows])
            require(storm.sum()==26,"Different storm clock")
            excluded["May-2024-storm"] = storm
        variants = ["expanded"] if cal.space else ["expanded","bracketed"]
        forecasts = {key:np.array([float(r[key] or "nan") for r in old]) for key in ["registered",*variants]}
        require(all(np.array_equal(np.isfinite(x),serve) for x in forecasts.values()), "Issuance mismatch")
        w = cal.weights(measured)
        for backup,p in back.items():
            require(np.isfinite(p).all(), "Backup incomplete")
            def policies(key):
                q = forecasts[key]
                a, b = np.where(serve,q,p), np.where(strict,q,p)
                stat, draws = cal.stats(a,b,y,measured)
                return a,b,stat,draws,cal.bounds(a,b,y) if cal.space else ("","")
            a0,b0,oldstat,draw0,bounds0 = policies("registered")
            for variant in variants:
                a1,b1,newstat,draw1,bounds1 = policies(variant)
                train, _ = cal.stats(a1,a0,y,measured)
                change = newstat["delta"]-oldstat["delta"]
                ci = interval(draw1-draw0)
                key = dict(task=task,training=variant,fallback=backup)
                results.append(dict(**key,verified=int(measured.sum()),served=int(serve.sum()),strict=int(strict.sum()),
                    old_a=train["b"],new_a=train["a"],train_delta=train["delta"],
                    train_low=train["ci"][0],train_high=train["ci"][1],
                    old_b=oldstat["b"],new_b=newstat["b"],
                    old_gap=oldstat["delta"],old_low=oldstat["ci"][0],old_high=oldstat["ci"][1],
                    new_gap=newstat["delta"],new_low=newstat["ci"][0],new_high=newstat["ci"][1],
                    change=change,change_low=ci[0],change_high=ci[1],
                    old_full_mse_low=bounds0[0],old_full_mse_high=bounds0[1],
                    new_full_mse_low=bounds1[0],new_full_mse_high=bounds1[1]))
                total = 0.
                for group,mask in (("both",strict),("a-only",serve & ~strict),("neither",~serve)):
                    use = mask & measured
                    weight = float(w[use].sum())
                    # Restrict the original measured weights rather than rebalancing the orbits.
                    parts = [float(w[use]@((q[use]-y[use])**2)) for q in (a0,a1)]
                    errors = [np.sqrt(v/weight) if weight else "" for v in parts]
                    delta = parts[1]-parts[0]
                    total += delta
                    cells.append(dict(**key,cell=group,scheduled=int(mask.sum()),verified=int(use.sum()),
                                      weight=weight,old_a=errors[0],new_a=errors[1],mse_contribution=delta))
                require(abs(total-(train["a"]**2-train["b"]**2))<1e-8,"MSE decomposition")
                for name,mask in excluded.items():
                    original = pair(cal,a0,b0,y,measured,mask)
                    updated = pair(cal,a1,b1,y,measured,mask)
                    omissions.append(dict(**key,excluded=name,verified=int((measured&~mask).sum()),
                         train_delta=pair(cal,a1,a0,y,measured,mask),
                         old_gap=original,new_gap=updated,change=updated-original))
    require((len(results),len(cells),len(omissions))==(12,36,66),"Incomplete study")
    files={}
    for name,data in (("comparisons",results),("cells",cells),("leaveout",omissions)):
        file = out/(name+".csv")
        write_rows(file,data)
        files[file.name] = digest(file)
    save(out/"score-seal.json",dict(created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
         design=PLAN, forecast_seal=digest(out/"forecast-seal.json"), score_program=digest(Path(__file__)),
         files=files))
    print("Computed 12 comparisons, 36 issuance cells and 66 omissions. Run check.py before interpretation.")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    score(args.run,args.out)
