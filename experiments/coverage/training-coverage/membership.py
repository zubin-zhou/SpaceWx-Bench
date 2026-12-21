"""Reconstruct training candidates without consulting any evaluation outcomes."""
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/"reproduce"))
import prepare_folds as inputs
from folds import TASKS, HOUR, require, utc


def read(p):
    return json.loads(p.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def clock(x):
    return inputs.replay.clocks([x])[0]


def original(run, task, key):
    ref = next(row for row in read(run/"folds/folds.json")["tasks"][task] if row["fold"] == key)
    path = run/"folds"/task/(key+".npz")
    require(digest(path) == ref["sha256"], "Changed reference fold")
    with np.load(path, allow_pickle=False) as z:
        tr = z["tr_time"]
        require(np.all(np.diff(tr)>0), "Time order")
        x = z["tr_x"][:,::-1,:].transpose(0,2,1).reshape(len(tr),-1)
        return ref, tr, x, z["tr_y"], z["tr_group"]


def near_earth(run, cache, task):
    wind = task == "wind-field-grid"
    kit = run/"calendar/artifacts/AlphaSolar-Bench-v1.1.0.zip"
    require(digest(kit)==inputs.KIT_SHA, "Different core archive")
    with ZipFile(kit) as z:
        manifest = z.read("r2/public_manifest.zip")
    require(sha256(manifest).hexdigest()==inputs.MANIFEST, "Wrong split inventory")
    opts = SimpleNamespace(source=cache if wind else run/"calendar/dst-grid/source",
                           candidate=inputs.R2/"toolkit")
    if wind and (cache/"wind/wind").is_dir():
        opts.source = cache/"wind"
    with ZipFile(BytesIO(manifest)) as bundle:
        feature, label, _, info = (inputs.near.wind_pipeline if wind else inputs.near.dst_pipeline)(
            opts, bundle, inputs.replay)
    require(info["exact_files"] == 219 if wind else len(info["exact_omni_years"])==16, "Inputs changed")
    step = (48 if wind else 1)*HOUR
    for key in TASKS[task]:
        ref, tr, train_x, train_y, groups = original(run,task,key)
        end = clock(ref["fit_cutoff_utc"])
        segments = (tr[tr < clock("2020-01-01T00:00:00Z")], tr[tr >= clock("2022-01-01T00:00:00Z")])
        first, last = segments
        require(len(first)+len(last)==len(tr) and min(len(first),len(last))>0, "Legacy validation years")
        require(all(np.all(np.diff(a) % step == 0) for a in segments), "Cadence changed")
        t = np.concatenate([np.arange(first[0], first[-1]+step, step, dtype=np.int64),
                            np.arange(last[0], end-75*HOUR, step, dtype=np.int64)])
        require((t[-1]+75*HOUR)<end and first[-1]+75*HOUR<clock("2020-01-01T00:00:00Z"),"Training cutoff")
        registered = np.isin(t,tr)
        require(np.array_equal(tr,t[registered]), "Old timestamps")
        x, y = feature(t), label(t)
        require(np.array_equal(x[registered],train_x) and np.array_equal(y[registered],train_y), "Original arrays")
        valid = np.isfinite(y)
        ready = np.isfinite(x).all(axis=1)
        require((ready[registered] & valid[registered]).all(), "Legacy inputs or outcomes")
        add = valid & ~ready
        yield task, key, t, x, y, inputs.replay.year_of(t).astype("U4"), registered, add, t>tr[-1], ready


def transfers(run, cache):
    folder = cache/"spacecraft"
    inputs.spacecraft.validate(inputs.CORE,folder)
    for source, target in (("psp","solo"),("solo","psp")):
        task = source+"-to-"+target+"-grid"
        ref, tr, train_x, train_y, groups = original(run,task,"transfer")
        rows, values = inputs.spacecraft.candidates(inputs.build,folder,source)
        a = rows[(rows.split=="train") & rows.in_domain].copy()
        t = inputs.pd.DatetimeIndex(a.issue).as_unit("ns").asi8
        require((t+25*HOUR<=clock(ref["fit_cutoff_utc"])).all(), "Transfer training cutoff")
        y = values.reindex(a.target).to_numpy()
        x = a["last"].to_numpy()[:,None]
        orbit = a.orbit.to_numpy(dtype=str)
        ready = a.legacy_member.to_numpy()
        registered = ready & np.isfinite(y)
        for new, old in ((t,tr),(x[:,0],train_x[:,0]),(y,train_y),(orbit,groups)):
            require(np.array_equal(new[registered],old), "Changed source split")
        add = ~ready & np.isfinite(x[:,0]) & np.isfinite(y)
        yield task,"transfer",t,x,y,orbit,registered,add,t>tr[-1],ready


def sources(run, cache):
    for task in ("wind-field-grid","dst-grid"):
        yield from near_earth(run,cache,task)
    yield from transfers(run,cache)


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--cache", type=Path)
    a = p.parse_args()
    for task,key,t,x,y,g,base,add,tail,ready in sources(a.run,a.cache or a.run/"inputs"):
        print(task,key,len(t), int(base.sum()), int(add.sum()), int((add & tail).sum()),
              int((~base & ready & np.isfinite(y)).sum()),len(set(g[base])),len(set(g[base|add])),
              len(set(g[add])),utc(t[0]),utc(t[-1]),flush=True)
