"""Export registered training cases and forecast histories without test labels.

Use a completed calendar and the associated source cache. All generated files
are local derivatives of provider data, not for redistribution.
"""
import argparse
import csv
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from zipfile import ZipFile

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
BENCH = ROOT/"benchmark"
R2 = BENCH/"r2"
CORE = BENCH/"c5/core"
sys.path[:0] = [str(p) for p in (BENCH, R2/"toolkit", R2, CORE, BENCH/"issue_grid/d3")]
from folds import COUNTS, FIELDS, HOUR, TASKS, VERSION, require, utc
import replay
import rebuild_public_subset as near
import build
import rebuild as spacecraft

KIT_SHA = "4d4a0ff1c7d8a08c4a4bbb20f7fdbdffdd2ae160ea62df0e364162d94470b9ba"
MANIFEST = "9a89c168fe7cd6ef31ffc3a527ca08c7c39bad97d5e5578e0c6259703e403577"


def read(file):
    return json.loads(file.read_bytes())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def schedule(task):
    with (BENCH/"origins"/(task+".csv")).open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f))
    lead = 72 if task == "wind-field-grid" else 24
    t = replay.clocks(r["issue_utc"] for r in rows)
    require(len(rows) == COUNTS[task] and np.all(np.diff(t)>0)
            and all(r["target_utc"] == utc(k+lead*HOUR) and not r["prediction"] for k,r in zip(t,rows)),
            "Public template changed")
    return t


def reshape(x, width):
    # The historical estimators use channels first, with newest lag first.
    return np.ascontiguousarray(x.reshape(len(x),width,24).transpose(0,2,1)[:,::-1,:])


def write(out, task, fold, source, cutoff, train, test):
    tr, x, y, groups = train
    test_t, future_inputs, test_groups = test
    lead = 72 if task == "wind-field-grid" else 24
    if fold == "transfer":
        _, inverse, counts = np.unique(groups, return_inverse=True, return_counts=True)
        w = 1./counts[inverse]
        w /= w.sum()
    else:
        w = np.full(len(tr), 1./len(tr))
    dest = out/task/(fold+".npz")
    dest.parent.mkdir(parents=True, exist_ok=True)
    with dest.open("xb") as f:
        np.savez_compressed(f, tr_time=tr, tr_x=x, tr_y=y, tr_group=groups, tr_weight=w,
                            test_time=test_t, test_x=future_inputs, test_group=test_groups)
    return dict(fold=fold, source=source, fit_cutoff_utc=cutoff, channels=FIELDS[task],
                lead_hours=lead, train_n=len(tr), test_n=len(test_t), sha256=digest(dest),
                first_issue=utc(test_t[0]), last_issue=utc(test_t[-1]),
                latest_training_target=utc(tr[-1]+lead*HOUR))


def near_earth(args, bundle, task, entries):
    wind = task == "wind-field-grid"
    clock = schedule(task)
    years = replay.year_of(clock)
    key = "c1_wind_b72" if wind else "c2_dst24"
    spec = json.loads(bundle.read("folds.json"))[key]
    if wind:
        raw = args.wind or args.cache/"wind"
        root = raw if (raw/"wind").is_dir() else raw.parent
        require((root/"wind").is_dir(), "Expected a Wind source directory named wind")
        lookup, labels, _, src = near.wind_pipeline(SimpleNamespace(source=root),bundle,replay)
        require(src["exact_files"] == 219, "Missing Wind sources")
        receipt = read(args.calendar/"input-grid/d1/receipt.json")["training"]
    else:
        memberships = replay.record_rows(bundle,"c2_training_memberships.jsonl.gz")
        options = SimpleNamespace(source=args.calendar/"dst-grid/source", candidate=R2/"toolkit")
        lookup, labels, _, src = near.dst_pipeline(options,bundle,replay)
        require(src["exact_omni_years"] == list(range(2010,2026)) and
                src["lagged_features"] == ["dst__dst", "omni__plasma_speed", "omni__proton_density",
                                           "omni__bz_gsm", "omni__field_mag_avg"], "D2 schema changed")
        receipt = read(args.calendar/"dst-grid/baselines/receipt.json")["folds"]
    for year in TASKS[task]:
        train = (replay.clocks(spec[year]["target_valid_fit_origins_utc"]) if wind else
                 replay.clocks(row["issue_utc"] for row in memberships if int(year) in row["tree_fit_years"]))
        cutoff = spec[year]["fit_cutoff_utc"]
        stop = replay.clocks([cutoff])[0]
        test = clock[years == int(year)]
        require(train[-1] + (74 if wind else 26)*HOUR < stop <= test[0], "Label deadline")
        # labels is queried only at the registered earlier training origins.
        x, y = lookup(train), labels(train)
        valid = receipt[year]
        inputs = "training_features_sha256" if wind else "training_scalar_sha256"
        targets = "training_label_sha256" if wind else "training_target_sha256"
        require(valid["fit_cutoff_utc"] == cutoff
                and valid["training_issue_sha256"] == replay.array_hash(train,"<i8")
                and valid[inputs] == replay.array_hash(x,"<f8" if wind else "<f4")
                and valid[targets] == replay.array_hash(y,"<f8"), "Different training data")
        width = len(FIELDS[task])
        entries[task].append(write(args.out,task,year,"Wind" if wind else "OMNI2",cutoff,
                       (train, reshape(x,width), y, replay.year_of(train).astype("U4")),
                       (test, reshape(lookup(test),width), np.full(len(test),year))))


