"""Unified historical forecast evaluation. C5 suffixes identify the held-out spacecraft."""
import argparse, csv, hashlib, json, math, os, re, subprocess, sys, tempfile
from pathlib import Path
from types import SimpleNamespace
from datetime import datetime

ROOT = Path(__file__).resolve().parent
R = ROOT / "r2"
C = ROOT / "c5"
TASKS = ("c1", "c2", "c5-solo", "c5-psp")
FIELDS = ("issue_utc", "target_utc", "prediction")
VERSION = "1.1.0"
sys.path[0:0] = [str(R), str(C / "core")]

def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()

def verify():
    entries = (ROOT / "SHA256SUMS").read_text(encoding="utf8").splitlines()
    for entry in entries:
        sha, rel = entry.split("  ", 1)
        if digest(ROOT / rel) != sha:
            raise ValueError("Kit integrity failure: " + rel)

def save(f, value):
    f.parent.mkdir(parents=True, exist_ok=True)
    with f.open("x", encoding="utf8", newline="") as stream:
        stream.write(json.dumps(value, allow_nan=False, indent=2) + "\n")

def read(f):
    with f.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))

def write(f, header, values):
    f.parent.mkdir(exist_ok=True, parents=True)
    with f.open("x", encoding="utf8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(header)
        writer.writerows(values)

def utc(x):
    return x.replace("+00:00", "Z")

def load_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        if tuple(next(reader, [])) != FIELDS:
            raise ValueError("Require issue_utc,target_utc,prediction in this order")
        rows = []
        seen = set()
        for i, t, p in reader:
            for x in (i, t):
                if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", x):
                    raise ValueError("Require canonical UTC timestamps")
                datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ")
            if i in seen or not math.isfinite(float(p)):
                raise ValueError("Duplicate issue or non-finite prediction")
            seen.add(i)
            rows.append((i,t,p))
    if not rows:
        raise ValueError("Empty submission")
    return rows

def score(run, task, path, partial=False):
    rows = load_csv(path)
    if task in ("c1", "c2"):
        import score_submission as native
        block = "27_day_calendar" if task == "c1" else "28_day_calendar"
        with tempfile.TemporaryDirectory() as tmp:
            sub = Path(tmp) / "native.csv"
            write(sub, native.FIELDS, rows)
            result = native.score(SimpleNamespace(task=task, manifest=R/"public_manifest.zip",
                expected=None, reference=run/"r2"/"references"/(task+"_reference.npz"),
                submission=sub, require_full=not partial))
        pooled = result["scores"]["pooled"]
        lead, baseline = result["lead_hours"], result["baseline"]
        n = scorable = result["eligible_coverage"]["n"]
        matched = pooled["n"]
        units, weighting, groups = "nT", "issue", pooled["occupied_calendar_blocks"]
        x, y = (pooled["rmse_nt"][k] for k in ("submission","baseline"))
        intervals = pooled["contrasts"]["submission_minus_baseline"]["paired_intervals"]
        ci = intervals.get(block,{}).get("delta_rmse_ci95_nt")
        paired_hash = result["paired_issues_sha256"]
    else:
        from evaluate import evaluate
        mission = task.split("-")[1]
        panel = run/"c5"/"base"
        result = evaluate(panel, mission, (dict(mission=mission, issue=i, target=t,
                           prediction_kms=p) for i,t,p in rows), partial=partial)
        lead, baseline = 24, "source_ar"
        n, scorable, matched = (result[k] for k in ("eligible","scorable","matched"))
        units, weighting, groups, block = "km/s", "orbit", result["orbits"], "test_orbit"
        x, y = (result["orbit_weighted_rmse_kms"][k] for k in ("submitted","source_ar"))
        ci = result.get("minus_source_ar",{}).get("ci95")
        times = {utc(a["issue"]) for a in read(panel/"daily_pairs.csv")
                 if a["mission"] == mission and a["truth"]}
        import numpy as np
        clock = sorted(i[:-1] for i,t,p in rows if i in times)
        paired_hash = hashlib.sha256(np.array(clock,dtype="datetime64[ns]").astype("<i8").tobytes()).hexdigest()
    return dict(version=VERSION,task=task,lead_hours=lead,units=units,weighting=weighting,
                eligible=n, submitted=len(rows), scorable=scorable, matched=matched,
                coverage=len(rows)/n, rmse=x, baseline=baseline, matched_reference=y,
                delta=x-y, ci95=ci, group=block, groups=groups, paired_issues_sha256=paired_hash)

def samples(run,task):
    if task in ("c1","c2"):
        items = json.loads((R/"predictions/prediction_manifest.json").read_bytes())["tasks"][task]["methods"]
        for name, item in items.items():
            f = R/item["path"]
            if digest(f) != item["sha256"]:
                raise ValueError("Prediction file drift")
            yield name, [(a["issue_utc"], a["target_utc"], a["prediction_nt"]) for a in read(f)]
    else:
        mission = task.split("-")[1]
        for f, keys in [(run/"c5/base/daily_pairs.csv", ["last","ar","ridge","local_ridge"]),
                        (C/"results/small.csv",["forest","hgb","gru"]),
                        (C/"results/bolt.csv",["bolt"]), (C/"results/chronos2.csv",["chronos2"])]:
            rows = [a for a in read(f) if a["mission"] == mission]
            for k in keys:
                yield k, [(utc(a["issue"]),utc(a["target"]),a[k]) for a in rows]

def table(run):
    outputs = []
    for task in TASKS:
        for k, rows in samples(run,task):
            f = run/"examples"/task/(k+".csv")
            write(f,FIELDS,rows)
            result = score(run,task,f,partial=k=="surya_plus_scalar_ridge")
            regime = ("within_target_control" if k=="local_ridge" else
                      "cross_spacecraft" if task.startswith("c5") else "historical")
            outputs.append(dict(method=k, regime=regime, **result))
    save(run/"main.json",outputs)
    fields = [k for k in outputs[0] if k!="ci95"] + ["ci95_low","ci95_high"]
    write(run/"main.csv",fields,[[a[k] for k in fields[:-2]]+(a["ci95"] or ["",""]) for a in outputs])
    return outputs

def reproduce(args):
    run = args.run.resolve()
    run.mkdir(parents=True)
    env = dict(os.environ, PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1",
               PYTHONNOUSERSITE="1", LOKY_MAX_CPU_COUNT="1")
    env.pop("PYTHONPATH",None)
    def launch(exe,*command):
        subprocess.run([str(exe),"-B",*map(str,command)],check=True,env=env)
    r2 = ["--source",args.source_r2.resolve()] if args.source_r2 else []
    launch(sys.executable,R/"reproduce_paper.py","--python-c2",args.python_c2.resolve(),
           "--python-figure",args.python_figure.resolve(),"--work",run/"r2",*r2)
    cache = args.source_c5.resolve() if args.source_c5 else run/"downloads-c5"
    launch(args.python_c5 or args.python_c2,ROOT/"replay_c5.py",cache,run/"c5")
    launch(args.python_figure,ROOT/"benchmark.py","table","--run",run)
    launch(args.python_figure,ROOT/"check.py","--run",run)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    cmds = p.add_subparsers(dest="action",required=True)
    for name in ("score","table","reproduce"):
        q = cmds.add_parser(name)
        q.add_argument("--run",type=Path,required=True)
        if name=="score":
            q.add_argument("--task",choices=TASKS,required=True)
            q.add_argument("--csv",type=Path,required=True)
            q.add_argument("--out",type=Path,required=True)
            q.add_argument("--partial",action="store_true")
        if name=="reproduce":
            for key in ("python-c2","python-figure","python-c5","source-r2","source-c5"):
                q.add_argument("--"+key,type=Path,required=key in ("python-c2","python-figure"))
    args = p.parse_args()
    verify()
    if args.action=="reproduce":
        reproduce(args)
    elif args.action=="table":
        rows = table(args.run)
        print(len(rows),"matched comparisons")
    else:
        res = score(args.run,args.task,args.csv,args.partial)
        save(args.out,dict(submission_sha256=digest(args.csv),**res))
        print(res)
if __name__=="__main__":
    main()
