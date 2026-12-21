"""Evaluate the existing C5 full-history issuance rule on matched forecasts."""
import argparse
import csv
import hashlib
import json
from collections import Counter, defaultdict
from datetime import datetime,timedelta
from pathlib import Path
import numpy as np

PROTOCOL = "137d7803bf4ce0313eeb57d5dc25c127b21823e607c24218424f7b6e287ae0d4"
PAIRS = "b2c815c54784152099f59cd6098b59573845ee7bfee2fb565c8873aa08e1ce64"
FORECASTS = "4d634a38af65fe435243887875021b6bf3c9d76702f9976790ee3de5b4a94007"
SEED = 20261212
DRAWS = 4000
DESIGNS = ("uniform", "orbit", "orbit_speed", "orbit_shift")

def require(flag, message):
    if not flag:raise ValueError(message)

def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()

def read_rows(p):
    with p.open(encoding='utf-8-sig',newline='') as file:
        return list(csv.DictReader(file))

def clock(s):
    return datetime.fromisoformat(s.replace("Z","+00:00"))

def cells(labels,mask):
    groups=defaultdict(list)
    for i,label in enumerate(labels):groups[label].append(i)
    return [(label,np.asarray(idx),int(mask[idx].sum())) for label,idx in sorted(groups.items())]

def cell_report(group):
    return [dict(label=label,eligible=len(idx),kept=k,can_swap=0<k<len(idx)) for label,idx,k in group]

def simulate_mask(groups,real,rng,rotate):
    mask=np.zeros(len(real),dtype=bool)
    for _,idx,k in groups:
        if k==len(idx):mask[idx]=True
        elif k:
            if rotate:mask[idx]=np.roll(real[idx],rng.integers(len(idx)))
            else:mask[rng.choice(idx,size=k,replace=False)]=True
    return mask

def orbit_means(orbit,errors,valid,keep,total):
    positions=np.flatnonzero(valid & keep)
    group=orbit[positions]
    counts=np.bincount(group,minlength=total)
    sums=np.column_stack([np.bincount(group,weights=errors[positions,j],minlength=total) for j in (0,1)])
    means=np.full_like(sums,np.nan)
    np.divide(sums,counts[:,None],out=means,where=counts[:,None]>0)
    return means,counts

def metric(means):
    if means.ndim==2:means=means[None,:,:]
    rmse=np.sqrt(np.nanmean(means,axis=1))
    return np.column_stack((rmse,rmse[:,1]-rmse[:,0]))

def describe(values,observed):
    return dict(mean=float(values.mean()),central95=np.quantile(values,[.025,.975]).tolist(),
                fraction_at_or_below_observed=float(np.mean(values<=observed)))

