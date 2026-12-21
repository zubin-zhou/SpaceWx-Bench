"""Independently rebuild fit lists and test rows from the OMNI2 fixed-width fields."""
import argparse
from datetime import datetime,timedelta
import hashlib
import json
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from archives import (design,digest,save,records,require,ERAS)
from train import features,fit,predict

ZERO = datetime(1970,1,1)
H = timedelta(hours=1)


def clock(dt):
    return (dt-ZERO)//H


def utc(t):
    return (ZERO+H*int(t)).isoformat()+"Z"


def hours(y,month=1,day=1):
    return clock(datetime(y,month,day))


def independently_read(folder,era):
    cfg = design()
    first = 1985 if era=="historical" else 2011
    stop = 2010 if era=="historical" else 2026
    values = np.zeros((hours(stop)-hours(first),5))
    i = 0
    for year in range(first,stop):
        path = folder/f"omni2_{year}.dat"
        require(digest(path)==cfg["years"][str(year)]["sha256"],"Input identity")
        begin = hours(year)-hours(first)
        for line in path.read_bytes().splitlines():
            require(int(line[:4])==year and int(line[4:8])==(i-begin)//24+1 and
                    int(line[8:11])==(i-begin)%24,"Wrong clock")
            values[i] = [float(line[a:b]) for a,b in ((225,231),(129,135),(123,129),(78,84),(30,36))]
            i += 1
    require(i==len(values),"Missing hours")
    for j,fill in enumerate((99999.,9999.,999.9,999.9,999.9)):
        values[values[:,j]==fill,j] = np.nan
    return hours(first),values


def read_lags(v,t,lag):
    # t indexes this era. Guard even if a wrong timestamp would return a finite value.
    if lag<2 or lag>25 or t.min()<lag:
        raise PermissionError("Out of window")
    return v[t-lag]


def lagged(v,t):
    cols = [read_lags(v,t,lag) for lag in range(2,26)]
    return np.stack(cols,axis=-1).reshape(len(t),120)


def digest_array(x,typ="<f8"):
    return hashlib.sha256(x.astype(typ,copy=False).tobytes(order="C")).hexdigest()


def ridge(d,y,test):
    # Solve unstandardized normal equations with the equivalent diagonal penalty.
    mean,avg = d.mean(axis=0),y.mean()
    xc = d-mean
    penalty = np.diag(np.var(d,axis=0))
    beta = np.linalg.solve(xc.T@xc+penalty,xc.T@(y-avg))
    return (test-mean)@beta+avg


