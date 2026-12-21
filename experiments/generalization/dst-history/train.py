"""Rolling fits and forecast-only outputs. Verification columns are not used for inference."""
import argparse
from datetime import datetime,timezone
import json
from pathlib import Path
import platform

import numpy as np
import scipy
import sklearn
from sklearn.linear_model import Ridge
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from archives import (LOCK,PLAN,ERAS,design,digest,load,hour,stamp,require,save,table,
                      records,sha,schedule)

METHODS = ("strict","native","inclusive","ridge","persistence")


def hash_array(x,dtype="<f8"):
    values = np.ascontiguousarray(x,dtype=dtype)
    return sha(values.tobytes())


def features(first,values,t):
    """Each origin starts a window at t-25 and ends with the bin at t-2."""
    q = t-first-25
    require(q.min()>=0 and t.max()-first-2<len(values),"Feature clock outside archive")
    blocks = np.lib.stride_tricks.sliding_window_view(values,24,axis=0)
    return np.ascontiguousarray(blocks[q,:,::-1].reshape(len(q),120))


def fit(first,values,year,settings):
    """Training reads stop before the fold boundary. No model selection."""
    cutoff = hour(year-1,12,5)
    t = np.arange(hour(year-11),cutoff-26)
    require(t[-1]+26<cutoff,"Late fit outcome")
    before = values[:cutoff-first]
    x = features(first,before,t)
    y = before[t-first+24,0]
    complete = np.isfinite(x).all(axis=1)&np.isfinite(y)
    extra = np.isfinite(x[:,:24]).all(axis=1)&np.isfinite(y)
    require(complete.sum()>=1000 and np.all(~complete|extra),"Insufficient or nonnested training")
    receipt = dict(cutoff=stamp(cutoff),first_candidate=stamp(t[0]),last_candidate=stamp(t[-1]),
                   candidates=len(t))
    trees = {}
    for name,select in (("complete",complete),("inclusive",extra)):
        tx,ty = x[select],y[select]
        trees[name] = HistGradientBoostingRegressor(**settings).fit(tx,ty)
        times = t[select]
        receipt[name] = dict(n=len(times),first=stamp(times[0]),last=stamp(times[-1]),
                             last_target_ready=stamp(times[-1]+26),issues_sha256=hash_array(times,"<i8"),
                             features_sha256=hash_array(tx),labels_sha256=hash_array(ty))
    d = x[complete,:24]
    mean,scale = d.mean(axis=0),d.std(axis=0)
    require(np.all(scale>0),"Constant Dst history")
    ridge = Ridge(alpha=1.,fit_intercept=True,solver="cholesky").fit((d-mean)/scale,y[complete])
    return (trees,ridge,mean,scale),receipt


def predict(model,x):
    trees,ridge,mean,scale = model
    ok = np.isfinite(x).all(axis=1)
    require(np.isfinite(x[:,:24]).all(),"Incomplete forecast-time Dst history")
    p = {"native":trees["complete"].predict(x),
         "inclusive":trees["inclusive"].predict(x),
         "ridge":ridge.predict((x[:,:24]-mean)/scale),
         "persistence":x[:,0].copy()}
    require(np.isfinite(list(p.values())).all(),"Nonfinite forecast")
    p["strict"] = np.full(len(x),np.nan)
    if np.any(ok):
        p["strict"][ok] = trees["complete"].predict(x[ok])
    require(np.array_equal(p["strict"][ok],p["native"][ok]),"Common predictions changed")
    return p


def one_era(era,folder,out,calendar):
    cfg = design()
    path = out/(era+"-calendar.csv")
    require(digest(path)==calendar["files"][path.name],"Calendar changed")
    rows = records(path)
    t = schedule(era)
    require(len(t)==len(rows) and all((stamp(k),stamp(k+24))==(r["issue_utc"],r["target_utc"])
            for k,r in zip(t,rows)),"Clock mismatch")
    first,v = load(folder,era)
    a,b = cfg["settings"][era]
    fits = {}
    local = []
    for year in range(a,b+1):
        idx = np.flatnonzero((t>=hour(year)) & (t<hour(year+1)))
        model,receipt = fit(first,v,year,cfg["tree"])
        x = features(first,v,t[idx])
        pred = predict(model,x)
        missing = np.isnan(x).sum(axis=1)
        for i,j in enumerate(idx):
            row = dict(rows[j],missing_cells=int(missing[i]))
            row.update({k:float(pred[k][i]) if np.isfinite(pred[k][i]) else None for k in METHODS})
            local.append(row)
        fits[str(year)] = dict(**receipt,scheduled=len(idx),strict_issues=int((missing==0).sum()),
                               test_inputs_sha256=hash_array(x))
        print(era,year,"fits",receipt["complete"]["n"],receipt["inclusive"]["n"],
              "scheduled",len(idx),"complete",fits[str(year)]["strict_issues"],flush=True)
    local_file = out/(era+"-forecasts-local.csv")
    table(local_file,local)
    # Avoid redistributing persistence, which is a copy of the latest measurement.
    publicable = out/(era+"-models.csv")
    table(publicable,[{k:v for k,v in r.items() if k!="persistence"} for r in local])
    return fits,{q.name:digest(q) for q in (local_file,publicable)}


def train(early,recent,out):
    cfg = design()
    require(sklearn.__version__==cfg["scikit_learn"] and np.__version__==cfg["numpy"]
            and scipy.__version__==cfg["scipy"],"Use the pinned Python 3.11 packages")
    cal = json.loads((out/"calendars.json").read_bytes())
    require(cal["lock"]==LOCK and cal["protocol"]==PLAN,"Wrong calendar design")
    fits,files = {},{}
    with threadpool_limits(limits=1):
        for era,folder in zip(ERAS,(early,recent)):
            fits[era],hashes = one_era(era,folder,out,cal)
            files.update(hashes)
    save(out/"forecast-seal.json",dict(calendars_sha256=digest(out/"calendars.json"),files=files,
         python=platform.python_version(),sklearn=sklearn.__version__,scipy=scipy.__version__,
         numpy=np.__version__,folds=fits,created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds")))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("early","recent","out"):
        p.add_argument("--"+key,type=Path,required=True)
    args = p.parse_args()
    train(args.early,args.recent,args.out)