def analyze(task,rows,forecast,official,mission_index):
    rows=sorted((r for r in rows if r["mission"]==task),key=lambda r:r["issue"])
    keys=[(r["mission"],r["issue"],r["target"]) for r in rows]
    require(set(keys)=={key for key in forecast if key[0]==task} and len(keys)==len(set(keys)),task)
    require(all(clock(r['last_bin'])==clock(r['issue'])-timedelta(hours=2)
                and clock(r['target'])==clock(r['issue'])+timedelta(hours=24) for r in rows),"C5 issue clock")
    hours=np.array([int(r["hours"]) for r in rows])
    last=np.array([float(r["last"]) for r in rows])
    require(np.isfinite(last).all() and np.all((hours>=1)&(hours<=24)),"C5 input history")
    real=hours==24
    orbit_ids,orbit=np.unique([r["orbit"] for r in rows],return_inverse=True)
    speed_bins=[("<400" if v<400 else "400-<550" if v<550 else ">=550") for v in last]
    n=len(rows); k=int(real.sum()); total=len(orbit_ids)
    orbit_group=cells([r["orbit"] for r in rows],real)
    matched_group=cells([r["orbit"]+"/"+speed for r,speed in zip(rows,speed_bins)],real)
    groups=(cells(["all"]*n,real),orbit_group,matched_group,orbit_group)

    # Branch membership and all predictors of the masks have been defined before outcome handling.
    truth=np.array([float(r["truth"]) if r["truth"] else np.nan for r in rows])
    valid=np.isfinite(truth)
    pred=np.column_stack(([float(r["ar"]) for r in rows],[forecast[q] for q in keys]))
    require(np.isfinite(pred).all(),"Incomplete forecast pair")
    errors=np.square(pred-truth[:,None])
    allmask=np.ones(n,dtype=bool)
    full,counts=orbit_means(orbit,errors,valid,allmask,total)
    retained,selected=orbit_means(orbit,errors,valid,real,total)
    omitted,missing=orbit_means(orbit,errors,valid,~real,total)
    full_score,selected_score,omitted_score=[metric(v)[0] for v in (full,retained,omitted)]
    require(np.all(counts>0) and np.all(selected>0),"No represented orbit under empirical rule")
    columns=["ar","chronos2","chronos2_minus_ar"]
    for name,summary,score in [('all',full,full_score),('complete_history',retained,selected_score)]:
        ref=official[task][name]
        expected=[ref['methods'][k]['rmse'] for k in ['ar','chronos2']]
        expected.append(ref['methods']['chronos2']['vs_ar']['delta'])
        require(np.allclose(expected,score,rtol=0,atol=1e-8),name)
    shifts=selected_score-full_score
    sampled=np.random.default_rng(SEED).integers(total,size=(10000,total))
    rb=metric(retained[sampled]); fb=metric(full[sampled])
    ci_shift=np.quantile(rb-fb,[.025,.975],axis=0).T
    ci_score=np.quantile(rb,[.025,.975],axis=0).T
    require(np.allclose(ci_score[2],official[task]["complete_history"]["methods"]["chronos2"]["vs_ar"]["ci95"],rtol=0,atol=1e-8),"Orbit bootstrap")
    loo=np.asarray([metric(np.delete(retained,i,axis=0))[0]-metric(np.delete(full,i,axis=0))[0]
                    for i in range(total)])
    count_by_year=[dict(year=year,eligible=len(idx),submitted=q,verifiable=int(valid[idx].sum()),
                        matched=int((valid[idx]&real[idx]).sum())) for year,idx,q in cells([r['issue'][:4] for r in rows],real)]
    result=dict(eligible=n,issued_under_rule=k,verifiable=int(valid.sum()),
                matched=int(np.sum(valid&real)),orbits=total,years=count_by_year,orbit_speed_cells=cell_report(matched_group),
                orbit_counts=[dict(orbit=str(name),full=int(counts[i]),complete=int(selected[i]),incomplete=int(missing[i])) for i,name in enumerate(orbit_ids)],
                complete=dict(zip(columns,selected_score.tolist())),full=dict(zip(columns,full_score.tolist())),
                incomplete=dict(zip(columns,omitted_score.tolist())),
                empirical_effect={key:dict(shift=float(shifts[j]),shift_ci95=ci_shift[j].tolist(),
                                    selected_ci95=ci_score[j].tolist(),omit_one_range=[float(loo[:,j].min()),float(loo[:,j].max())])
                                  for j,key in enumerate(columns)},random_masks={})
    for d,(name,group) in enumerate(zip(DESIGNS,groups),1):
        rng=np.random.default_rng(SEED+1000*mission_index+d)
        scores=np.empty((DRAWS,len(columns)))
        totals=np.empty(DRAWS,dtype=int)
        orbit_coverage=np.empty(DRAWS,dtype=int)
        for j in range(DRAWS):
            picked=simulate_mask(group,real,rng,name=="orbit_shift")
            require(picked.sum()==k,"Randomized issue count")
            if j in (0,DRAWS-1):require(all(picked[idx].sum()==count for _,idx,count in group),"Stratum drift")
            means,observed_n=orbit_means(orbit,errors,valid,picked,total)
            totals[j]=int(observed_n.sum())
            orbit_coverage[j]=int((observed_n>0).sum())
            require(totals[j]>0,"No matched issues")
            scores[j]=metric(means)[0]
        result["random_masks"][name]=dict(seed=SEED+1000*mission_index+d,draws=DRAWS,
                matched_range=[int(totals.min()),int(totals.max())],
                scored_orbit_range=[int(orbit_coverage.min()),int(orbit_coverage.max())],
                draws_losing_orbit=int((orbit_coverage<total).sum()),
                shift={key:describe(scores[:,j]-full_score[j],shifts[j]) for j,key in enumerate(columns)})
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for name in ["kit","run","out"]:parser.add_argument("--"+name,type=Path,required=True)
    args=parser.parse_args()
    ledger=args.run/'c5/base/daily_pairs.csv'; forecasts=args.kit/'c5/results/chronos2.csv'
    require(sha(Path(__file__).with_name('protocol.md'))==PROTOCOL,"Frozen protocol")
    require(sha(ledger)==PAIRS and sha(forecasts)==FORECASTS and
            FORECASTS==json.loads(forecasts.with_suffix(".json").read_bytes())["prediction_sha256"],"Input digest mismatch")
    rows=read_rows(ledger)
    submitted=read_rows(forecasts)
    forecasts_by_key={(r["mission"],r["issue"],r["target"]):float(r["chronos2"]) for r in submitted}
    require(len(rows)==len(submitted)==len(forecasts_by_key)==711,"Forecast universe")
    official=json.loads((args.run/'c5/frozen/score.json').read_bytes())
    output=dict(protocol_sha256=PROTOCOL,pairs_sha256=PAIRS,forecasts_sha256=sha(forecasts),
                code_sha256=sha(Path(__file__)),tasks={})
    for i,task in enumerate(["solo","psp"],1):
        r=analyze(task,rows,forecasts_by_key,official,i)
        output["tasks"][task]=r
        print(task,r['eligible'],r['issued_under_rule'],r['matched'],r["empirical_effect"])
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with args.out.open('x',encoding='utf8',newline='') as f:
        f.write(json.dumps(output,indent=2,allow_nan=False)+'\n')

if __name__=="__main__":
    main()
