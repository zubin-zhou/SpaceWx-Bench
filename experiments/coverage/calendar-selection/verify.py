"""Independently check the published contrasts, contribution identities and paired intervals."""
import argparse
import csv
from hashlib import sha256
import json
import math
from pathlib import Path

import numpy as np


def js(path):
    return json.loads(path.read_bytes())


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


class Audit:
    def __init__(self):
        self.n = 0
        self.max_error = 0.

    def compare(self, x, y):
        if isinstance(x, (list,tuple)):
            for i,j in zip(x,y,strict=True):
                self.compare(i,j)
            return
        e = abs(x-y)
        check(e <= 1e-8, f"{x} != {y}")
        self.max_error = max(self.max_error,float(e))
        self.n += 1


def independent_d2(rows):
    """Count time-slot multiplicities by integrating sampled block edges."""
    rng = np.random.default_rng(314159)
    totals = {}
    for year in ("2023","2024","2025"):
        frame = [r for r in rows if r["issue_utc"].startswith(year)]
        n = len(frame)
        y = np.array([float(r["truth_nt"]) for r in frame])
        p = np.array([float(r["latest_dst"]) for r in frame])
        kept = np.array([int(r["legacy_member"])==1 for r in frame])
        off = np.array([r["episode_id"]!="2024-05-10T19:00:00Z" for r in frame])
        reps, step = 4000, 224
        start = rng.integers(0,n,(reps,math.ceil(n/step)))
        end = start + np.minimum(step,n-np.arange(0,n,step))
        edges = np.zeros((reps,n+step),dtype=np.int16)
        np.add.at(edges,(np.arange(reps)[:,None],start),1)
        np.add.at(edges,(np.arange(reps)[:,None],end),-1)
        times = edges.cumsum(axis=1,dtype=np.int16)
        times[:,:step] += times[:,n:]
        weights = times[:,:n].astype(float)
        check((weights.sum(axis=1)==n).all(),"Circular resampling length")
        for label, err in [("persistence",(y-p)**2), ("zero_exploratory",y**2)]:
            for scope, mask in [("calendar",np.ones(n,bool)),("without_may_episode",off),(year,np.ones(n,bool))]:
                key = (label,scope)
                values = np.column_stack([v for keep in (False,True)
                                          for v in ((kept==keep)*mask,(kept==keep)*mask*err)])
                totals[key] = totals.get(key,0.) + weights @ values
    for key, draws in totals.items():
        n,x,m,y = draws.T
        check((n*m>0).all(),"Empty D2 stratum")
        totals[key] = np.percentile(np.sqrt(x/n)-np.sqrt(y/m),[2.5,97.5]).tolist()
    return totals


