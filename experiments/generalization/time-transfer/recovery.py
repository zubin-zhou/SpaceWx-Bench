"""Secondary fixed-grid diagnosis. See recovery-design.md for the known prior results."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from data import hashfile, hour, PANELS, read, require, save, write
from forecast import stream
from score import contrasts, RULES, weights
from joint_bounds import joint_mse, TOL
from check_scores import differences, linear_margins

DESIGN = "62db26ae2615da27f31959e871fbdc9763e26856ac3b876418ac20728aa531d7"
LIMITS = (125.,1000.)


def sign(x):
    return "A" if x < -TOL else "B" if x > TOL else "="


def actual(y,g,a,b):
    good = np.isfinite(y)
    if not good.any():
        return "empty",None
    w = weights(g,good)[good]
    v = ((a[good]-y[good,None])**2-(b[good]-y[good,None])**2)
    delta = w@v
    return "".join(sign(x) for x in delta),delta


def provenance(key,rows,y,g,a,b,registered):
    """Two simple comparisons with the same sign and tolerance conventions."""
    w = weights(g,np.ones(len(y),bool))
    doc = joint_mse(a,b,y,w,LIMITS)
    require(doc=={k:registered[k] for k in doc},"Wrong existing score")
    blank = np.full(len(y),np.nan)
    alone = joint_mse(a,b,blank,w,LIMITS)
    _,base,effect = differences(y,a,b,w,LIMITS)
    possible = []
    equal = []
    for pair in doc["excluded"]:
        signs = np.array([1. if k=="B" else -1. for k in pair])*.5
        if pair in alone["feasible"]:
            possible.append(pair)
        if base@signs+np.maximum(effect@signs,0.).sum()<=TOL:
            equal.append(pair)
    return dict(**key,scheduled=len(rows),excluded="|".join(doc["excluded"]),
                n_excluded=len(doc["excluded"]),needs_measurements=len(possible),
                impossible_if_all_unknown=len(doc["excluded"])-len(possible),
                equal_weight_certificate=len(equal),beyond_equal=len(doc["excluded"])-len(equal),
                needs_measurements_pairs="|".join(possible),
                equal_certificate_pairs="|".join(equal))


def recovery(key,times,y,g,a,b,days):
    w = weights(g,np.ones(len(y),bool))
    revealed,d = actual(y,g,a,b)
    different = np.any(a!=b,axis=1)
    template = dict(starts=0,concealed=0,hidden_differences=0,available_wrong=0,
                    available_tie=0,available_empty=0,separate_pairs=0,joint_pairs=0,
                    tighter=0,identified_both=0,revealed_infeasible=0)
    counts = {"all":dict(template),"informative":dict(template)}
    lp = 0
    examples = Counter()
    for i,t in enumerate(times):
        end = np.searchsorted(times,t+24*days)
        n = int(different[i:end].sum())
        hidden = y.copy()
        hidden[i:end] = np.nan
        label,_ = actual(hidden,g,a,b)
        job = joint_mse(a,b,hidden,w,LIMITS)
        require(all(low-1e-7<=value<=high+1e-7 for (low,high),value in zip(job["bounds"],d)),
                "Revealed marginal gap not represented")
        # The actual hidden labels supply a primal completion for their strict winner pair.
        strict = "=" not in revealed
        if strict:
            require(job["margins"][revealed] >= np.abs(d).min()-1e-7, "Inconsistent true margin")
            require(revealed in job["feasible"],"Excluded revealed pair")
        else:
            require(all(s!="=" or job["tie_possible"][j] for j,s in enumerate(revealed)),
                    "True tie not represented")
        if i%37==0 or i==len(y)-1:
            _,lo,width = differences(hidden,a,b,w,LIMITS)
            ref = linear_margins(lo,width)
            require(all(abs(job["margins"][k]-v)<1e-7 for k,v in ref.items()),"LP disagrees")
            lp += 4
        for subset,stats in counts.items():
            if subset=="informative" and not n:
                continue
            stats["starts"] += 1
            stats["concealed"] += int(end-i)
            stats["hidden_differences"] += n
            stats["available_empty"] += int(label=="empty")
            stats["available_tie"] += int("=" in label)
            stats["available_wrong"] += int(strict and "=" not in label and label not in (revealed,"empty"))
            stats["separate_pairs"] += len(job["separate"])
            stats["joint_pairs"] += len(job["feasible"])
            stats["tighter"] += int(bool(job["excluded"]))
            stats["identified_both"] += int(all(s in ("A","B") for s in job["winners"])
                                              and not any(job["tie_possible"]))
        examples[(label,"|".join(job["feasible"]))] += 1
    report = [dict(**key,days=days,population=len(y),revealed=revealed,subset=k,**v)
              for k,v in counts.items()]
    patterns = [dict(**key,days=days,available=x,joint=k,windows=n)
                for (x,k),n in sorted(examples.items())]
    return report,patterns,lp


def run(cache,out):
    require(hashfile(Path(__file__).with_name("recovery-design.md"))==DESIGN,"Changed outage design")
    receipt = json.loads((out/"scoring.json").read_bytes())
    require(hashfile(out/"joint.json")==receipt["outputs"]["joint.json"],"Joint result changed")
    seal = json.loads((out/"forecast-seal.json").read_bytes())
    require(hashfile(out/"forecast-seal.json")==receipt["forecast_seal_sha256"],"Forecasts changed")
    joint = {(r["panel"],r["contrast"],r["phase"]):r
             for r in json.loads((out/"joint.json").read_bytes())}
    diag,summary,counts = [],[],[]
    ncheck = 0
    for panel in PANELS:
        fn = panel+"-issuance-local.csv"
        require(hashfile(out/fn)==seal["files"][fn],"Stale prediction")
        rows = read(out/fn)
        times = np.array([hour(r["target_utc"]) for r in rows])
        data,_ = stream(cache,panel)
        y = np.array([data.get(t,np.nan) for t in times])
        require(np.all(np.diff(times)>0),"Repeated or unordered target")
        # PVO has uniform weights over dates, including dates from different years.
        g = np.zeros(len(y)) if panel=="pvo" else np.array([r["group"] for r in rows])
        def vec(k):
            return np.array([float(r[k] or "nan") for r in rows])
        fallbacks = np.stack([vec(k) for k in RULES],axis=-1)
        for contrast,one,two in contrasts(panel):
            def completed(q):
                x = vec(q)
                return np.where(np.isfinite(x[:,None]),x[:,None],fallbacks)
            a,b = completed(one),completed(two)
            for h in [*range(24),-1]:
                keep = times%24==h if h!=-1 else np.ones(len(y),bool)
                phase = f"{h:02}" if h!=-1 else "pooled"
                key = dict(panel=panel,contrast=contrast,phase=phase)
                diag.append(provenance(key,times[keep],y[keep],g[keep],a[keep],b[keep],
                                       joint[(panel,contrast,phase)]))
                if h!=0 or contrast=="h1":
                    continue
                ok = keep & np.isfinite(y)
                for size in (7,27):
                    entries,patterns,checks = recovery(key,times[ok],y[ok],g[ok],a[ok],b[ok],size)
                    summary.extend(entries)
                    counts.extend(patterns)
                    ncheck += checks
    require(len(diag)==225 and len(summary)==32,"Missing diagnostics")
    files = {"joint-controls.csv":diag,"recovery.csv":summary,"outage-counts.csv":counts}
    for name,items in files.items():
        write(out/name,items)
    result = dict(design=DESIGN,windows=sum(r["starts"] for r in summary if r["subset"]=="all"),
                  checked_margins=ncheck,outputs={f:hashfile(out/f) for f in files})
    save(out/"recovery.json",result)
    print(result)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    run(**vars(p.parse_args()))
