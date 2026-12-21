"""Paired fallback sensitivity on SpaceWx-Bench calendar-v1. Python 3.11 + NumPy."""
import argparse
import csv
import hashlib
import json
from itertools import combinations
from datetime import datetime
from pathlib import Path
import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark" / "issue_grid"))
from numeric_identity import match
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark"))
from joint_bounds import joint_mse, nonnegative_outcomes

TASKS = {"wind-field-grid": "wind", "dst-grid": "dst",
         "psp-to-solo-grid": "solo", "solo-to-psp-grid": "psp"}
HASH = {"wind":"015cacc82ebb398ae7e06119b1cebf308ceae421269c21af89688b37a13a2ff6",
        "dst":"366ad629e3ff70296efa5c6901c44b30fce3ac16ee2fa0a80300236316e8349a",
        "d3":"ab843f718ee24a479575ae52804e1c23e38a8fc6d73094aa6751c456818502be"}
HEADER = ["issue_utc","target_utc","prediction"]


def check(ok, note):
    if not ok:
        raise ValueError(note)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    with path.open(encoding="utf-8",newline="") as handle:
        return list(csv.DictReader(handle))


def write(path, data):
    with path.open("x",encoding="utf-8",newline="") as handle:
        writer=csv.DictWriter(handle,fieldnames=list(data[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(data)


def save(path, obj):
    with path.open("x",encoding="utf-8",newline="\n") as handle:
        json.dump(obj,handle,indent=2,allow_nan=False)
        handle.write("\n")


def clocks(row):
    return row["issue_utc"], row["target_utc"]


def submission(path, rows, total=False):
    index={clocks(row):i for i,row in enumerate(rows)}
    check(len(index)==len(rows),"Duplicate calendar key")
    pred=np.full(len(rows),np.nan)
    with path.open("r",encoding="utf-8-sig",newline="") as handle:
        stream=csv.reader(handle,strict=True)
        check(next(stream,None)==HEADER,"Specify only issue_utc,target_utc,prediction")
        for line in stream:
            check(len(line)==3 and tuple(line[:2]) in index,"Unregistered issue or target")
            i=index[tuple(line[:2])]
            x=float(line[2])
            check(np.isfinite(x) and not np.isfinite(pred[i]),"Nonfinite or duplicate forecast")
            pred[i]=x
    check(not total or np.isfinite(pred).all(),"Alternate fallback must cover every scheduled time")
    return pred


def ledger(run, target):
    kind=target if target in ("wind","dst") else "d3"
    table=run/{"wind":"input-grid/d1/ledger.csv","dst":"dst-grid/inputs/grid.csv",
               "d3":"input-grid/d3/ledger.csv"}[kind]
    check(match(table.read_bytes(),HASH[kind]),"Use the original calendar-v1 replay ledgers")
    rows=read(table)
    if kind=="d3":
        rows=[r for r in rows if r["mission"]==target and r["in_domain"]=="1"]
    def val(key):
        return np.array([float(r[key] or "nan") for r in rows])
    if kind=="wind":
        return rows,val("truth_nt"),{"persistence":val("persistence_nt"),
                  "field-ridge":val("strong_nt"),"training-mean":val("mean_nt")}
    if kind=="dst":
        return rows,val("truth_nt"),{"persistence":val("latest_dst")}
    constant=np.full(len(rows),400.)
    latest=val("latest_kms")
    return rows,val("truth_kms"),{"fixed-400":constant,"last-then-400":np.where(np.isfinite(latest),latest,constant)}


class Calendar:
    """Recompute denominators inside each draw, retaining the calendar's masks."""
    def __init__(self,target,rows):
        self.space=target in ("solo","psp")
        self.dst=target=="dst"
        self.target=target
        years=np.array([int(r["issue_utc"][:4]) for r in rows])
        rng=np.random.default_rng(20261212 if self.space else 314159)
        if self.space:
            keys,self.codes=np.unique([r["orbit"] for r in rows],return_inverse=True)
            self.n=len(keys)
            self.draws=rng.integers(self.n,size=(10000,self.n))
        else:
            days=np.array([datetime.fromisoformat(r["issue_utc"][:-1]).timetuple().tm_yday-1 for r in rows])
            keys,self.codes=np.unique(years*100+days//(28 if self.dst else 27),return_inverse=True)
            self.n=len(keys)
            if self.dst:
                self.draws=[]
                for year in np.unique(years):
                    idx=np.flatnonzero(years==year)
                    n=len(idx)
                    size=28*8
                    starts=rng.integers(n,size=(4000,(n+size-1)//size))
                    self.draws.append((idx,starts,np.minimum(size,n-np.arange(0,n,size))))
            else:
                self.draws=np.hstack([rng.choice(ids,(2000,len(ids))) for y in np.unique(years)
                                      for ids in [np.flatnonzero(keys//100==y)]])

    def weights(self,mask):
        if not mask.any():
            return np.zeros(mask.size)
        if not self.space:
            return mask/mask.sum()
        n=np.bincount(self.codes,weights=mask,minlength=self.n)
        return mask/(np.count_nonzero(n)*np.maximum(1,n[self.codes]))

    def stats(self,a,b,y,mask):
        groups=np.unique(self.codes[mask]).size
        if not mask.any():
            return dict(n=0,groups=0,a=None,b=None,delta=None,ci=None,omit=None),None
        w=self.weights(mask)
        sq=np.where(mask[:,None],(np.column_stack([a,b])-y[:,None])**2,0.)
        check(np.isfinite(sq).all(),"Missing or excessive forecast inside comparison")
        ra,rb=np.sqrt(w@sq)
        arr=np.column_stack((sq,mask))
        if self.dst:
            totals=np.zeros((4000,3))
            for idx,starts,lengths in self.draws:
                csum=np.vstack([np.zeros(3),np.tile(arr[idx],(2,1)).cumsum(axis=0)])
                totals+=(csum[starts+lengths]-csum[starts]).sum(axis=1)
        else:
            sums=np.zeros((self.n,3))
            np.add.at(sums,self.codes,arr)
            indices=self.draws
            if self.space:
                # A direct overlap can be confined to only some target orbits.
                sums=sums[sums[:,2]>0]
                sums=sums/sums[:,2:]
                if groups!=self.n:
                    indices=np.random.default_rng(20261212).integers(groups,size=(10000,groups))
            totals=sums[indices].sum(axis=1)
        def differences(v):
            with np.errstate(divide="ignore",invalid="ignore"):
                score=np.sqrt(np.maximum(0,v[:,:2])/v[:,2:])
            return score[:,0]-score[:,1]
        sample=differences(totals)
        ci=interval(sample) if groups>=2 else None
        omit=None
        if self.space and groups>=2:
            z=differences(sums.sum(axis=0)-sums)
            omit=[float(min(z)),float(max(z))]
        return dict(n=int(mask.sum()),groups=int(groups),a=float(ra),b=float(rb),
                    delta=float(ra-rb),ci=ci,omit=omit),sample

    def bounds(self,a,b,y):
        if not self.space:
            return None
        w=self.weights(np.ones(y.size,bool))
        d=lambda u:(a-b)*(a+b-2*np.where(np.isfinite(y),y,u))
        x,z=d(125.),d(1000.)
        return [float(w@np.minimum(x,z)),float(w@np.maximum(x,z))]


def interval(sample):
    valid=sample[np.isfinite(sample)]
    if len(valid)<.95*len(sample):
        return None
    return np.quantile(valid,[.025,.975]).tolist()


def compare(run,target,a_path,b_path,alternate=None,only=None):
    rows,y,fallbacks=ledger(run,target)
    if only is not None:
        fallbacks={k:fallbacks[k] for k in only}
    if alternate:
        fallbacks["submitted"]=submission(alternate,rows,total=True)
    a,b=[submission(f,rows) for f in (a_path,b_path)]
    ma,mb,measured=map(np.isfinite,(a,b,y))
    cal=Calendar(target,rows)
    common,_=cal.stats(a,b,y,measured&ma&mb)
    w=cal.weights(measured)
    policies={}
    completed={}
    for key,v in fallbacks.items():
        check(np.isfinite(v).all(),"Incomplete fallback")
        u,z=np.where(ma,a,v),np.where(mb,b,v)
        completed[key]=(u,z)
        score,draws=cal.stats(u,z,y,measured)
        if not policies:
            primary=score["delta"]
            base=draws
        cells={}
        for name,cell in {"both":ma&mb,"a_only":ma&~mb,"b_only":mb&~ma,"neither":~ma&~mb}.items():
            m=cell&measured
            d=(u[m]-z[m])*(u[m]+z[m]-2*y[m])
            cells[name]=dict(scheduled=int(cell.sum()),observed=int(m.sum()),weight=float(w[m].sum()),
                             mse_contribution=float(w[m]@d))
        total=sum(x["mse_contribution"] for x in cells.values())
        check(abs(total-(score["a"]-score["b"])*(score["a"]+score["b"]))<1e-7,"Loss identity")
        check(cells["neither"]["mse_contribution"]==0,"Common fallback identity")
        different=(u!=z)
        policies[key]=dict(policy=score,delta_minus_primary=score["delta"]-primary,
                           paired_change_ci=interval(draws-base),cells=cells,observed_mse_gap=total,
                           measured_different=int((different&measured).sum()),
                           relevant_groups=int(len(np.unique(cal.codes[measured&different]))),
                           unobserved_different=int((different&~measured).sum()),
                           scheduled_mse_bounds=cal.bounds(u,z,y))
        if target=="wind":
            policies[key]["nonnegative_outcomes"]=nonnegative_outcomes(
                u,z,y,cal.weights(np.ones(y.size,bool)),target_ids=[r["target_utc"] for r in rows])
    joint=[]
    if cal.space:
        target_ids=[r["target_utc"] for r in rows]
        full=cal.weights(np.ones(y.size,bool))
        for pair in combinations(completed,2):
            x,z=[np.column_stack([completed[k][i] for k in pair]) for i in range(2)]
            result=joint_mse(x,z,y,full,(125.,1000.),target_ids)
            for i,name in enumerate(pair):
                check(np.allclose(result["bounds"][i],policies[name]["scheduled_mse_bounds"],
                                  rtol=1e-11,atol=1e-7),"Marginal and joint bounds differ")
            joint.append(dict(first=pair[0],second=pair[1],limits=[125.,1000.],**result,
                              wider_limits=dict(limits=[0.,1500.],**joint_mse(x,z,y,full,(0.,1500.),target_ids))))
    return dict(target=target,unit="km/s" if cal.space else "nT",sign="A minus B",scheduled=len(rows),
                issued_a=int(ma.sum()),issued_b=int(mb.sum()),measured=int(measured.sum()),
                common=common,policies=policies,shared_verification=joint,
                files={n:digest(f) for n,f in zip(("a","b","alternate"),(a_path,b_path,alternate)) if f})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("run","a","b","out"):
        p.add_argument("--"+key,required=True,type=Path)
    p.add_argument("--task",required=True,choices=TASKS)
    p.add_argument("--alternate",type=Path,help="Complete shared fallback CSV")
    args=p.parse_args()
    args.out.parent.mkdir(parents=True,exist_ok=True)
    with np.errstate(over="raise"):
        save(args.out,compare(args.run,TASKS[args.task],args.a,args.b,args.alternate))