def verify(args):
    test = Audit()
    same = test.compare
    report = js(args.out/"report.json")
    for group, count in [("policy",9),("selection",13)]:
        table = read(args.out/(group+".csv"))
        check(len(table)==len(report[group])==count,"Missing rows")
        for row, item in zip(table,report[group]):
            check(row == {k:("" if v is None else str(v)) for k,v in item.items()},"CSV mismatch")
    for name, expected in report["input_sha256"].items():
        group,path = name.split("/",1)
        check(sha256((getattr(args,group)/path).read_bytes()).hexdigest()==expected,"Input drift")
    check(sha256(Path(__file__).with_name("protocol.md").read_bytes()).hexdigest()==report["protocol_sha256"],
          "Protocol drift")
    d1 = js(args.d1/"scores.json")["strata"]["calendar"]
    d2 = js(args.d2/"study.json")["grid"]["native_tree_vs_strict_tree"]["strata"]
    d3 = js(args.d3/"scores.json")["directions"]
    wind = read(args.d1/"ledger.csv")
    grid = read(args.d2/"inputs/grid.csv")
    trees = read(args.d2/"baselines/grid.csv")
    ships = read(args.d3/"ledger.csv")
    for x,y in zip(grid,trees,strict=True):
        check(x["issue_utc"]==y["issue_utc"],"Issue alignment")
        x.update(y)
    cis = independent_d2(grid)

    def records(row):
        label,task = row["scope"],row["task"]
        source = {"D1":wind,"D2":grid,"D3":ships}[task]
        for r in source:
            if task=="D3" and (r["in_domain"]!="1" or r["mission"]!=row["target"]):
                continue
            if label.isdigit() and not r["issue_utc"].startswith(label):
                continue
            if label=="without_may_episode" and r["episode_id"]=="2024-05-10T19:00:00Z":
                continue
            yield r

    for row in report["selection"]+report["policy"]:
        task,kind = row["task"],"reference" in row
        target = row["target"]
        cases = list(records(row))
        def known(c):
            return bool(c["truth_kms" if task=="D3" else "truth_nt"])
        def old(c):
            return bool(c[{"D1":"strict_nt","D2":"strict_tree","D3":"ar_kms"}[task]])
        check(len(cases)==row["scheduled"] and sum(map(known,cases))==row["measured"],"Roster size")
        for gate,key in [(True,"retained"),(False,"excluded")]:
            part = [r for r in cases if old(r)==gate]
            n = sum(map(known,part))
            same([len(part), n, len(part)-n],[row[key],row[key+"_measured"],row[key+"_unknown"]])
        if kind:
            got = [row["excluded_rmse"],row["retained_rmse"],row["excluded_minus_retained"]]
            if task=="D2":
                def error(r):
                    p = float(r["latest_dst"]) if row["reference"]=="persistence" else 0.
                    return (p-float(r["truth_nt"]))**2
                def score(seq):
                    return math.sqrt(math.fsum(error(r) for r in seq)/len(seq))
                x,y = [score([r for r in cases if old(r)==gate]) for gate in (False,True)]
                same(got,[x,y,x-y])
                same(row["all_measured_rmse"], score(cases))
                ci = cis[row["reference"],row["scope"]]
            else:
                if task=="D1":
                    ref = d1["added_minus_retained"]["mean"]
                    same(row["all_measured_rmse"],d1["rmse_nt"]["mean"])
                else:
                    ref = d3[target]["measured_difficulty"]["added_minus_legacy"]["constant"]
                    same(row["all_measured_rmse"],d3[target]["strata"]["calendar"]["errors"]["constant"]["orbit_rmse"])
                same(got,[ref["a_rmse"],ref["b_rmse"],ref["delta_rmse"]])
                ci = ref["ci95"]
        else:
            got = [row["expanded_rmse"],row["strict_rmse"],row["expanded_minus_strict"]]
            if task=="D2":
                ref = d2["without_may2024" if row["scope"]=="without_may_episode" else row["scope"]]
                same(got, [*ref["policy"]["rmse_nt"],ref["policy"]["delta_nt"]])
                same(row["common_rmse"],ref["paired"]["rmse_nt"][0])
                ci = ref["policy"]["interval"]["delta_ci95_nt"]
            else:
                if task=="D1":
                    arm = "strict_strong" if row["fallback"]=="field_ridge" else "strict_persistence"
                    ref = d1["filled_minus_policy"][arm]
                else:
                    more = d3[target]["relaxed_minus_strict"]["calendar"]
                    same([row["calendar_lower_mse"],row["calendar_upper_mse"]],more["all_truth_delta_mse_bounds"])
                    ref = more["observed"]
                same(got,[ref["a_rmse"],ref["b_rmse"],ref["delta_rmse"]])
                ci = ref["ci95"]

            def forecasts(r):
                if task=="D1":
                    key = "strong_nt" if row["fallback"]=="field_ridge" else "persistence_nt"
                    return r["filled_nt"],r["strict_nt"],r[key]
                if task=="D2":
                    return r["native_tree"],r["strict_tree"],r["latest_dst"]
                return r["relaxed_ar_kms"],r["ar_kms"],"400"

            groups = {}
            new, measured, differing, absent = 0,0,0,0
            for r in cases:
                a,b,f = forecasts(r)
                changed = bool(a and not b)
                new += changed
                absent += not a
                x,y = float(a or f),float(b or f)
                if not known(r):
                    differing += x!=y
                    continue
                measured += changed
                z = float(r["truth_kms" if task=="D3" else "truth_nt"])
                groups.setdefault(r.get("orbit","all"),[]).append((changed,(x-z)**2-(y-z)**2,
                                                                     (x-z)**2 if b else None))
            same([new,measured,differing,absent],[row["new_issues"],row["new_measured"],
                                                row["different_unverified"],row["still_unissued"]])
            mass,term,common = [],[],[]
            for group in groups.values():
                mass.append(sum(c for c,_,_ in group)/len(group))
                term.append(math.fsum(l for c,l,_ in group if c)/len(group))
                old_errors = [v for _,_,v in group if v is not None]
                common.append(math.fsum(old_errors)/len(old_errors))
            gap, share = math.fsum(term)/len(term), math.fsum(mass)/len(mass)
            same([share,gap,gap,gap/share,math.sqrt(math.fsum(common)/len(common)),0.],
                 [row["new_measured_weight"],row["new_conditional_mse_gap"]*share,
                  row["weighted_mse_contribution"],row["new_conditional_mse_gap"],
                  row["common_rmse"],row["common_delta"]])
            same(gap,row["measured_mse_gap"])
        same([row["lower95"],row["upper95"]],ci)
    files = ["selection.csv","policy.csv","report.json"]
    return dict(status="passed",checks=test.n,max_abs_error=test.max_error,atol=1e-8,
                d2_reference_intervals_recomputed=len(cis),
                files={n:sha256((args.out/n).read_bytes()).hexdigest() for n in files})


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for option in ("d1","d2","d3","out"):
        p.add_argument("--"+option,type=Path,required=True)
    args=p.parse_args()
    result=verify(args)
    with (args.out/"verification.json").open("x",encoding="utf-8",newline="\n") as out:
        json.dump(result,out,allow_nan=False,indent=2)
        out.write("\n")
    print(json.dumps(result))
