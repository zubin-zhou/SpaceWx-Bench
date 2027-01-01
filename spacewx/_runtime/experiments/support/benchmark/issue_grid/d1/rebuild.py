"""Reconstruct the frozen D1 candidate grid with the original v1.1.0 readers and fit."""
import argparse
import csv
import hashlib
import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
import sklearn
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from numeric_identity import check_vector, match

KIT = "4d4a0ff1c7d8a08c4a4bbb20f7fdbdffdd2ae160ea62df0e364162d94470b9ba"
LOCK = "70b2c7369c2559ae2ddeb10439e54ee64a73c49a902786ec6c2b94b13de34179"
HERE = Path(__file__).resolve().parent
CHANNELS = ("field_mag_avg", "plasma_speed", "proton_density", "bz_gsm")
HOUR = 3600000000000
ISO = "%Y-%m-%dT%H:%M:%SZ"


def check(cond, message):
    if not cond:
        raise ValueError(message)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, header, rows):
    with path.open("x", newline="", encoding="utf-8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for row in rows:
            w.writerow(["" if isinstance(x,(float,np.floating)) and np.isnan(x) else x for x in row])


def load(kit, raw, destination):
    check(sha(kit)==KIT and sha(HERE.parent/"protocol.md")==LOCK,"Wrong release or protocol")
    with ZipFile(kit) as z:
        for name in ("toolkit/replay.py", "toolkit/statistics_paired.py", "public_manifest.zip", "reports/c1.json"):
            z.extract("r2/"+name,destination)
    base=destination/"r2"
    sys.path.insert(0,str((base/"toolkit").resolve()))
    import replay
    check(Path(replay.__file__).resolve()==(base/"toolkit/replay.py").resolve(),"Wrong parser")
    with ZipFile(base/"public_manifest.zip") as z:
        rows=replay.record_rows(z,"c1_wind_b72_origins.jsonl.gz")
        folds=json.loads(z.read("folds.json"))["c1_wind_b72"]
        inv={Path(name).name:meta for name,meta in replay.inventory(z,"c1_wind_b72",np.array([],dtype="int64"),"refit").items()}
    check(len(inv)==219,"Wind inventory")
    if (raw/"wind").is_dir():
        raw=raw/"wind"
    for name,meta in inv.items():
        check(sha(raw/name)==meta["sha256"],"Unexpected Wind revision "+name)
    mfi=replay.combine([raw/n for n in inv if n.endswith(".asc")],replay.load_mfi)
    plasma=replay.combine([raw/n for n in inv if n.endswith(".txt")],replay.load_coho)
    data=mfi.join(plasma,how="outer",validate="one_to_one")
    def history(times):
        stamp=pd.DatetimeIndex((times[:,None]-np.arange(2,26)*HOUR).ravel().astype("datetime64[ns]"))
        values=data.reindex(stamp)[["field","speed","density","bz"]].to_numpy()
        return np.asfortranarray(np.concatenate([values[:,i].reshape(-1,24) for i in range(4)],axis=1))
    def labels(times):
        return data["field"].reindex(pd.DatetimeIndex((times+72*HOUR).astype("datetime64[ns]"))).to_numpy()
    return replay,rows,folds,history,labels,json.loads((base/"reports/c1.json").read_bytes())


def fit_apply(x,y,test):
    # Fit on complete registered training rows only. Fill at inference with train means.
    with threadpool_limits(limits=1):
        scale=StandardScaler()
        model=Ridge(alpha=1.).fit(scale.fit_transform(np.asfortranarray(x)),y)
        features=np.asfortranarray(np.where(np.isnan(test),scale.mean_[None,:],test))
        return model.predict(scale.transform(features)),(scale,model)


def issue(times, x, folds, history, labels, rep, expected):
    years=rep.year_of(times)
    filled,field,mean=np.full((3,len(times)),np.nan)
    receipt,fits={},{}
    for name,spec in sorted(folds.items()):
        tr=rep.clocks(spec["target_valid_fit_origins_utc"])
        use=years==int(name)
        barrier=rep.clocks([spec["fit_cutoff_utc"]])[0]
        check(np.all(np.diff(tr)>0) and (tr+74*HOUR<barrier).all() and barrier<=times[use].min(),"Training cutoff")
        check(rep.array_hash(tr,"<i8")==expected["folds"][name]["fit_issue_sha256"],"Training membership")
        xt,yt=history(tr),labels(tr)
        check(np.isfinite(xt).all() and np.isfinite(yt).all(),"Unusable training row")
        mean[use]=yt.mean()
        filled[use],fits[int(name)]=fit_apply(xt,yt,x[use])
        field[use],_=fit_apply(xt[:,:24],yt,x[use,:24])
        receipt[name]=dict(n_train=len(tr),fit_cutoff_utc=spec["fit_cutoff_utc"],
                           latest_label_ready=str(np.datetime64(int(tr[-1]+74*HOUR),"ns").astype("datetime64[s]"))+"Z",
                           training_issue_sha256=rep.array_hash(tr,"<i8"),
                           training_features_sha256=rep.array_hash(xt,"<f8"),
                           training_label_sha256=rep.array_hash(yt,"<f8"),mean_nt=float(yt.mean()))
    check(np.isfinite([filled,field,mean]).all(),"Nonfinite primary estimate")
    persistence=np.where(np.isfinite(x[:,0]),x[:,0],mean)
    strong=np.where(np.isfinite(x[:,:24]).all(axis=1),field,persistence)
    strict=np.where(np.isfinite(x).all(axis=1),filled,np.nan)
    return (mean,persistence,field,strong,strict,filled),receipt,fits


def rebuild(kit,raw,out):
    out.mkdir(parents=True,exist_ok=False)
    rep,rows,folds,history,labels,expected=load(kit,raw,out/"source")
    start=datetime(2023,1,1)
    dates=[start+timedelta(days=i*2) for i in range(692)]
    keys=[(d.strftime(ISO),(d+timedelta(hours=72)).strftime(ISO)) for d in dates]
    check(keys==[(r["issue_utc"],r["target_hour_start_utc"]) for r in rows],"Calendar drift")
    times=rep.clocks(t for t,_ in keys)
    x=history(times)
    complete=np.isfinite(x).all(axis=1)
    missing=(~np.isfinite(x)).sum(axis=1)
    bins=(~np.isfinite(x)).reshape(len(x),4,24).any(axis=2)
    for i,r in enumerate(rows):
        check({k for k,v in zip(CHANNELS,bins[i]) if v}==set(r["wind_missing_history_fields"]),"Missing channels "+str(i))
    write(out/"issues.csv",["issue_utc","target_utc","fold"],[(*key,key[0][:4]) for key in keys])
    write(out/"features.csv",["issue_utc"]+[f"{c}_t_minus_{lag}" for c in CHANNELS for lag in range(2,26)],
          [(key[0],*v) for key,v in zip(keys,x)])
    predictions,training,fits=issue(times,x,folds,history,labels,rep,expected)
    train_bytes=json.dumps(training,sort_keys=True,separators=(",",":")).encode()
    check(hashlib.sha256(train_bytes).hexdigest()=="54f4a281229bcc21817b630c7341efb9634050b5c5f49ed59c72baf8bfff1f7b","Changed Wind training features, labels or folds")
    for label,arr in zip(["train_mean","persistence","field","strong_fallback","strict","filled"],predictions):
        write(out/(label+".csv"),["issue_utc","target_utc","prediction"],
              [(*key,val) for key,val in zip(keys,arr) if np.isfinite(val)])
    # Test observations are first looked up after issue files have been written.
    y=labels(times)
    known=np.isfinite(y)
    old=complete & known
    for i,r in enumerate(rows):
        reasons=set()
        if not complete[i]: reasons.add("incomplete_native_wind_lags")
        if not known[i]: reasons.add("missing_native_wind_field_target")
        check(reasons==set(r["historical_score_exclusion_reasons"]) and old[i]==r["is_historical_score_member"],
              "Membership mismatch "+str(i))
    # A separate regression test runs the unchanged fits on the original batch shapes.
    # Never use the old membership in the actual inference path or change a forecast.
    legacy=np.full(len(times),np.nan)
    with threadpool_limits(limits=1):
        for year,(scale,model) in fits.items():
            group=(rep.year_of(times)==year) & old
            legacy[group]=model.predict(scale.transform(np.asfortranarray(x[group])))
    diff=np.abs(legacy[old]-predictions[-1][old])
    check(diff.max()<1e-12,"Calendar batch changed the baseline beyond roundoff")
    batch=dict(n_different=int(np.count_nonzero(diff)),max_error_nt=float(diff.max()),
               original_batch_sha256=rep.array_hash(legacy[old],"<f8"),
               full_batch_on_original_sha256=rep.array_hash(predictions[-1][old],"<f8"),
               changed_issues=[k[0] for k,d in zip([k for k,b in zip(keys,old) if b],diff) if d])
    hashes={}
    for k,v,typ in [("issue",times,"<i8"),("target",y,"<f8"),("prediction",legacy,"<f8")]:
        hashes[k]=rep.array_hash(v[old],typ)
        original=expected[k+"_sha256"]
        if k=="prediction":
            identity=check_vector(v[old],hashes[k],original)
            check(identity,"Prediction differs from original replay")
        else:
            check(hashes[k]==original,k+" differs from original replay")
    check((len(y),complete.sum(),old.sum(),known.sum())==(692,500,491,671),"Counts")
    def group(i):
        if complete[i]: return "ready"
        if not bins[i,0] and not bins[i,3]: return "plasma_gaps"
        return "magnetic_gaps"
    write(out/"ledger.csv","issue_utc,target_utc,legacy_member,complete,reason,missing_cells,latest_nt,mean_nt,persistence_nt,field_nt,strong_nt,strict_nt,filled_nt,truth_nt".split(","),
          [(*key,int(old[i]),int(complete[i]),group(i),int(missing[i]),x[i,0],*[v[i] for v in predictions],y[i]) for i,key in enumerate(keys)])
    forecast_checks={"original_batch":identity}
    for n,h in {'strict.csv': 'a9968ebc67042f32b17f3879f156023733aa5441267c6384f62b851cb18e956a', 'field.csv': 'b31c52746e96665bd30feebba73dce6a5f6789ab785a34a133534a3c7cbcbbbe', 'filled.csv': 'eddfc11a12e982223e0a9ba93eb44516a968c25db83d4e0e01838e6d601c13b0', 'ledger.csv': '015cacc82ebb398ae7e06119b1cebf308ceae421269c21af89688b37a13a2ff6'}.items():
        forecast_checks[n]=match((out/n).read_bytes(),h)
        check(forecast_checks[n],"Wrong numerical reference: "+n)
    print("D1 reference checks",forecast_checks)
    receipt=dict(status="passed",forecast_checks=forecast_checks,release_sha256=KIT,protocol_sha256=LOCK,script_sha256=sha(Path(__file__)),
        source_files=219,old_array_identity=hashes,training=training,old_verified=int(old.sum()),batch_roundoff=batch,
        scheduled=len(rows),complete=int(complete.sum()),verified=int(known.sum()),
        runtime=[sys.version.split()[0],np.__version__,pd.__version__,sklearn.__version__],
        outputs={p.name:sha(p) for p in sorted(out.glob("*.csv"))})
    (out/"receipt.json").write_bytes((json.dumps(receipt,indent=2)+"\n").encode())
    print(receipt["status"],receipt["old_array_identity"],receipt["scheduled"],receipt["verified"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for arg in ("kit","wind","out"):
        p.add_argument("--"+arg,type=Path,required=True)
    a=p.parse_args()
    rebuild(a.kit,a.wind,a.out)