def transfer(args, entries):
    path = args.spacecraft or args.cache/"spacecraft"
    spacecraft.validate(CORE,path)
    frames = {m:spacecraft.candidates(build,path,m) for m in ("psp","solo")}
    fitted = read(args.calendar/"input-grid/d3/reconstruction.json")["source_ar"]

    def clocks(series):
        return pd.DatetimeIndex(series).as_unit("ns").asi8

    def history(frame, speed):
        values = np.column_stack([speed.reindex(frame.issue-lag*spacecraft.H).to_numpy()
                                  for lag in range(25,1,-1)])
        require(np.array_equal(values[:,-1], frame["last"].to_numpy(), equal_nan=True)
                and np.array_equal(np.isfinite(values).sum(axis=1), frame.n24.to_numpy()), "Speed lags")
        return np.ascontiguousarray(values[:,:,None])

    for source,target in (("psp","solo"), ("solo","psp")):
        task = source+"-to-"+target+"-grid"
        if task not in entries:
            continue
        rows, speed = frames[source]
        train = rows[(rows.split=="train") & rows.legacy_member].copy()
        train["label"] = speed.reindex(train.target).to_numpy()
        train = train.dropna(subset=["label"])
        require(len(train) == fitted[source]["n"] and
                sorted(train.orbit.unique().tolist()) == fitted[source]["training_orbits"]
                and (train.target + spacecraft.H <= build.CUT).all(), "Source orbit split")
        other, obs = frames[target]
        test = other[(other.split=="test") & other.in_domain].copy()
        times = clocks(test.issue)
        require(np.array_equal(times,schedule(task)), "Target schedule")
        entries[task].append(write(args.out,task,"transfer",source,utc(build.CUT.value),
                  (clocks(train.issue),history(train,speed),train.label.to_numpy(),
                   train.orbit.to_numpy(dtype=str)),
                  (times,history(test,obs),test.orbit.to_numpy(dtype=str))))


def prepare(args):
    # A transfer fit depends on the spacecraft reconstruction only.
    include_near, include_transfer = args.dataset != "D3", args.dataset in (None,"D3")
    selected = {"D1": ("wind-field-grid",), "D2": ("dst-grid",),
                "D3": ("psp-to-solo-grid","solo-to-psp-grid")}
    entries = {t: [] for t in selected.get(args.dataset, TASKS)}
    args.out.mkdir(exist_ok=False, parents=True)
    if include_near:
        kit = args.calendar/"artifacts/AlphaSolar-Bench-v1.1.0.zip"
        require(digest(kit) == KIT_SHA, "Frozen core archive required")
        with ZipFile(kit) as z:
            manifest = z.read("r2/public_manifest.zip")
        require(sha256(manifest).hexdigest() == MANIFEST, "Frozen membership required")
        with ZipFile(BytesIO(manifest)) as bundle:
            for task in ("wind-field-grid","dst-grid"):
                if task in entries:
                    near_earth(args,bundle,task,entries)
    if include_transfer:
        transfer(args,entries)
    index = dict(version=VERSION, kit_sha256=KIT_SHA if include_near else None,
                 manifest_sha256=MANIFEST if include_near else None,
                 hours_before_issue=list(range(25,1,-1)), tasks=entries)
    with (args.out/"folds.json").open("x", encoding="utf8",newline="\n") as f:
        json.dump(index,f,indent=2,allow_nan=False)
        f.write("\n")
    from dataset_catalog import inspect
    inspect(args.dataset,folds=args.out)
    print("Wrote",sum(map(len,entries.values())),"folds. Keep all fold files local.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--calendar", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path, default=Path(".replay/observations"))
    p.add_argument("--wind", type=Path)
    p.add_argument("--spacecraft", type=Path)
    p.add_argument("--dataset", choices=("D1","D2","D3"), help="Export only this dataset")
    prepare(p.parse_args())
