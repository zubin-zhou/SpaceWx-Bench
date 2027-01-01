"""D1 coverage and RMSE contrasts using full parent-calendar blocks."""
import argparse
import csv
from datetime import datetime
import hashlib
import json
from pathlib import Path
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from numeric_identity import match

LEDGER = "015cacc82ebb398ae7e06119b1cebf308ceae421269c21af89688b37a13a2ff6"
DRAWS = 2000
SEED = 314159


def read(path):
    if not match(path.read_bytes(), LEDGER):
        raise ValueError("Rebuild the frozen Wind ledger")
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def values(rows, key):
    return np.asarray([float(r[key]) if r[key] else np.nan for r in rows])


class Blocks:
    def __init__(self, rows):
        self.year=np.array([int(r["issue_utc"][:4]) for r in rows])
        days=np.array([datetime.fromisoformat(r["issue_utc"][:-1]).timetuple().tm_yday-1 for r in rows])
        codes=self.year*100+days//27
        self.keys,self.idx=np.unique(codes,return_inverse=True)
        rng=np.random.default_rng(SEED)
        weights=np.zeros((DRAWS,len(self.keys)),dtype=np.int16)
        for y in sorted(set(self.year)):
            ids=np.flatnonzero(self.keys//100==y)
            draws=rng.choice(ids,(DRAWS,len(ids)))
            np.add.at(weights,(np.arange(DRAWS)[:,None],draws),1)
        self.weights=weights.astype(float)

    def samples(self, err, mask):
        # The draws include all scheduled blocks, including those without usable rows.
        mask=mask & np.isfinite(err)
        g=self.idx[mask]
        totals=np.bincount(g,weights=err[mask]**2,minlength=len(self.keys))
        counts=np.bincount(g,minlength=len(self.keys))
        draws=self.weights @ np.column_stack([totals,counts])
        den=draws[:,1]
        mse=np.divide(draws[:,0],den,out=np.full(len(den),np.nan),where=den>0)
        return int(mask.sum()),int((counts>0).sum()),float(totals.sum()/counts.sum()) if mask.any() else None,mse

    def compare(self, left, right, group_a, group_b, standardize=False):
        a,b=self.samples(left,group_a),self.samples(right,group_b)
        if not a[0] or not b[0]:
            return None
        stable=min(a[1],b[1])>=2
        if standardize:
            # Freeze the same calendar-year distribution on both sides.
            groups=[]
            for y in sorted(set(self.year)):
                keep=self.year==y
                x,z=self.samples(left,group_a&keep),self.samples(right,group_b&keep)
                if x[0] and z[0]:
                    groups.append((int(keep.sum()),x,z))
            if not groups:
                return None
            total=sum(n for n,_,_ in groups)
            def combine(j):
                return sum(n*pair[j][2] for n,*pair in groups)/total, sum(n*pair[j][3] for n,*pair in groups)/total
            u,x=combine(0)
            v,y=combine(1)
        else:
            u,x=a[2:]
            v,y=b[2:]
        diff=np.sqrt(x)-np.sqrt(y)
        diff=diff[np.isfinite(diff)]
        return dict(n_a=a[0],n_b=b[0],a_rmse=float(np.sqrt(u)),b_rmse=float(np.sqrt(v)),
                    delta_rmse=float(np.sqrt(u)-np.sqrt(v)),delta_mse=float(u-v),
                    groups_a=a[1],groups_b=b[1],valid_draws=len(diff),
                    ci95=np.quantile(diff,[.025,.975]).tolist() if stable and len(diff)>=.95*DRAWS else None)


def run(path):
    rows=read(path)
    blocks=Blocks(rows)
    get=lambda name:values(rows,name+"_nt")
    y,strict,filled=get("truth"),get("strict"),get("filled")
    known=np.isfinite(y)
    ready=np.isfinite(strict)
    if not (np.array_equal(ready,values(rows,"complete")==1)
            and np.array_equal(ready&known,values(rows,"legacy_member")==1)
            and np.array_equal(strict[ready],filled[ready])):
        raise ValueError("Coverage mismatch")
    refs={k:get(k) for k in ["mean","persistence","field"]}
    models={"filled":filled, **{"strict_"+m:np.where(ready,strict,get(m)) for m in ("persistence","strong")}}
    masks={"calendar":np.ones(len(y),dtype=bool),"retained":ready,"added":~ready,
           "plasma_gaps":np.array([r["reason"]=="plasma_gaps" for r in rows]),
           "magnetic_gaps":np.array([r["reason"]=="magnetic_gaps" for r in rows])}
    for year in sorted(set(blocks.year)):
        masks[str(year)]=blocks.year==year
        masks["omit_"+str(year)]=blocks.year!=year
    gaps=sorted([g for g in np.split(np.flatnonzero(~ready),np.flatnonzero(np.diff(np.flatnonzero(~ready))>1)+1)],key=len)
    longest=gaps[-1]
    masks["omit_longest_gap"]=~np.isin(np.arange(len(y)),longest)
    detail={}
    for key,mask in masks.items():
        r=mask&known
        old,add=r&ready,r&~ready
        counts=dict(eligible=int(mask.sum()),verified=int(r.sum()),complete=int((ready&mask).sum()),
                    complete_verified=int(old.sum()),incomplete=int((mask&~ready).sum()),incomplete_verified=int(add.sum()),
                    latest_missing=int((mask&~np.isfinite(get("latest"))).sum()))
        errors={k:float(np.sqrt(np.mean((v[r]-y[r])**2))) for k,v in {**refs,**models}.items()}
        difficulty={k:blocks.compare(v-y,v-y,add,old) for k,v in refs.items()}
        policy={k:blocks.compare(filled-y,v-y,r,r) for k,v in models.items() if k!="filled"}
        detail[key]=dict(counts=counts,rmse_nt=errors,added_minus_retained=difficulty,filled_minus_policy=policy)
    standardized={k:blocks.compare(v-y,v-y,known&~ready,known&ready,True) for k,v in refs.items()}
    checks={}
    for k in ("strict_persistence","strict_strong"):
        gap=lambda name:detail[name]["filled_minus_policy"][k]["delta_mse"]
        check=gap("calendar")-gap("added")*(known&~ready).sum()/known.sum()
        if abs(check)>1e-10:
            raise ValueError("Unreconciled calendar MSE")
        checks[k]=float(check)
    return dict(ledger_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),units="nT",draws=DRAWS,seed=SEED,
                longest_gap=dict(first=rows[longest[0]]["issue_utc"],last=rows[longest[-1]]["issue_utc"],
                                 scheduled=len(longest),observed=int(known[longest].sum())),
                strata=detail,common_year_weights=standardized,mse_residual_nt2=checks)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--ledger",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    report=run(args.ledger)
    with args.out.open("x",encoding="utf-8",newline="\n") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print(json.dumps(report["strata"]["calendar"]))
