"""Recheck leaderboards with endpoint losses, separate inputs and interior-point LPs.

The production scorer uses centered loss differences and dual simplex.
This calculation uses actual squared errors at the two endpoints. It also
checks every stored mixture against the two endpoint losses for every hour.
"""
import argparse
from itertools import combinations,product
import json
from pathlib import Path
import numpy as np
from scipy.optimize import linprog
from check_inputs import rebuild
from check_scores import row_weights
from data import PANELS,read,require,save,write,hashfile

ENTRIES = "RSM"
TOL = 1.e-9


def interior(low,high):
    """Fraction of the way from the lower to the upper endpoint, per target."""
    const = low.sum(axis=0)
    delta = high-low
    delta = delta[(delta!=0).any(axis=1)]
    size = len(delta)
    if not size:
        return float(const.min())
    result = linprog(np.r_[-1.,np.zeros(size)],A_ub=np.c_[np.ones(len(const)),-delta.T],
                     b_ub=const,bounds=[(None,None)]+[(0.,1.)]*size,method="highs-ipm",
                     options=dict(primal_feasibility_tolerance=1.e-9,dual_feasibility_tolerance=1.e-9))
    require(result.success,"Primal check: "+result.message)
    actual = np.min(const+np.clip(result.x[1:],0,1) @ delta)
    require(abs(actual-result.x[0])<1.e-6,"Witness feasibility")
    return float(actual)


