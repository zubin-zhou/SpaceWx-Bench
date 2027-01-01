"""Test the learning interface against features and predictions built by the calendar replay."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "benchmark"))
from folds import COUNTS, FIELDS, TASKS, folds, predict, require
from train import fit


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def ready_data(cal, task):
    base = cal / "input-grid"
    if task == "dst-grid":
        d = cal / "dst-grid/inputs"
        feed = read(d/"features_warmup.csv") + read(d/"features.csv")
        keys = ["dst_nt","plasma_speed_kms","proton_density_cm3","bz_gsm_nt","field_mag_avg_nt"]
        def integer(value):
            return int(np.datetime64(value[:-1], "h").astype(int))
        raw = {}
        for r in feed:
            ready = integer(r["issue_utc"])
            require(integer(r["source_hour_utc"]) == ready - 2 and ready not in raw, "D2 source time")
            raw[ready] = [float(r[k] or "nan") for k in keys]
        return {r["issue_utc"]:np.array([raw[h] for h in range(integer(r["issue_utc"])-23,
                    integer(r["issue_utc"])+1)], dtype=np.float32) for r in read(d/"issues.csv")}
    if task == "wind-field-grid":
        source = read(base/"d1/features.csv")
        keys = ["field_mag_avg","plasma_speed","proton_density","bz_gsm"]
    else:
        mission = "solo" if task.startswith("psp") else "psp"
        source = read(base/"d3"/(mission+"-features.csv"))
        keys = ["vr"]
    return {r["issue_utc"]: np.array([[float(r[f"{k}_t_minus_{lag}"] or "nan") for k in keys]
                    for lag in range(25,1,-1)]) for r in source}


def verify(task, data, cal, result, ridge):
    ready = ready_data(cal,task)
    require(len(ready) == COUNTS[task], "Unexpected number of issue histories")
    schedule = read(ROOT/"benchmark/origins"/(task+".csv"))
    emitted = read(result/(task+".csv"))
    grid = cal/"input-grid"
    file = {"wind-field-grid": grid/"d1/filled.csv", "dst-grid":ridge,
            "psp-to-solo-grid":grid/"d3/solo-relaxed_ar_kms.csv",
            "solo-to-psp-grid":grid/"d3/psp-relaxed_ar_kms.csv"}[task]
    ref = read(file)
    require(len(ref)==len(emitted),"Reference count changed")
    delta = 0.
    for a, b in zip(ref,emitted):
        require(a["issue_utc"] == b["issue_utc"] and a["target_utc"] == b["target_utc"],
                "Prediction keys or abstentions changed")
        gap = abs(float(a["prediction"])-float(b["prediction"]))
        require(gap < 1.e-8, "Unmatched fitted forecast")
        delta = max(delta,gap)
    i = j = invalid = missing = 0
    folds_checked = []
    for tr, cases in folds(data,task):
        require(not any(x.flags.writeable for x in (tr.x,tr.y,tr.weight,tr.issue_utc)), "Training slice")
        if tr.fold == "transfer":
            unique = np.unique(tr.group)
            require(all(abs(tr.weight[tr.group == k].sum() - 1./len(unique)) < 1.e-12 for k in unique),
                    "Orbit weighting")
        else:
            require(abs(tr.weight-1./len(tr.y)).max() < 1.e-12, "Issue weighting")
        infer = fit(tr)
        seen = 0
        for x in cases:
            require(x.issue_utc == schedule[i]["issue_utc"] and x.target_utc == schedule[i]["target_utc"],
                    "Issue does not match the public calendar")
            expected = ready[x.issue_utc]
            require(x.x.shape == (24,len(FIELDS[task])) and not x.x.flags.writeable
                    and x.x.base.nbytes == x.x.nbytes, "Unexpected storage or shape")
            require(np.allclose(x.x, expected, equal_nan=True, atol=1.e-8, rtol=0.),
                    "Feature mask, lag or value changed")
            missing += int(np.isnan(x.x).sum())
            value = infer(x)
            if value is not None:
                require(j < len(emitted) and x.issue_utc == emitted[j]["issue_utc"]
                        and abs(value-float(emitted[j]["prediction"])) < 1.e-8, "Prediction changed")
                j += 1
            try:
                _ = x.x[24]
            except IndexError:
                invalid += 1
            i += 1
            seen += 1
        folds_checked.append(dict(fold=tr.fold, train=len(tr.y), test=seen))
    require(i == invalid == COUNTS[task] and j == len(ref), "Wrong eligibility or future access")
    return dict(folds=folds_checked, test_n=i, test_cells=i*24*len(FIELDS[task]), missing_cells=missing,
                issued=j, abstained=i-j, blocked_out_of_window=invalid,
                max_prediction_difference=delta, forecast_sha256=digest(result/(task+".csv")))


def negative_cases(directory):
    root = Path(directory)
    key = "wind-field-grid"
    checks = 0
    with TemporaryDirectory() as temp:
        d = Path(temp)
        for y in (True, np.inf, np.nan, "invalid", [1]):
            try:
                predict(root, key, lambda tr: lambda case: y, d/"invalid.csv")
            except ValueError as e:
                require("Expected a finite" in str(e), "Unexpected validation failure")
                checks += 1
            else:
                raise AssertionError("Invalid value accepted")
        bad = json.loads((root/"folds.json").read_bytes())
        (d/key).mkdir()
        (d/key/"2023.npz").write_bytes(b"invalid")
        (d/"folds.json").write_text(json.dumps(bad))
        try:
            next(folds(d, key))
        except ValueError as e:
            require("Changed fold" in str(e), "Wrong rejection")
            checks += 1
        bad["tasks"][key].reverse()
        (d/"folds.json").write_text(json.dumps(bad))
        try:
            next(folds(d,key))
        except ValueError as e:
            require("unordered" in str(e), "Wrong rejection")
            checks += 1
    require(checks == 7, "Did not reject all invalid outputs or damaged folds")
    return checks


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for flag in ("folds","calendar","ridge","predictions","out"):
        p.add_argument("--"+flag, type=Path, required=True)
    args = p.parse_args()
    checks = {t:verify(t,args.folds,args.calendar,args.predictions,args.ridge) for t in TASKS}
    bad = negative_cases(args.folds)
    record = dict(status="passed", tasks=checks, negative_tests=bad,
                  test_cells=sum(v["test_cells"] for v in checks.values()),
                  cases=sum(v["test_n"] for v in checks.values()),
                  issued=sum(v["issued"] for v in checks.values()))
    with args.out.open("x", encoding="utf8",newline="\n") as report:
        json.dump(record,report,indent=2,allow_nan=False)
        report.write("\n")
    print("Verified",record["cases"],"issues,",record["test_cells"],"cells and",record["issued"],"predictions.")
