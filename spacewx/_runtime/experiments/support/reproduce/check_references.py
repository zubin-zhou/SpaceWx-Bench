"""Compare the new CPU run to published Windows outputs, including every Ridge row."""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import sys
import time
from urllib.request import Request,urlopen
from urllib.error import URLError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"benchmark/issue_grid"))
from numeric_identity import match

REFERENCE = "3f9e9fd0326383b8248ee7439e814cca9dd137f7"
URL = f"https://raw.githubusercontent.com/ZubinZhou/SpaceWx-Bench/{REFERENCE}/companions/"
REFS = {
    "calendar/summary.csv":("unified-calendar/summary.csv","b6ec92654b9e94bccafe3830182ec643e257b2072911760951b474793942ac90"),
    "study/summary.csv":("coverage-robustness/study/summary.csv","36c04031872d4f7f12a4d2ad36c393b03e987584cac389dd6cd6e1475750ebb6"),
    "median-scores/summary.csv":("coverage-robustness/external-example/summary.csv","3a25c69136aebab5aa7aaa779a8a6b9d5cd09af3f343356d3f1e54b08c0378de"),
}
MEDIANS = {
    "wind-field-grid":"1edea57adfa3076e8cf9efcfca8fcd1a219c131291f01c328d4833bce137ff0c",
    "dst-grid":"fb05a59b138d46823719bbf2888110627569d2ce9374f757e36fc9a338d9c8d0",
    "psp-to-solo-grid":"4b213e859aab327371e9b3fb745591520469a58e7debdc033f81e8a67f014a43",
    "solo-to-psp-grid":"daa249c8ed8d6e4e276945081a954b9d865b710bfd666accb4ec6c564f39e39c"
}
NUMERIC = set(("common_rmse_a common_rmse_b policy_rmse_a policy_rmse_b policy_delta lower95 upper95 "
               "d3_full_mse_lower d3_full_mse_upper common_difference common_low common_high rmse_a "
               "rmse_b delta low high change change_low change_high lower_mse upper_mse prediction").split())


def require(ok,note):
    if not ok:
        raise ValueError(note)


def sha(b):
    return hashlib.sha256(b).hexdigest()


def inputs():
    result = REFS.copy()
    book = json.loads((ROOT/"benchmark/issue_grid/numerical-lock.json").read_bytes())
    for digest,doc in book.items():
        if doc.get("forecast_columns")!=["prediction"]:
            continue
        task,filename = doc["reference"].split("/")
        if task=="D1":
            local,public = "calendar/input-grid/d1/","input-selection/d1/"
        else:
            local,public = "dst-ridge/","coverage-robustness/d2/"
        result[local+filename]=(public+filename,digest)
    return result


def reference(root,path,expected,offline):
    file = root/path
    if not file.exists():
        require(not offline,"Missing reference "+path)
        for i in range(3):
            try:
                with urlopen(Request(URL+path,headers={"User-Agent":"SpaceWx-Bench/check"}),
                             timeout=60) as f:
                    require(f.status==200,"Cannot read "+path)
                    b = f.read(3_000_000)
                break
            except (URLError,TimeoutError,ConnectionError):
                if i==2:
                    raise
                time.sleep(2**i)
        require(sha(b)==expected,"Published reference digest "+path)
        file.parent.mkdir(parents=True,exist_ok=True)
        with file.open("xb") as f:
            f.write(b)
    require(sha(file.read_bytes())==expected,"Wrong reference "+path)
    return file


def read(file):
    with file.open(encoding="utf8",newline="") as s:
        return list(csv.reader(s,strict=True))


def compare(actual,ref,expected):
    x,y = read(actual),read(ref)
    require(len(x)==len(y) and x[0]==y[0],"Reference dimensions")
    changed = 0
    columns = {}
    maximum = 0.
    pred = x[0]==["issue_utc","target_utc","prediction"]
    tol = 1.e-8 if pred else 1.e-7
    for a,b in zip(x[1:],y[1:]):
        require(len(a)==len(b)==len(x[0]),"Column count")
        for col,s,t in zip(x[0],a,b):
            if s==t:
                continue
            require(col in NUMERIC and s and t,"Non-numeric, key or mask drift: "+col)
            diff = abs(float(s)-float(t))
            require(math.isfinite(diff) and diff<tol,"Score drift: "+col)
            maximum = max(maximum,diff)
            columns[col] = columns.get(col,0)+1
            changed += 1
    raw = actual.read_bytes()
    kind = match(raw,expected) if pred else ("exact" if sha(raw)==expected else "numeric")
    require(kind,"Projection mismatch")
    return dict(rows=len(x)-1,verification=kind,changed_fields=changed,
                fields=columns,max_abs_difference=maximum,source_sha256=expected,
                replay_sha256=sha(raw))


def check(run,refs,offline):
    reports = {}
    for rel,(name,expected) in inputs().items():
        src = reference(refs,name,expected,offline)
        reports[rel] = compare(run/rel,src,expected)
    for task,expected in MEDIANS.items():
        require(sha((run/"median"/(task+".csv")).read_bytes())==expected,"Median example changed")
    require(len(reports)==7,"Missing numerical references")
    return dict(status="passed",reference=REFERENCE,windows_tables=reports,median_digests=MEDIANS)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--references",type=Path,required=True,help="Root for published reference CSVs")
    p.add_argument("--offline",action="store_true")
    p.add_argument("--out",type=Path,required=True)
    args = p.parse_args()
    result = check(args.run,args.references,args.offline)
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")
    print("Verified all 7 reference tables and 4 median submissions.")
