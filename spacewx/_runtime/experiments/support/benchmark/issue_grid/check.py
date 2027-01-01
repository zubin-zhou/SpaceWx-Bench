"""End-to-end acceptance for a new D1 and D3 calendar replay."""
import argparse
import csv
import json
from math import isclose
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

BASE = Path(__file__).resolve().parents[1]


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def require_pair(got, ref):
    for key,old in [("a_rmse","a_rmse"),("b_rmse","b_rmse"),("a_minus_b_rmse","delta_rmse")]:
        check(isclose(got[key],ref[old],rel_tol=0,abs_tol=1e-8),key)
    check(all(abs(x-y)<1e-8 for x,y in zip(got["a_minus_b_rmse_ci95"],ref["ci95"])),"Interval mismatch")


def test(run, tmp):
    results={}
    count=0
    def invoke(cmd,*args,bad=None):
        nonlocal count
        count+=1
        out=tmp/(str(count)+".json")
        complete=subprocess.run([sys.executable,"-B",BASE/(cmd+".py"),"--run",run,"--out",out,*args],
                                stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding="utf-8",errors="replace")
        if bad:
            check(complete.returncode!=0 and not out.exists() and bad in complete.stderr, complete.stderr)
            return
        check(complete.returncode==0,complete.stderr)
        return json.loads(out.read_bytes())

    for task,tag in [("wind-field-grid","wind"),("psp-to-solo-grid","solo"),("solo-to-psp-grid","psp")]:
        wind=tag=="wind"
        folder=run/("d1" if wind else "d3")
        a=folder/("filled.csv" if wind else tag+"-relaxed_ar_kms.csv")
        b=folder/("strict.csv" if wind else tag+"-ar_kms.csv")
        fallback="persistence" if wind else "fixed-400"
        template=BASE/"origins"/(task+".csv")
        roster=folder/("issues.csv" if wind else tag+"-issues.csv")
        def read(p):
            with p.open(encoding="utf-8",newline="") as f:
                return list(csv.reader(f))
        form=read(template)
        check(form[0]==["issue_utc","target_utc","prediction"] and all(r[2]=="" for r in form[1:]),"Template values")
        check([r[:2] for r in form]==[r[:2] for r in read(roster)],"Template keys")
        args=["--task",task]
        report=invoke("compare",*args,"--fallback",fallback,"--a",a,"--b",b)
        single=invoke("score",*args,"--csv",a,*([] if wind else ["--partial"]))
        scores=json.loads((folder/"scores.json").read_bytes())
        matched=report["paired_forecast_scores"]
        expected={"wind":(692,671,491),"solo":(522,419,381),"psp":(818,349,224)}[tag]
        check((report["eligible"],report["known_truth"],matched["n"])==expected and matched["a_minus_b_rmse"]==0,"Legacy support")
        key="paired_fallback_policy_scores_on_known_truth"
        check(report[key]==single[key] and report[key]["n"]==expected[1],"Single-model scoring")
        if wind:
            comp=scores["strata"]["calendar"]["filled_minus_policy"]
            require_pair(report[key],comp["strict_persistence"])
            strong=invoke("compare",*args,"--fallback","field-ridge","--a",a,"--b",b)
            require_pair(strong[key],comp["strict_strong"])
        else:
            ref=scores["directions"][tag]["relaxed_minus_strict"]["calendar"]
            require_pair(report[key],ref["observed"])
            bounds=report["d3_missing_truth_sensitivity"]["fallback_policies_on_full_eligible_roster"]
            check(all(abs(x-y)<1e-8 for x,y in zip(bounds["a_minus_b_mse_bounds_km2_s2"],
                                                       ref["all_truth_delta_mse_bounds"])),"D3 bounds")
            check(report["unverified_with_different_policy_forecasts"]==ref["missing_truth_on_different_forecasts"],"Unknown contrasts")
        results[task]={"counts":list(expected),"policy":report[key],"common":matched}
    empty=tmp/"empty.csv"
    header="issue_utc,target_utc,prediction\n"
    empty.write_bytes(header.encode())
    pair=invoke("compare","--task",task,"--a",empty,"--b",empty,"--fallback",fallback)
    check(pair["paired_forecast_scores"]["a_rmse"] is None and
          pair[key]["a_minus_b_rmse"]==0 and pair[key]["n"]==349,"Empty pair or imputed observation")
    invoke("score","--task",task,"--csv",a,bad="--partial")
    invoke("compare","--task",task,"--a",a,"--b",b,"--fallback","persistence",bad="fixed-400")
    first=a.read_text().splitlines()[1]
    i,t,v=first.split(",")
    invalid=tmp/"bad.csv"
    for body,error in [(first+"\n"+first,"duplicate"),(f"{i},{t},nan","finite"),(f"{i},{i},1","match"),
                       (f"{i},{t},1e300","overflow")]:
        invalid.write_bytes((header+body+"\n").encode())
        invoke("score","--task",task,"--csv",invalid,"--partial",bad=error)
    return dict(status="passed",commands=count,panels=results,
                negative_tests=["partial flag","wrong fallback","duplicate","NaN","wrong target","overflow"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    args=p.parse_args()
    with TemporaryDirectory() as path:
        verdict=test(args.run,Path(path))
    with args.out.open("x",encoding="utf-8",newline="\n") as output:
        json.dump(verdict,output,indent=2,allow_nan=False)
        output.write("\n")
    print(verdict["status"],verdict["commands"])
