"""End-to-end acceptance of the calendar task, example submissions and v1.1.0 compatibility."""
from pathlib import Path
from tempfile import TemporaryDirectory
import argparse
import csv
import json
import shutil
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from dst_grid.commands import fixed_forecasts
from dst_grid.evaluation import Panel, evaluate, load_submission, expected_file, save, digest


def require(test, reason):
    if not test:
        raise AssertionError(reason)


def reject(fn):
    try:
        fn()
    except (ValueError, csv.Error, OverflowError):
        return
    raise AssertionError("An invalid input was accepted")


def run_script(name, *args, bad=False):
    result = subprocess.run([sys.executable,"-B",HERE.parent/name,*args],capture_output=True,text=True)
    if bad:
        require(result.returncode == 2, f"Expected validation error: {result.stderr}")
    else:
        require(result.returncode == 0, result.stderr)


def check(kit, run, tmp):
    for item in json.loads((HERE/"identities.json").read_bytes()):
        expected_file(run,item)
    panel = Panel.read(run)
    controls = fixed_forecasts(run,panel)
    with (HERE.parent/"origins/dst-grid.csv").open() as f:
        r = csv.reader(f)
        require(next(r)==["issue_utc","target_utc","prediction"],"Template schema changed")
        require(list(r)==[[i,t,""] for i,t in panel.keys],"Template differs from calendar")
    report = json.loads((run/"study.json").read_bytes())
    first = report["grid"]["native_tree_vs_strict_tree"]
    require(abs(first["mse_identity"]["discrepancy_nt2"])<1e-8,"MSE accounting")
    require(first["strata"]["calendar"]["paired"]["delta_nt"]==0,"Common estimates changed")
    require(first["strata"]["added_grid"]["paired"]["n"]==0,"Abstention treated as an issue")
    require(first["strata"]["dst_le_minus_200"]["eligible"]==16,"Severe hours dropped")
    require(report["hourly"]["native_tree_vs_strict_tree"]["strata"]["calendar"]["lowest_truth_nt"]==-406,
            "Missing hourly minimum")
    example = tmp/"example.csv"
    partial = tmp/"partial.csv"
    for path, flag in [(example,[]),(partial,["--complete-only"])]:
        run_script("dst_grid/example.py","--inputs",run/"inputs","--out",path,*flag)
    values,_ = load_submission(example,panel,False)
    subset,_ = load_submission(partial,panel)
    require(np.array_equal(np.isfinite(subset),panel.legacy),"Incorrect example issuance")
    require(np.array_equal(values[panel.legacy],subset[panel.legacy]),"Example forecast drift")
    args = ["--run",run,"--task","dst-grid"]
    a,b = run/"examples/native_tree.csv", run/"examples/strict_tree.csv"
    run_script("score.py",*args,"--csv",a,"--out",tmp/"single.json")
    run_script("compare.py",*args,"--a",a,"--b",b,"--fallback","persistence","--out",tmp/"double.json")
    for name in ("single","double"):
        check = json.loads((tmp/f"{name}.json").read_bytes())
        require(check["strata"]==first["strata"],f"{name} comparison differs from replay")
    run_script("score.py",*args,"--csv",partial,"--out",tmp/"missing.json",bad=True)
    run_script("score.py",*args,"--csv",partial,"--out",tmp/"partial.json","--partial")
    run_script("compare.py",*args,"--a",a,"--b",b,"--fallback","registered-reference","--out",tmp/"wrong.json",bad=True)
    run_script("compare.py",*args,"--a",example,"--b",partial,"--fallback","persistence","--out",tmp/"example.json")
    ex = json.loads((tmp/"example.json").read_bytes())["strata"]["calendar"]
    require(ex["paired"]["n"]==8055 and ex["paired"]["delta_nt"]==0 and ex["policy"]["n"]==8760,"Example mismatch")

    header="issue_utc,target_utc,prediction\n"
    x,y = panel.keys[0]
    row = f"{x},{y},1.5\n"
    malformed=[row+row,row.replace(x,panel.keys[1][0]),row.replace(y,panel.keys[1][1]),
               row.replace("1.5","nan"),row.replace("1.5","inf"),row.replace("1.5","1e300"),
               row.replace("1.5",""),row.replace("1.5","4,3"),row.replace("Z","+00:00")]
    probe = tmp/"case.csv"
    for body in malformed:
        probe.write_bytes((header+body).encode())
        reject(lambda: load_submission(probe,panel))
    probe.write_bytes(header.encode())
    blank,_ = load_submission(probe,panel)
    empty = evaluate(panel,blank,blank,["a","b"],False)["strata"]["calendar"]
    require(empty["paired"]["rmse_nt"] is None and empty["policy"]["delta_nt"]==0 and
            empty["a"]["fallback_scored"]==8760,"Empty forecasts deserve no paired estimate")
    panel.truth[0] = np.nan
    missing = evaluate(panel,values,blank,["a","b"],False)["strata"]["calendar"]
    require(missing["eligible"]==8760 and missing["policy"]["n"]==8759 and
            missing["a"]["issued_without_truth"]==1 and missing["b"]["fallback_scored"]==8759,
            "Missing labels must never be imputed")
    (tmp/"inputs").mkdir()
    (tmp/"inputs/grid.csv").write_bytes((run/"inputs/grid.csv").read_bytes()+b"\n")
    reject(lambda: Panel.read(tmp))
    legacy = tmp/"legacy/r2/references"
    legacy.mkdir(parents=True)
    shutil.copyfile(run/"legacy.npz",legacy/"c2_reference.npz")
    old = ["--run",tmp/"legacy","--task","dst","--kit",kit]
    run_script("score.py",*old,"--csv",b,"--out",tmp/"old.json")
    historical = json.loads((tmp/"old.json").read_bytes())
    require(historical["matched"]==8055 and abs(historical["delta"])<1e-10,"Original tree regression")
    run_script("compare.py",*old,"--a",run/"examples/surya.csv","--b",b,
               "--fallback","registered-reference","--out",tmp/"old-pair.json")
    old_pair = json.loads((tmp/"old-pair.json").read_bytes())
    require(old_pair["submissions"]["a"]["issued"]==6058,"Original Surya regression")
    return dict(status="passed", calendar=8760, legacy=8055, new_issues=705, hourly=26280,
                legacy_rmse_nt=historical["rmse"], bad_csv_cases_rejected=len(malformed),
                test_cases=["signed input drift","unknown verification","empty panel","wrong policy",
                            "full and partial examples","single and paired CLI","old CLI","calendar identity"],
                example=ex, scores_sha256=digest(run/"scores.csv"))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for opt in ("kit","run","out"):
        cli.add_argument("--"+opt,type=Path,required=True)
    opt = cli.parse_args()
    with TemporaryDirectory() as fresh:
        verdict = check(opt.kit,opt.run,Path(fresh))
    save(opt.out,verdict)
    print("Calendar and legacy checks passed.")
