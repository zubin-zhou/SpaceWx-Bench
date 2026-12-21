"""Two-stage, standard-library verifier for real-valued update fractions.

seal reads forecasts only. verify checks the saved digest before loading outcomes.
All scalar inputs are finite decimals or fractions. All calculations are rational.
"""
import argparse
import csv
from collections import defaultdict
from datetime import datetime
from fractions import Fraction as F
from hashlib import sha256
from pathlib import Path
import json

PRED="case,target,target_utc,deadline_utc,old_ready_utc,new_ready_utc,old,new,weight".split(",")
TRUTH="target,target_utc,low,high".split(",")
TIME="%Y-%m-%dT%H:%M:%SZ"


def check(flag,why):
    if not flag:
        raise ValueError(why)


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def load(f,fields):
    with f.open(encoding="utf8",newline="")as src:
        reader=csv.DictReader(src,strict=True)
        check(reader.fieldnames==fields, "Exact CSV header required")
        for row in reader:
            check(list(row)==fields and all(s and s.strip()==s for s in row.values()),"Incomplete or padded field")
            for key in fields:
                if key.endswith("_utc"):
                    value=datetime.strptime(row[key],TIME)
                    check(value.strftime(TIME)==row[key],"Noncanonical time")
            yield row


def predictions(path):
    seen=set()
    proof={}
    data=[]
    for r in load(path,PRED):
        check(r["case"] not in seen, "Duplicate case")
        seen.add(r["case"])
        q=r["target"]
        check(proof.setdefault(q,r["target_utc"])==r["target_utc"], "Inconsistent target time")
        check(max(r["old_ready_utc"],r["new_ready_utc"])<=r["deadline_utc"]<=r["target_utc"],
              "Ineligible prediction")
        a,b,w=(F(r[k])for k in ("old","new","weight"))
        check(w>0, "Nonpositive weight")
        data.append((q,a,b,w))
    check(data, "Empty forecasts")
    return {"schema":1,"sha256":digest(path),"cases":len(seen),"targets":len(proof)},proof,data


def seal(path):
    return predictions(path)[0]


def quadratic(data,ranges):
    """Combine all coefficients of each common target before taking endpoints."""
    total=sum(w for q,a,b,w in data)
    value=F(0)
    movement=F(0)
    coeff=defaultdict(F)
    for q,a,b,w in data:
        d=b-a
        value-=w*d*(a+b)
        movement+=w*d*d
        coeff[q]+=2*w*d
    lo=hi=value
    for q,c in coeff.items():
        l,u=ranges[q]
        x,y=c*l,c*u
        lo+=min(x,y)
        hi+=max(x,y)
    v=movement/total
    lo,hi=lo/total,hi/total
    result={"gain_low":lo,"gain_high":hi,"movement":v,
            "half_low":lo/2+v/4,"half_high":hi/2+v/4,
            "finish_low":lo/2-v/4,"finish_high":hi/2-v/4}
    # Interior open intervals only. Check t=1 separately via the full gain.
    right=min(F(1),1+lo/v) if v else F(0)
    left=max(F(0),hi/v) if v else F(1)
    result["interior_beats_old"]=[F(0),right] if right>0 else None
    result["interior_beats_both"]=[left,right] if right>left else None
    return result


def endpoints(data,ranges,s,t):
    """Exact absolute error gain for s<t and concordant directions per target."""
    total=sum(w for q,a,b,w in data)
    check(0<=s<t<=1,"Bad comparison")
    lo=hi=F(0)
    directions={}
    for q,a,b,w in data:
        d=b-a
        if not d:
            continue
        check(directions.setdefault(q,d>0)==(d>0),"Opposed updates for MAE")
        def delta(y):
            return abs(a+s*d-y)-abs(a+t*d-y)
        l,u=ranges[q]
        # Infinite limits are represented by None. Outside [a,b] the signed difference is constant.
        f=delta(l if l is not None else min(a,b))
        g=delta(u if u is not None else max(a,b))
        lo+=w*min(f,g)
        hi+=w*max(f,g)
    return lo/total,hi/total


def absolute(data,ranges):
    g,h=endpoints(data,ranges,F(0),F(1))
    u,v=endpoints(data,ranges,F(0),F(1,2))
    c,d=endpoints(data,ranges,F(1,2),F(1))
    return {"gain_low":g,"gain_high":h,"half_low":u,"half_high":v,"finish_low":c,"finish_high":d}


def verify(path,receipt,outcomes,metric):
    current,clock,data=predictions(path)
    check(current==json.loads(receipt.read_bytes()),"Forecast seal mismatch")
    intervals={}
    for r in load(outcomes,TRUTH):
        q=r["target"]
        check(q not in intervals and clock.get(q)==r["target_utc"],"Verification key")
        low=None if r["low"]=="-inf" else F(r["low"])
        high=None if r["high"]=="inf" else F(r["high"])
        check(metric=="absolute" or (low is not None and high is not None),"Finite limits for MSE")
        check(low is None or high is None or low<=high,"Invalid support")
        intervals[q]=low,high
    check(set(intervals)==set(clock),"Use a row for every target, including unknowns")
    values=(absolute if metric=="absolute" else quadratic)(data,intervals)
    check(digest(path)==current["sha256"],"Forecast changed during verification")
    return dict(current,metric=metric,verification=digest(outcomes),result=values)


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="mode",required=True)
    p=sub.add_parser("seal")
    p.add_argument("forecasts",type=Path)
    p.add_argument("receipt",type=Path)
    v=sub.add_parser("verify")
    for arg in ("forecasts","receipt","outcomes","output"):
        v.add_argument(arg,type=Path)
    v.add_argument("--metric",choices=("squared","absolute"),default="squared")
    a=ap.parse_args()
    if a.mode=="seal":
        path,obj=a.receipt,seal(a.forecasts)
    else:
        path,obj=a.output,verify(a.forecasts,a.receipt,a.outcomes,a.metric)
    with path.open("x",encoding="utf8",newline="\n")as io:
        json.dump(obj,io,indent=2,sort_keys=True,default=str)
        io.write("\n")
    print(path.name,digest(path))


if __name__=="__main__":
    main()
