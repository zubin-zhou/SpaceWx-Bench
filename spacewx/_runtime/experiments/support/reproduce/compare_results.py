"""Check calendars, coverage and numbers from a CPU run against the public tables.

No network unless --download is requested. No scientific Python dependency.
The SHA-256 index pins the Windows reference independently of its location.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path
import re


INDEX = Path(__file__).with_name("result-hashes.json")
FIELDS = set("""
cap change change_hi change_high change_lo change_low common_a common_b common_difference
common_gap common_high common_low common_rmse_a common_rmse_b complete_mse_mass constant_a
constant_b constant_contribution constant_gap constant_gap_hi constant_gap_lo constant_mse_hi
constant_mse_lo corr_next corr_previous corr_same d3_full_mse_lower d3_full_mse_upper delta
delta_persistence delta_ridge direct direct_a direct_b direct_gap direct_hi direct_lo expected
field filled first_tie_cap gap hi high inclusive intercept last_a last_b last_contribution
last_gap last_gap_hi last_gap_lo last_mse_hi last_mse_lo lo low lower lower95 lower_at_cap
lower_mse lower_slope mass_at_or_above max_draw_difference median_abs_next median_abs_previous
median_abs_same mse_contribution native observed_mse omit_high omit_low paired_a paired_b
paired_delta paired_hi paired_lo partial_mse_mass partial_share policy_delta policy_rmse_a
policy_rmse_b ridge rmse_a rmse_b service service_a service_b service_hi service_lo share
shift shift_hi shift_lo strict upper upper95 upper_at_cap upper_mse upper_slope weight
weighted_mse_delta regret_R regret_S regret_M margin full_margin smallest_two_margin
pair_12 pair_13 pair_14 pair_23 pair_24 pair_34
""".split())
MODEL_FIELDS = set("field filled strict ridge native inclusive prediction".split())
# These study entries are hashes of exact per-platform files. Validate each
# binding against its actual CSV, then compare every CSV field separately.
BOUND = {
    "/wind_control/files/a":"calendar/input-grid/d1/filled.csv",
    "/wind_control/files/b":"calendar/input-grid/d1/strict.csv",
    "/wind_models/files/a":"calendar/input-grid/d1/strict.csv",
    "/wind_models/files/b":"study/wind-field24.csv",
    "/dst_control/files/alternate":"dst-ridge/ridge.csv",
    "/dst_models/files/b":"dst-ridge/ridge.csv",
    "/dst_native-models/files/b":"dst-ridge/ridge.csv",
}


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def identities(extended, absolute=False, review=False, delivery=False, training=False, near_first=False):
    training = training or near_first
    delivery = delivery or training
    review = review or delivery
    absolute = absolute or review
    extended = extended or absolute
    index = json.loads(INDEX.read_bytes())
    require(len(index) == 46, "Unexpected core index")
    if extended:
        supplement = json.loads(INDEX.with_name("decision-hashes.json").read_bytes())
        require(len(supplement) == 6 and all(k.startswith("decision/") for k in supplement),
                "Unexpected quarterly index")
        index.update(supplement)
    if absolute:
        more = json.loads(INDEX.with_name("absolute-hashes.json").read_bytes())
        require(len(more) == 6 and all(k.startswith("absolute/") for k in more),
                "Unexpected MAE index")
        index.update(more)
    if review:
        supplement = json.loads(INDEX.with_name("review-hashes.json").read_bytes())
        require(len(supplement) == 5 and all(k.startswith("review/") for k in supplement),
                "Unexpected review index")
        index.update(supplement)
    if delivery:
        supplement = json.loads(INDEX.with_name("delivery-hashes.json").read_bytes())
        require(len(supplement) == 4 and all(k.startswith("delivery/") for k in supplement),
                "Unexpected delivery index")
        index.update(supplement)
    if training:
        supplement = json.loads(INDEX.with_name("training-hashes.json").read_bytes())
        required = {"training/"+k+".csv" for k in ("membership","forecasts","comparisons","cells",
                                                       "leaveout","scheduled")}
        require(set(supplement)==required,"Unexpected training index")
        index.update(supplement)
    if near_first:
        supplement = json.loads(INDEX.with_name("near-first-hashes.json").read_bytes())
        require(set(supplement) == {"near-first/pairs.csv", "near-first/summary.csv"},
                "Unexpected joint tolerance index")
        index.update(supplement)
    return index


def download(folder, revision, extended=False, keys=None, absolute=False, review=False, delivery=False, training=False, near_first=False):
    """Fetch the compact outputs only. Keep any previously verified reference files."""
    from concurrent.futures import ThreadPoolExecutor
    from time import sleep
    from urllib.request import Request,urlopen
    from urllib.error import URLError
    from http.client import IncompleteRead
    require(revision=="main" or re.fullmatch("[0-9a-f]{40}",revision),"Use a full commit ID")
    url = ("https://raw.githubusercontent.com/ZubinZhou/SpaceWx-Bench/"+revision+
           "/companions/time-transfer/outputs/")
    def get(item):
        key,h = item
        require(re.fullmatch("[a-z0-9-]+/(?:[a-z0-9-]+/)*[a-z0-9_-]+[.](csv|json)",key),"Path")
        name = folder/key
        if name.exists():
            require(digest(name)==h,"Unrecognized local copy: "+key)
            return
        for i in range(4):
            try:
                with urlopen(Request(url+key,headers={"User-Agent":"SpaceWx-Bench/results"}),
                             timeout=60) as f:
                    data = f.read(8_000_000)
                break
            except (URLError,TimeoutError,ConnectionError,IncompleteRead):
                if i==3:
                    raise
                sleep(2**i)
        require(hashlib.sha256(data).hexdigest()==h,"Unexpected reference: "+key)
        name.parent.mkdir(parents=True,exist_ok=True)
        with name.open("xb") as f:
            f.write(data)
    with ThreadPoolExecutor(max_workers=3) as pool:
        index = identities(extended, absolute, review, delivery, training, near_first)
        list(pool.map(get, index.items() if keys is None else [(k,index[k]) for k in keys]))


class Comparison:
    def __init__(self, key, run, references):
        self.key = key
        self.run, self.references = run, references
        self.bindings = {}
        self.n = self.changed = 0
        self.maximum = 0.
        self.model = key=='training/forecasts.csv' or key.endswith("-models.csv") or key in BOUND.values()
        self.tolerance = 1.e-8 if self.model else 1.e-7

    def number(self, a, b, location):
        diff = abs(float(a)-float(b))
        require(math.isfinite(diff) and diff < self.tolerance,
                f"Numeric drift in {self.key} {location}: {a} vs {b}")
        self.maximum = max(self.maximum, diff)
        self.changed += 1

    def table(self, observed, reference):
        with observed.open(encoding="utf8",newline="") as x, reference.open(encoding="utf8",newline="") as y:
            a, b = csv.reader(x,strict=True), csv.reader(y,strict=True)
            header = next(b)
            require(next(a,None)==header and len(set(header))==len(header), "Header: "+self.key)
            fields = MODEL_FIELDS if self.model else FIELDS
            if self.key.startswith("dst-ridge/"):
                fields = fields | {"a","b"}
            if self.key.startswith("decision/") and not self.model:
                # A selector label must match exactly even where a different
                # table uses the same column name for an RMSE.
                fields = {
                    "choices.csv": "common_t_mse common_r_mse service_t_mse service_r_mse own_t_mse own_r_mse control_delta",
                    "quarterly.csv": "delta_mse common_rmse service_rmse own_rmse always_t_rmse always_r_rmse oracle_rmse",
                    "annual.csv": "common service own always_t always_r oracle gap",
                    "summary.csv": ("common service own always_t always_r oracle gap lower upper two_year_lower "
                                    "two_year_upper omit_low omit_high complete_mass incomplete_mass common_regret "
                                    "service_regret own_regret always_t_regret always_r_regret"),
                }.get(Path(self.key).name,"").split()
            if self.key.startswith("absolute/"):
                # In validation.csv e.g. service_mae is a categorical choice.
                name = Path(self.key).name
                if name == "validation.csv":
                    fields = {f"{rule}_{model}_{loss}" for rule in ("common","service")
                              for model in ("r","t") for loss in ("mae","mse")}
                elif name in ("primary.csv", "transfer.csv"):
                    fields = set("rmse_gap common_gap service_a service_b gap lower upper restricted_lower restricted_upper".split())
                else:
                    fields = set(("common_mae service_mae fixed_t_mae fixed_r_mae gap lower upper "
                                  "two_year_lower two_year_upper omit_low omit_high").split())
            expectations = set()
            if self.key.startswith("review/"):
                fields = set(("width_before removed mse_width mae_width one_fraction five_fraction "
                              "removed_fraction pp_gained").split())
                # Only randomized controls have nonintegral expected counts.
                if "method" in header and Path(self.key).name!="minimum.csv":
                    expectations = set(("gained constant_after last_after naive_wrong_after "
                                        "naive_unscored_after joint_only").split())
                    if self.key=="review/mistakes.csv":
                        expectations.add("removed")
                        fields.discard("removed")
            if self.key.startswith("delivery/"):
                # Common and service denote labels in two files and numerical errors in the others.
                if self.key.endswith(("choices.csv","quarters.csv")):
                    fields = {k for k in header if k.endswith("_mse")}
                else:
                    fields = set(("coverage common service unchanged fixed_t fixed_r oracle gap "
                                  "vs_unchanged change minimum median maximum").split())
                    fields.update(k for k in header if k.endswith(("_hi","_lo")))
            if self.key.startswith("training/"):
                # "registered" denotes counts in the membership ledger, a prediction in the other file.
                fields = set({
                    "membership.csv": "",
                    "forecasts.csv": "registered expanded bracketed",
                    "comparisons.csv": ("old_a new_a train_delta train_low train_high old_b new_b old_gap old_low "
                                        "old_high new_gap new_low new_high change change_low change_high "
                                        "old_full_mse_low old_full_mse_high new_full_mse_low new_full_mse_high"),
                    "cells.csv": "weight old_a new_a mse_contribution",
                    "leaveout.csv": "train_delta old_gap new_gap change",
                    "scheduled.csv": ("measured_mse full_mse_lower full_mse_upper measured_mae "
                                      "full_mae_lower full_mae_upper"),
                }[Path(self.key).name].split())
            if self.key.startswith("near-first/"):
                if self.key.endswith("pairs.csv"):
                    fields = {"mse_cost", "mse_cost_upper", "best_upper", "rmse_lower",
                              "rmse_upper", "first_rmse", "alternative_rmse"}
                else:
                    fields = {k+"_"+v for k in ("mse_cost","rmse_lower","rmse_upper")
                              for v in ("min","median","max")}
            # 'low' and 'high' here are integer order statistics.
            if self.key.endswith("rotations.csv") or "winner" in self.key:
                fields = fields - {"low","high"}
            for i, expected in enumerate(b,2):
                row = next(a,None)
                require(row and len(row)==len(expected)==len(header),f"Dimension: {self.key} {i}")
                allowed = fields
                if expectations and expected[header.index("method")] in ("informative","uniform"):
                    allowed = fields | expectations
                for name,u,v in zip(header,row,expected):
                    self.n += 1
                    if u!=v:
                        require(name in allowed and u and v,
                                f"Key, missingness or count changed in {self.key} {i} {name}")
                        self.number(u,v,f"{i} {name}")
            require(next(a,None) is None,"Extra rows: "+self.key)
        return i-1

    def tree(self, a, b, path=""):
        require(type(a) is type(b),f"Type: {self.key} {path}")
        if isinstance(b,dict):
            require(a.keys()==b.keys(),f"Keys: {self.key} {path}")
            for key in b:
                self.tree(a[key],b[key],path+"/"+key)
        elif isinstance(b,list):
            require(len(a)==len(b),f"List: {self.key} {path}")
            for i,(x,y) in enumerate(zip(a,b)):
                self.tree(x,y,path+"/"+str(i))
        else:
            self.n += 1
            if self.key=="study/comparisons.json" and path in BOUND:
                name = BOUND[path]
                require(a==digest(self.run/name) and b==digest(self.references/name),
                        f"Unbound study prediction: {name}")
                self.bindings[path] = a!=b
            elif a!=b:
                require(isinstance(b,float) and not path.endswith("/tolerance"),
                        f"Decision or count: {self.key} {path}")
                self.number(a,b,path)


def compare(run, references, extended=False, absolute=False, review=False, delivery=False, training=False, near_first=False):
    index = identities(extended, absolute, review, delivery, training, near_first)
    require(set(BOUND.values())<=index.keys(),"Missing study predictions")
    files = {}
    for key,expected in index.items():
        x, y = run/key,references/key
        require(digest(y)==expected,"Unrecognized reference: "+key)
        delta = Comparison(key,run,references)
        raw = digest(x)
        if key.endswith("-calendar.csv"):
            require(raw==expected,"Schedule: "+key)
        if key.endswith(".csv"):
            n = delta.table(x,y)
        elif key.endswith(".json"):
            delta.tree(json.loads(x.read_bytes()),json.loads(y.read_bytes()))
            if key=="study/comparisons.json":
                require(delta.bindings.keys()==BOUND.keys(),"Incomplete study binding check")
            n = None
        else:
            raise ValueError("Unexpected table: "+key)
        files[key] = dict(rows=n,values=delta.n,identical_bytes=(raw==expected),
                          changed_bindings=sum(delta.bindings.values()),
                          changed_values=delta.changed,max_abs_difference=delta.maximum,
                          sha256=raw,reference=expected)
    return dict(status="passed",tables=len(files),csv_rows=sum(i["rows"] or 0 for i in files.values()),
                values=sum(i["values"] for i in files.values()),
                identical_bytes=sum(i["identical_bytes"] for i in files.values()),
                changed_bindings=sum(i["changed_bindings"] for i in files.values()),
                changed_values=sum(i["changed_values"] for i in files.values()),
                maximum_difference=max(i["max_abs_difference"] for i in files.values()),files=files)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True)
    p.add_argument("--reference",type=Path,required=True,help="Extracted time-transfer/outputs directory")
    p.add_argument("--download",action="store_true",help="Fetch missing Windows reference tables")
    p.add_argument("--revision",default="main",help="Optional main commit with --download")
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--extended",action="store_true",help="Also verify the six quarterly decision tables")
    p.add_argument("--absolute",action="store_true",help="Verify 58 tables including the decision and MAE results")
    p.add_argument("--review",action="store_true",help="Verify 63 tables including review priorities")
    p.add_argument("--delivery",action="store_true",help="Verify all 67 tables including controlled outages")
    p.add_argument("--training",action="store_true",help="Verify 73 tables including training support")
    p.add_argument("--near-first",action="store_true",help="Verify all 75 tables including joint error tolerances")
    args = p.parse_args()
    if args.download:
        download(args.reference,args.revision,args.extended,absolute=args.absolute,review=args.review,
                 delivery=args.delivery,training=args.training,near_first=args.near_first)
    report = compare(args.run,args.reference,args.extended,absolute=args.absolute,review=args.review,
                 delivery=args.delivery,training=args.training,near_first=args.near_first)
    with args.out.open("x",encoding="utf8",newline="\n") as f:
        json.dump(report,f,indent=2,allow_nan=False)
        f.write("\n")
    print({k:v for k,v in report.items() if k!="files"})
