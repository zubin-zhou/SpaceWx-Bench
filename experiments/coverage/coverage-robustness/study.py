"""Apply the frozen Wind and spacecraft issuance rules, then score separately."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median
import numpy as np
from numpy.polynomial import Polynomial as P
from evaluate import match, HEADER, read, save, write, digest, compare, ledger, clocks, check

PROTOCOL="9dc668d676cd435a2ae6a36ed3b59a4394243d69364621df8dfd58a0497f9850"
SOURCES = {"d1/features.csv":"dcfef9a446f271c226b4d2bf1e737d7bd86ae7f7be040a6548c5146791f4d450",
           "d1/field.csv":"b31c52746e96665bd30feebba73dce6a5f6789ab785a34a133534a3c7cbcbbbe",
           "d3/solo-features.csv":"9a68ba3e68f258556a6413d7a02beb60a619778fcf58b9b8902ac99b6b80a0df",
           "d3/psp-features.csv":"b9e057543aa62bf105a601faea566602f7ba5035f544822e2f974f84b5b97b86"}


def issue(source,out):
    for name,h in SOURCES.items():
        check(match((source/name).read_bytes(),h),name)
    field=read(source/"d1/field.csv")
    wind=read(source/"d1/features.csv")
    check(len(field)==len(wind)==692,"D1 roster")
    forecasts=[]
    for pred,feat in zip(field,wind):
        check(pred["issue_utc"]==feat["issue_utc"],"D1 issue mismatch")
        if all(feat[f"field_mag_avg_t_minus_{k}"] for k in range(2,26)):
            forecasts.append(pred)
    write(out/"wind-field24.csv",forecasts)
    for mission in ("solo","psp"):
        forecasts=[]
        for row in read(source/"d3"/(mission+"-features.csv")):
            lags=[row[f"vr_t_minus_{k}"] for k in range(2,14)]
            vals=[float(v) for v in lags if v]
            if len(vals)>=9:
                forecasts.append(dict(zip(HEADER,(*clocks(row),median(vals)))))
        write(out/(mission+"-median12.csv"),forecasts)


def crossings(run,target,endpoints):
    """A and B agree except on sparse histories. Uniform orbit weights."""
    rows,y,_=ledger(run,target)
    orbits=sorted({r["orbit"] for r in rows})
    measured,known=P([0.]),P([0.])
    missing=[]
    for orbit in orbits:
        idx=[i for i,r in enumerate(rows) if r["orbit"]==orbit]
        w=1/(len(idx)*len(orbits))
        wm=1/(np.isfinite(y[idx]).sum()*len(orbits))
        for i in idx:
            r=rows[i]
            if r["ar_kms"] or not r["relaxed_ar_kms"]:
                continue
            a=float(r["relaxed_ar_kms"])
            b=P([400.,float(r["latest_kms"])-400.])
            if np.isfinite(y[i]):
                diff=(a-y[i])**2-(b-y[i])**2
                measured+=wm*diff
                known+=w*diff
            else:
                missing.append((a-b,[w*((a-t)**2-(b-t)**2) for t in (125.,1000.)]))
    def roots(poly,lo,hi):
        return [float(v.real) for v in poly.roots() if abs(v.imag)<1.e-9 and lo<v.real<hi]
    cuts=sorted({0.,1.}|{x for p,_ in missing for x in roots(p,0,1)})
    transitions={"measured":roots(measured,0,1),"lower":[],"upper":[]}
    for lo,hi in zip(cuts,cuts[1:]):
        mid=(lo+hi)*.5
        lower,upper=known.copy(),known.copy()
        for _,ends in missing:
            low,up=sorted(ends,key=lambda p:p(mid))
            lower+=low
            upper+=up
        for k,p in (("lower",lower),("upper",upper)):
            transitions[k].extend(roots(p,lo,hi))
            if abs(p(lo))<1.e-8:
                transitions[k].append(lo)
    t=np.linspace(0,1,1001)
    sides=np.asarray([[curve(t) for curve in pair] for _,pair in missing])
    lower=known(t)+sides.min(axis=1).sum(axis=0)
    upper=known(t)+sides.max(axis=1).sum(axis=0)
    measured_gap=measured(t)
    for i,policy in zip([0,-1],endpoints.values()):
        np.testing.assert_allclose([lower[i],upper[i],measured_gap[i]],
                                   [*policy["scheduled_mse_bounds"],policy["observed_mse_gap"]],rtol=0,atol=1e-7)
    curve=[dict(target=target,alpha=a,lower=l,upper=u,observed_mse=m)
           for a,l,u,m in zip(t,lower,upper,measured_gap)]
    return transitions,curve


def run_study(run,out,d2=None):
    src=run/"input-grid"
    lock=json.loads(Path(__file__).with_name("forecast-lock.json").read_bytes())
    for name,h in lock["generated"].items():
        if name.startswith("dst-grid/") and not d2:
            continue
        check(match((run/name).read_bytes(),h),"Frozen forecast changed: "+name)
    if d2:
        receipt=json.loads(d2.with_name("receipt.json").read_bytes())
        check(receipt["status"]=="passed" and receipt["protocol_sha256"]==lock["d2_protocol"]
              and digest(d2)==receipt["outputs"]["ridge.csv"] and match(d2.read_bytes(),lock["ridge"]),
              "Use the verified Dst-only fit. For custom submissions use evaluate.py.")
    out.mkdir(parents=True,exist_ok=False)
    issue(src,out)
    jobs=[
        ("wind","control",src/"d1/filled.csv",src/"d1/strict.csv",None,None),
        ("wind","models",src/"d1/strict.csv",out/"wind-field24.csv",None,["persistence","training-mean"])]
    for m in ("solo","psp"):
        strict=src/"d3"/(m+"-ar_kms.csv")
        jobs.extend([(m,"control",src/"d3"/(m+"-relaxed_ar_kms.csv"),strict,None,None),
                     (m,"models",strict,out/(m+"-median12.csv"),None,None)])
    if d2:
        tree=run/"dst-grid/examples"
        jobs.extend([("dst","control",tree/"native_tree.csv",tree/"strict_tree.csv",d2,None),
                     ("dst","models",tree/"strict_tree.csv",d2,None,None),
                     ("dst","native-models",tree/"native_tree.csv",d2,None,None)])
    summary=[]
    details={}
    roots={}
    curves=[]
    for target,arm,a,b,alt,only in jobs:
        report=compare(run,target,a,b,alt,only)
        details[target+"_"+arm]=report
        pair=report["common"]
        for key,item in report["policies"].items():
            score=item["policy"]
            summary.append(dict(task=target,contrast=arm,fallback=key,
                  eligible=report["scheduled"],measured=report["measured"],
                  issued_a=report["issued_a"],issued_b=report["issued_b"],
                  common=pair["n"],common_difference=pair["delta"],
                  common_low=pair["ci"][0],common_high=pair["ci"][1],
                  rmse_a=score["a"],rmse_b=score["b"],delta=score["delta"],
                  low=score["ci"][0],high=score["ci"][1],change=item["delta_minus_primary"],
                  change_low=item["paired_change_ci"][0],change_high=item["paired_change_ci"][1],
                  unknown_different=item["unobserved_different"],
                  lower_mse=(item["scheduled_mse_bounds"] or [None,None])[0],
                  upper_mse=(item["scheduled_mse_bounds"] or [None,None])[1]))
        if target in ("solo","psp") and arm=="control":
            roots[target],lines=crossings(run,target,report["policies"])
            curves.extend(lines)
    write(out/"summary.csv",summary)
    write(out/"curve.csv",curves)
    save(out/"crossings.json",roots)
    save(out/"comparisons.json",details)
    save(out/"manifest.json",dict(protocol=PROTOCOL,dst_included=d2 is not None,
         outputs={p.name:digest(p) for p in sorted(out.iterdir()) if p.is_file()}))


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--run",type=Path,required=True)
    cli.add_argument("--out",type=Path,required=True)
    cli.add_argument("--ridge",type=Path,help="Generated D2 ridge.csv for a combined table")
    args=cli.parse_args()
    import hashlib
    protocol=Path(__file__).with_name("protocol.md").read_bytes().replace(b"\r\n",b"\n")
    check(hashlib.sha256(protocol).hexdigest()==PROTOCOL,"Unexpected protocol")
    run_study(args.run,args.out,args.ridge)
