"""Entry and audit commands for a full checkout or a comparison kit."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import sys
from tables import assemble

EXP = Path(__file__).resolve().parents[1]
ROOT = EXP.parent
sys.path.insert(0, str(EXP / "certify"))
from replay_ids import REPLAYS, HELP


def call(script,*args):
    subprocess.run([sys.executable,"-B",script,*args],cwd=ROOT,check=True)


def read(path):
    with path.open(encoding="utf8",newline="") as f:
        return list(csv.DictReader(f))


def enter(a):
    out = a.out
    data = out / "data"
    script = EXP / "certify/run.py"
    model = a.model.resolve()
    sys.path.insert(0,str(ROOT))
    adapter = runpy.run_path(str(model))
    if a.task.startswith("D"):
        from spacewx import load_dataset
        from spacewx.selection import develop
        sys.path.insert(0,str(EXP/"controls"))
        from controlled import Controlled
        k = "KP" if a.task=="D7" else a.task
        scalar = k in ("D1","D2","D3")
        if scalar and not a.calendar:
            raise SystemExit("D1-D3 require --calendar from a prepared full checkout. See analysis/tools/benchmark.py inputs --help")
        if a.reference or (a.calendar and not scalar):
            raise SystemExit("Use --calendar only for D1-D3 and --reference only for R1-R3.")
        ds = Controlled(k) if k in ("D4","D5","KP") else load_dataset(k,a.calendar)
        folds = develop(ds,out,models=adapter["candidates"](a.task))
        info = dict(task=a.task,folds=len(folds),model_sha256=hashlib.sha256(model.read_bytes()).hexdigest())
        (out/"entry.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf8")
        print(a.task, len(folds), "folds. See",out/"scores")
        return
    if a.calendar:
        raise SystemExit("Use --calendar only for D1-D3")
    fit = adapter["fit"]
    out.mkdir(parents=True)
    call(script,"prepare",a.task,"--out",data)
    predict = fit(a.task, read(data/"train.csv"),read(data/"validation.csv"))
    queries = read(data/"queries.csv")
    pred = out / "predictions.csv"
    with pred.open("x",newline="",encoding="utf8") as f:
        w = csv.writer(f,lineterminator="\n")
        w.writerow(["id","p"])
        for row in queries:
            key = row.pop("id")
            w.writerow([key,predict(row)])
    replay = REPLAYS[a.task]
    ref = a.reference or replay.reference
    call(script,"compare",a.task,"--data",data,"--predictions",pred,"--reference",ref,
         "--out",out/"report")
    call(script,"replay",a.task,"--report",out/"report","--out",out/"replay")
    info = dict(task=a.task,forecast=replay.forecast,protocol=replay.protocol,
                target=replay.target,reference=ref,options=len(queries),
                model_sha256=hashlib.sha256(model.read_bytes()).hexdigest())
    (out/"entry.json").write_text(json.dumps(info,indent=2)+"\n",encoding="utf8")
    print(a.task,ref,len(queries),"options. See",out/"report/summary.csv")


def audit(out):
    out.mkdir(parents=True)
    call(EXP/"resource/catalog.py")
    assemble(out/"tables")
    call(EXP/"resource/example.py",out/"radio")
    call(EXP/"value/versions.py",out/"versions")
    v = out/"versions"
    g = read(v/"shared.csv")
    c = [r for r in read(v/"coverage.csv") if r["mode"]=="last"]
    f = [r for r in read(v/"directions.csv") if r["mode"]=="last"]
    ci = read(out/"tables/ci.csv")
    numbers = dict(calls=sum(int(x["calls"]) for x in c),
                   after_issue=sum(int(x["after_issue"]) for x in c),
                   strict_flips={k:sum(int(x["flip"]) for x in f if x["metric"]==k)
                                 for k in ("hits","false_hours","brier","common_brier")},
                   independent=sum(int(x["independent"])!=0 for x in g),
                   shared=sum(int(x["shared"])!=0 for x in g),
                   retained_95=sum(int(x["retained_of_999"] or 0)>=950 for x in g))
    short, = read(out/"radio/report/summary.csv")
    lines = ["# SpaceWx-Bench audit","",
        "## Development scores","",
        "See [Table 3](tables/table3.csv), [source cells](tables/cells.csv) and [13 folds](tables/folds.csv).",
        "These summarize released losses. No retraining of the attention or foundation models is involved.","",
        "## R1 · Which version?","",
        f"Taking the last available edition per target regardless of issue time introduces future reports in {numbers['after_issue']:,} of {numbers['calls']:,} calls.",
        f"Across six pairs in each of two windows, Brier order changes sign {numbers['strict_flips']['brier']} times and timely-hit order changes sign {numbers['strict_flips']['hits']} times.",
        "The deliberately invalid control is excluded from model selection. See [scores](versions/scores.csv), [coverage](versions/coverage.csv) and [paired date sensitivity](versions/blocks.csv).","",
        f"In the separate eleven-service study, {numbers['independent']} of 110 orders are strict with separate extrema and {numbers['shared']} with common outages. Of those, {numbers['retained_95']} retain direction in at least 95% of the 999 paired 27-day draws.",
        "See [paired endpoints](versions/shared.csv). The command reads archived extrema and resampling counts.","",
        "## R3 · Whose loss?","",
        "MLP minus latest outlook, edited verification. Positive differences favor the outlook.",""]
    for r in ci:
        if r["label"]=="edited" and r["metric"] in ("mean","event","quiet"):
            lines.append("- %s (%s days)  %.5f  [%.5f, %.5f]"%
                         (r["metric"],r["n"],float(r["estimate"]),float(r["lo"]),float(r["hi"])))
    lines.extend(["","See [archived intervals](tables/ci.csv) and [event scores](tables/alerts.csv).","",
        "## R2 · What does a forecast field add?","",
        "Refit short-history ridge and replay the endpoints. MAE reduction in sfu is %.3f on intact inputs and ranges from %.3f to %.3f under the tested outages."%
        tuple(float(short[k]) for k in ("intact","low","high")),
        "The [longer histories](tables/summary.csv) are intact-input comparisons only. The range above is not a confidence interval.",""])
    (out/"README.md").write_text("\n".join(lines),encoding="utf8")
    (out/"counts.json").write_text(json.dumps(numbers,indent=2)+"\n",encoding="utf8")
    print(out/"README.md")


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["enter","audit","tables"])
    if sys.argv[1:2]==["enter"]:
        p.add_argument("task",choices=["D"+str(i) for i in range(1,8)]+list(REPLAYS), help=HELP)
        p.add_argument("--calendar",type=Path,help="Prepared D1-D3 calendar in a full checkout")
        p.add_argument("--reference")
        p.add_argument("--model",type=Path,default=EXP/"value/entry.py",help="Trusted local Python file with candidates (D) or fit (R)")
    p.add_argument("--out",type=Path,required=True)
    a = p.parse_args()
    a.out = a.out.resolve()
    if a.out.exists():
        p.error("Choose a fresh output folder")
    if a.action=="enter":
        enter(a)
    elif a.action=="audit":
        audit(a.out)
    else:
        assemble(a.out)
