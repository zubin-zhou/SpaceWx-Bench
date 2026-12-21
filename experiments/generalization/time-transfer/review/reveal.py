"""Evaluate targeting after loading sealed choices, including unfavorable results."""
from collections import defaultdict
from itertools import product
import math
import numpy as np

from audit_files import (DESIGN, LENGTHS, LIMITS, LOSSES, METHODS, PANELS, TOL, check, cli, load_choices,
                         now, observed, panel_inputs, read, save, sha, stamp, weights, write)
from metrics import metrics
from joint_bounds import joint_mse
from review_priority import priorities


def classify(gap):
    return "".join("A" if x < -TOL else ("B" if x > TOL else "=") for x in gap)


def mistakes(panel, days, t, g, p, y, prior, stats):
    """Re-use the two published pairwise contrasts without changing the chosen hour."""
    _, true_gaps, before, ix, active, choices = stats
    w = weights(g)
    out = []
    for contrast, left, right, j in (("control",0,1,0),("models",1,2,2)):
        record = prior[(panel,contrast,days)]
        truth = classify(true_gaps[:,j])
        check(truth == record["revealed"] and int(record["starts"]) == len(t)
              and int(record["concealed"]) == int(active.sum()), "Mask population")
        wrong = 0
        for i, row in enumerate(before):
            naive = classify(row[:,j])
            if "=" in truth+naive or naive == truth:
                continue
            wrong += 1
            hidden = y.copy()
            exposed = ix[i, active[i]]
            hidden[exposed] = np.nan
            a, b = p[:,:,left], p[:,:,right]
            previous = joint_mse(a,b,hidden,w,LIMITS)
            check(naive in previous["feasible"], "Previously excluded pair")
            eliminated, joint_extra = [], []
            for target in exposed:
                revealed = hidden.copy()
                revealed[target] = y[target]
                detail = joint_mse(a,b,revealed,w,LIMITS)
                check(truth in detail["feasible"], "Truth ruled out")
                eliminated.append(naive not in detail["feasible"])
                joint_extra.append(naive in detail["excluded"])
            for method in METHODS:
                use = choices[method][i,:len(exposed)]
                out.append(dict(panel=panel,contrast=contrast,days=days,first=stamp(t[i]),
                                true_pair=truth,wrong_pair=naive,method=method,candidates=len(exposed),
                                possible=int(any(eliminated)),
                                removed=float(np.mean(np.array(eliminated)[use])),
                                joint_only=float(np.mean(np.array(joint_extra)[use]))))
        check(int(record["available_wrong"]) == wrong, "Changed number of earlier errors")
    return out


def natural(panel,phase,t,g,p,y):
    w = weights(g)
    ids = [stamp(x) for x in t]
    missing = np.isnan(y)
    x = priorities(p,w,missing,ids,loss="mse",limits=LIMITS,budget=1)
    z = priorities(p,w,missing,ids,loss="mae",budget=5)
    check(abs(x["initial_width"] - (LIMITS[1]-LIMITS[0])*z["initial_width"]) < 1.e-7,
          "Width scale")
    check([v["target"] for v in x["order"]] == [v["target"] for v in z["order"][:1]],
          "One-target ordering")
    return dict(panel=panel, phase=phase, scheduled=len(t), unknown=x["targets"],
                informative=x["informative"], mse_width=x["initial_width"],
                mae_width=z["initial_width"], one_fraction=x["removed_fraction"],
                five_fraction=z["removed_fraction"])


def aggregate(rows):
    """Sum counts over actual starts. A uniform expectation need not be an integer."""
    groups = defaultdict(list)
    by = ("phase_set","loss","panel","days","method")
    for row in rows:
        for panel, days in product((row["panel"],"all"), (row["days"],"all")):
            tag = "midnight" if row["phase"]=="00" else "other"
            groups[tag,row["loss"],panel,days,row["method"]].append(row)
    out = []
    for key, subset in groups.items():
        sums = {k: sum(r[k] for r in subset) if isinstance(v,int) else math.fsum(r[k] for r in subset)
                for k,v in subset[0].items() if k not in (*by,"phase")}
        out.append(dict(**dict(zip(by,key)),**sums,
              removed_fraction=sums["removed"]/sums["width_before"] if sums["width_before"] else None,
              pp_gained=100.*sums["gained"]/sums["windows"]))
    return out


def errors(rows):
    # Aggregate without publishing individual outage times.
    grouped = defaultdict(list)
    for r in rows:
        for key in ((r["panel"],r["contrast"],r["days"],r["method"]),
                    ("all","all","all",r["method"])):
            grouped[key].append(r)
    return [dict(panel=panel, contrast=pair, days=days, method=method, wrong=len(values),
                 candidates=sum(x["candidates"] for x in values),
                 can_remove=sum(x["possible"] for x in values),
                 removed=math.fsum(x["removed"] for x in values),
                 joint_only=math.fsum(x["joint_only"] for x in values))
            for (panel,pair,days,method),values in grouped.items()]


def main(a):
    plans = load_choices(a)
    prior = {(r["panel"],r["contrast"],int(r["days"])):r for r in read(a.panel/"recovery.csv")
             if r["subset"]=="all"}
    table, observed_errors, missing = [], [], []
    for panel in PANELS:
        t,g,p = panel_inputs(a,panel)
        original = observed(a.cache,panel)
        y = np.array([original.get(int(time),np.nan) for time in t])
        for h in [*range(24), -1]:
            phase = f"{h:02}" if h >= 0 else "pooled"
            keep = t%24 == h if h >= 0 else np.ones(len(t),bool)
            missing.append(natural(panel,phase,t[keep],g[keep],p[keep],y[keep]))
            if h == -1:
                continue
            ok = np.isfinite(y) & keep
            clock, groups, predictions, target = t[ok], g[ok], p[ok], y[ok]
            for days in LENGTHS:
                plan = plans.pop(f"{panel}_{phase}_{days}")
                for loss in LOSSES:
                    rows, details = metrics(clock, groups, predictions, target, days, plan, loss)
                    table.extend(dict(panel=panel,phase=phase,days=days,loss=loss,**r) for r in rows)
                    if not h and loss == "mse":
                        observed_errors.extend(mistakes(panel, days, clock, groups, predictions,
                                                       target, prior, details))
        print("Scored",panel,flush=True)
    check(not plans and len(table) == 2688 and len(missing) == 100 and len(observed_errors) == 210,
          "Incomplete evaluation")
    summary = aggregate(table)
    scores = {}
    for name,items in (("by-phase.csv",table),("summary.csv",summary),
                       ("natural.csv",missing),("mistakes.csv",errors(observed_errors)),("mistakes-local.csv",observed_errors)):
        write(a.out/name,items)
        scores[name] = sha(a.out/name)
    save(a.out/"scoring.json",dict(plan=DESIGN,choices=sha(a.out/"choice-seal.json"),
                                  computed_utc=now(),files=scores))
    print("Scored 3,308 midnight windows and 23 other phases. Run check.py before interpreting.")


if __name__ == "__main__":
    main(cli(__doc__))