def audit(cache,out):
    doc = json.loads((out/"winner-certificates.json").read_bytes())
    require(doc["design"]==hashfile(Path(__file__).with_name("leaderboard-design.md")),"Plan changed")
    decisions = read(out/"winners.csv")
    products = read(out/"joint-winners.csv")
    require(len(doc["records"])==len(products)==104 and len(decisions)==208,"Panel count")
    proof,errors,more = [],[],[]
    expected_grid = {(panel,phase,box) for panel in PANELS for phase in [f"{i:02d}" for i in range(24)]+["pooled"]
                     for box in ([(125,1000),(0,1500)] if phase=="00" else [(125,1000)])}
    for panel in PANELS:
        rows,truth,_ = rebuild(cache,out,panel)
        forecasts = np.array([[[float(r[k] or r[sub]) for k in ("relaxed","strict","median")]
                               for sub in ("constant","last")] for r in rows])
        groups = np.array([r["group"] if panel in ("psp","solo") else "all" for r in rows])
        phases = np.array([r["issue_utc"][11:13] for r in rows])
        for i,record in enumerate(doc["records"]):
            if record["panel"]!=panel:
                continue
            phase = record["phase"]
            box = record["low"],record["high"]
            expected_grid.remove((panel,phase,box))
            mask = phases==phase if phase!="pooled" else np.ones(len(rows),bool)
            y,x,g = truth[mask],forecasts[mask],groups[mask]
            n = len(y)
            w = row_weights(g,np.ones(n,bool))
            known = np.isfinite(y)
            wm = row_weights(g,known)
            measured_loss = np.sum(wm[known,None,None]*(x[known]-y[known,None,None])**2,axis=0)
            scores = [w[:,None,None]*(x-np.where(known,y,end)[:,None,None])**2 for end in box]
            def checked(item):
                require((item["panel"],item["phase"],int(item["low"]),int(item["high"]),
                         int(item["scheduled"]),int(item["measured"]))==
                        (panel,phase,*box,n,known.sum()),"Grid alignment")
            checked(record)
            result = record["analysis"]
            require(result["limits"]==list(box) and result["unknown_targets"]==n-known.sum(),"Unknown count")

            def gaps(policy,candidate):
                return [(policy,ENTRIES.index(r),ENTRIES.index(candidate))
                        for r in ENTRIES if r!=candidate]

            def solve(label,comparisons,r):
                a,b = [np.column_stack([loss[:,p,u]-loss[:,p,v] for p,u,v in comparisons])
                       for loss in scores]
                mix = np.asarray(r["mixture"])
                require((mix>=0).all() and abs(mix.sum()-1)<1.e-12,"Dual weights")
                ceiling = float(np.maximum(a @ mix,b @ mix).sum())
                marginal = np.maximum(a,b).sum(axis=0)
                floor = np.minimum(a,b).sum(axis=0)
                actual = interior(a,b)
                errors.append(max(abs(ceiling-actual),abs(actual-r["upper"]),
                                  abs(actual-r["lower"]),r["loss_check"]))
                require(errors[-1]<1.e-6,f"Certificate mismatch for {panel}, {label}")
                allowed = "yes" if actual>TOL else "no"
                require(r["feasible"]==allowed or r["feasible"]=="ambiguous","Winner sign")
                proof.append(dict(panel=panel,phase=phase,low=box[0],high=box[1],entry=label,
                                  margin=actual,upper=ceiling,decision=r["feasible"]))
                return a,b,marginal,floor,actual
            names = []
            for j,policy in enumerate(result["policies"]):
                tab = decisions[2*i+j]
                checked(tab)
                require(tab["policy"]==("constant","last")[j],"Policy order")
                measured = measured_loss[j]
                require(tab["measured_top"]=="".join(nm for nm,l in zip(ENTRIES,measured)
                                                       if l<=measured.min()+TOL),"Measured winner")
                allowed,possible,must,can_tie,regret = [],[],[],[],[]
                for candidate in ENTRIES:
                    r = policy["entries"][candidate]
                    _,_,mx,mn,m = solve(str(j+1)+candidate,gaps(j,candidate),r)
                    if mx.min()>TOL:
                        allowed.append(candidate)
                    if m>TOL:
                        possible.append(candidate)
                    if mn.min()>TOL:
                        must.append(candidate)
                    if mn.min()<=TOL and m>=-TOL:
                        can_tie.append(candidate)
                    regret.append(max(0.,-min(mn)))
                    require(max(abs(float(tab["regret_"+candidate])-regret[-1]),
                                abs(r["worst_regret"]-regret[-1]))<1.e-6,"Regret")
                optimum = [k for k,x0 in zip(ENTRIES,regret) if x0<=min(regret)+TOL]
                names.append(possible)
                for value,k,col in [(possible,"possible","possible"),(allowed,"contenders","separate"),
                                    (can_tie,"top_tie","possible_tie"),(must,"guaranteed","guaranteed"),
                                    (optimum,"min_regret","minimax")]:
                    require(policy[k]==value and tab[col]=="".join(value),"Winner set: "+col)
                require(tab["removed"]=="".join(z for z in allowed if z not in possible)
                        and int(tab["measured_outside"])==int(not set(optimum)&set(tab["measured_top"]))
                        and not tab["ambiguous"],"Unresolved decision or summary")
            joint = products[i]
            checked(joint)
            possible,removed,extras = [],[],[]
            pairs = ["".join(t) for t in product(*names)]
            require(joint["contenders"].split()==pairs==["".join(r["winners"]) for r in result["joint"]],
                    "Cartesian product")
            for winners,r in zip(pairs,result["joint"]):
                rules = gaps(0,winners[0])+gaps(1,winners[1])
                a,b,_,_,m = solve(winners,rules,r)
                if m>TOL:
                    possible.append(winners)
                    continue
                removed.append(winners)
                tests = [interior(a[:,combo],b[:,combo]) for combo in combinations(range(4),2)]
                require(r["all_pairs_pass"]==(min(tests)>TOL),"Pair-check mismatch")
                if min(tests)>TOL:
                    extras.append(winners)
                more.append(dict(panel=panel,phase=phase,low=box[0],high=box[1],winners=winners,
                                 full_margin=m,smallest_two_margin=min(tests),
                                 **{"pair_"+u+v:s for (u,v),s in zip(combinations("1234",2),tests)}))
            require(joint["possible"].split()==possible and joint["removed"].split()==removed
                    and joint["beyond_pairs"].split()==extras and not joint["ambiguous"],"Joint summary")
        print("Rechecked",panel,flush=True)
    require(not expected_grid,"Missing schedules")
    write(out/"winner-margins.csv",proof)
    write(out/"winner-pairs.csv",more)
    record = dict(status="passed",problems=len(errors),extra_pair_checks=6*len(more),
                  max_discrepancy=max(errors),counts=dict(policy=len(decisions),joint=len(products)),
                  files={name:hashfile(out/name) for name in ("winners.csv","joint-winners.csv",
                         "winner-certificates.json","winner-margins.csv","winner-pairs.csv")})
    save(out/"winner-check.json",record)
    print(record["problems"],"first-place checks, maximum error",record["max_discrepancy"])


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a = p.parse_args()
    audit(a.cache,a.out)