def audit(early,recent,out):
    cfg = design()
    receipt = json.loads((out/"forecast-seal.json").read_bytes())
    stats = {}
    for era,folder in zip(ERAS,[early,recent]):
        first,v = independently_read(folder,era)
        fname = era+"-forecasts-local.csv"
        require(digest(out/fname)==receipt["files"][fname],"Edited local forecasts")
        rows = records(out/fname)
        stats[era] = dict(fits=0,checked_issues=0,calendar_inputs=0,forbidden_reads=0,
                          prefix_tests=0,maximum_ridge_difference=0.,ridge_batch_difference=0.,
                          prefix_predictions_checked=0)
        qa = stats[era]
        a,b = cfg["settings"][era]
        for y in range(a,b+1):
            r = receipt["folds"][era][str(y)]
            limit = hours(y-1,12,5)
            t = np.arange(hours(y-11),limit)
            t = t[t+24+2<limit]
            x = lagged(v,t-first)
            label = v[t-first+24,0]
            all_dst = np.isfinite(x[:,:24]).all(axis=1)&np.isfinite(label)
            complete = all_dst & ~np.isnan(x).any(axis=1)
            for k,select in [("inclusive",all_dst),("complete",complete)]:
                s = r[k]
                q = t[select]
                require(len(q)==s["n"] and utc(q[0])==s["first"] and utc(q[-1])==s["last"]
                        and utc(q[-1]+26)==s["last_target_ready"] and q[-1]+26<limit,
                        "Wrong training deadline")
                require(digest_array(q,"<i8")==s["issues_sha256"] and
                        digest_array(label[select])==s["labels_sha256"] and
                        digest_array(x[select])==s["features_sha256"],"Wrong training inputs")
            h = np.arange(hours(y),hours(y+1)-(24 if y==b else 0),3)
            assert_set = rows[qa["checked_issues"]:qa["checked_issues"]+len(h)]
            require(len(assert_set)==len(h) and all(r["issue_utc"]==utc(k) and r["target_utc"]==utc(k+24)
                    for r,k in zip(assert_set,h)), "Unexpected test clocks")
            test = lagged(v,h-first)
            require(digest_array(test)==r["test_inputs_sha256"] and
                    np.array_equal(test,features(first,v,h),equal_nan=True),"Different test inputs")
            def vec(k):
                return np.array([float(r[k]) if r[k] else np.nan for r in assert_set])
            missing = np.isnan(test).sum(axis=1)
            require(np.array_equal(missing,vec("missing_cells")) and
                    np.array_equal(test[:,0],vec("persistence")) and
                    np.array_equal(np.isnan(vec("strict")),missing>0),"Wrong issue masks")
            other = ridge(x[complete,:24],label[complete],test[:,:24])
            diff = float(np.max(np.abs(other-vec("ridge"))))
            require(diff<1e-7,"Ridge reconstruction")
            qa["maximum_ridge_difference"] = max(qa["maximum_ridge_difference"],diff)
            del x,label
            # Refit after changing every value outside the fit window including test targets.
            # Keep each legal feature prefix intact at inference time.
            altered = v.copy()
            altered[limit-first:] = -1700.
            second,second_receipt = fit(first,altered,y,cfg["tree"])
            require(all(r[k]==value for k,value in second_receipt.items()),"Fit uses future hours")
            computed = predict(second,test)
            for k,prediction in computed.items():
                require(np.array_equal(prediction,vec(k),equal_nan=True),"Reissued "+k+" differs")
            for i in (0,len(h)//2,len(h)-1):
                change = v.copy()
                change[h[i]-first-1:] = 888.
                before = features(first,change,h[i:i+1])
                require(np.array_equal(before,test[i:i+1],equal_nan=True),"Prefix changed")
                one = predict(second,before)
                original = predict(second,features(first,v,h[i:i+1]))
                require(all(np.array_equal(one[k],val,equal_nan=True) for k,val in original.items()),
                        "Single prediction changed after altering future values")
                batch = predict(second,features(first,change,h))
                for key,val in computed.items():
                    require(np.array_equal(batch[key][:i+1],val[:i+1],equal_nan=True),
                            "Batch prefix changed after altering future values: "+key)
                    if key=="ridge":
                        residual = float(abs(original[key][0]-val[i]))
                        require(residual<1e-9,"Large single vs. batch Ridge difference")
                        qa["ridge_batch_difference"] = max(residual,qa["ridge_batch_difference"])
                    else:
                        require(np.array_equal(original[key],val[i:i+1],equal_nan=True),
                                "Different single vs. batch prediction: "+key)
                qa["prefix_predictions_checked"] += i+1
                qa["prefix_tests"] += 1
            for lag in (-24,0,1,26):
                try:
                    read_lags(v,h-first,lag)
                except PermissionError:
                    qa["forbidden_reads"] += 1
                else:
                    raise AssertionError("Invalid lookup survived")
            qa["fits"] += 1
            qa["checked_issues"] += len(h)
            qa["calendar_inputs"] += test.size
            print("Refit and checked",y,flush=True)
        require(qa["checked_issues"]==len(rows),"Extra test rows")
    save(out/"input-audit.json",stats)
    print(stats)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("early","recent","out"):
        p.add_argument("--"+key,type=Path,required=True)
    with threadpool_limits(limits=1):
        audit(**vars(p.parse_args()))
