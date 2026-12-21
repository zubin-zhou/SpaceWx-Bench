"""Fixed three-service winner sets on the four D3 transfer schedules."""
import argparse
import json
from hashlib import sha256
from pathlib import Path
import sys
import numpy as np
from data import read, require, write, save, hour, hashfile, design, PANELS
from score import stream, weights, RULES
sys.path.insert(0,str(Path(__file__).resolve().parents[2]/"benchmark"))
from possible_winners import analyze
from joint_bounds import TOL

HERE = Path(__file__).resolve().parent
PLAN = "94e7c69918faf8c4eab1acdadc6cd0cff33cbc1deb2e8dfeae24babf48e837bf"
NAMES = ["R","S","M"]


def check_panel(panel, table, seal, rows, text):
    h = hashfile(table)
    require(h==seal["files"][table.name],"Prediction seal")
    if panel=="pvo":
        check = sha256()
        for row in rows:
            part = dict(row)
            for k in ("strict","relaxed","median","h1_strict","h1_relaxed","last"):
                if part[k]:
                    part[k] = format(float(part[k]),".8f")
            check.update((",".join(part.values())+"\n").encode("ascii"))
        require(check.hexdigest() in text,"PVO projection hash")
    else:
        require(h in text,"Unregistered forecasts")


def one(panel, phase, limits, x, y, keys, g):
    valid = np.isfinite(y)
    uniform = panel in ("solo_later","pvo")
    wm = weights(g,valid,uniform)
    ws = weights(g,np.ones(len(y),bool),uniform)
    result = analyze(NAMES,x,y,ws,limits,keys)
    require(result["targets"]==result["rows"],"Unexpected repeated targets on a single phase")
    loss = np.sum(wm[:,None,None]*np.where(valid[:,None,None],(x-y[:,None,None])**2,0.),axis=0)
    base = dict(panel=panel,phase=phase,low=limits[0],high=limits[1],scheduled=len(y),
                measured=int(valid.sum()))
    records = []
    for j, policy in enumerate(result["policies"]):
        winners = [k for i,k in enumerate(NAMES) if loss[j,i]<=min(loss[j])+TOL] if valid.any() else []
        amb = [k for k,v in policy["entries"].items() if "ambiguous" in (v["feasible"],v["top_tie"])]
        ruled = [k for k,v in policy["entries"].items() if v["pairwise"] and v["feasible"]=="no"]
        regrets = [policy["entries"][k]["worst_regret"] for k in NAMES]
        records.append(dict(**base,policy=RULES[j],measured_top="".join(winners),
                            separate="".join(policy["contenders"]),possible="".join(policy["possible"]),
                            removed="".join(ruled),guaranteed="".join(policy["guaranteed"]),
                            possible_tie="".join(policy["top_tie"]),ambiguous="".join(amb),
                            regret_R=regrets[0],regret_S=regrets[1],regret_M=regrets[2],
                            minimax="".join(policy["min_regret"]),
                            measured_outside=int(bool(winners) and not set(winners)&set(policy["min_regret"]))))
    both = result["joint"]
    def labels(choice):
        return " ".join("".join(x["winners"]) for x in both if choice(x))
    joint = dict(**base,contenders=labels(lambda x:True),possible=labels(lambda x:x["feasible"]=="yes"),
                 removed=labels(lambda x:x["feasible"]=="no"),
                 beyond_pairs=labels(lambda x:x.get("all_pairs_pass",False)),
                 ambiguous=labels(lambda x:x["feasible"]=="ambiguous"))
    return records,joint,dict(**base,analysis=result)


def run(cache,out):
    design()
    plan = HERE/"leaderboard-design.md"
    require(hashfile(plan)==PLAN,"Wrong first-place protocol")
    text = plan.read_text(encoding="utf8")
    seal = json.loads((out/"forecast-seal.json").read_bytes())
    schedules = json.loads((out/"calendars.json").read_bytes())
    require(hashfile(out/"calendars.json")==seal["calendars_sha256"],"Schedule seal")
    policies,joint,certs = [],[],[]
    for panel in PANELS:
        path = out/(panel+"-issuance-local.csv")
        data = read(path)
        check_panel(panel,path,seal,data,text)
        schedule = out/(panel+"-calendar.csv")
        require(hashfile(schedule)==schedules["files"][schedule.name],"Calendar changed")
        keys = read(schedule)
        require([{k:r[k] for k in keys[0]} for r in data]==keys,"Issuance times")
        values,_ = stream(cache,panel)
        targets = np.array([r["target_utc"] for r in data])
        y = np.array([values.get(hour(k),np.nan) for k in targets])
        g = np.array([r["group"] for r in data])
        clocks = np.array([int(r["issue_utc"][11:13]) for r in data])
        def vec(key):
            return np.array([float(r[key] or "nan") for r in data])
        core = np.column_stack([vec(k) for k in ("relaxed","strict","median")])
        fallback = np.column_stack([vec(k) for k in RULES])
        x = np.where(np.isfinite(core[:,None,:]),core[:,None,:],fallback[:,:,None])
        for j in [*range(24),-1]:
            take = clocks==j if j>=0 else np.ones(len(y),bool)
            phase = f"{j:02d}" if j>=0 else "pooled"
            for limits in ([(125,1000),(0,1500)] if j==0 else [(125,1000)]):
                p,q,c = one(panel,phase,limits,x[take],y[take],targets[take],g[take])
                policies.extend(p)
                joint.append(q)
                certs.append(c)
        print("Checked possible first places",panel,flush=True)
    require(len(policies)==208 and len(joint)==104,"Missing leaderboard cell")
    write(out/"winners.csv",policies)
    write(out/"joint-winners.csv",joint)
    save(out/"winner-certificates.json",dict(design=PLAN,records=certs))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    a = p.parse_args()
    run(a.cache,a.out)
