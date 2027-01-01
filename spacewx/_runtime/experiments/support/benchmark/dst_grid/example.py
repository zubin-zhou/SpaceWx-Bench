"""Submit a three-hour moving mean using only the released lagged features and schedule."""
import argparse
import csv
from collections import deque
from datetime import datetime, timedelta
from math import isfinite
from pathlib import Path


def records(path):
    with path.open(encoding="utf-8",newline="") as f:
        yield from csv.DictReader(f, strict=True)


def forecasts(schedule, inputs, complete):
    planned = {r["issue_utc"]: r["target_utc"] for r in records(schedule)}
    window = deque(maxlen=24)
    flags = ("dst_nt_missing","plasma_speed_kms_missing","proton_density_cm3_missing",
             "bz_gsm_nt_missing","field_mag_avg_nt_missing")
    previous = None
    for name in ("features_warmup.csv","features.csv"):
        for row in records(inputs / name):
            issue = row["issue_utc"]
            t = datetime.strptime(issue,"%Y-%m-%dT%H:%M:%SZ")
            if (previous is not None and t != previous+timedelta(hours=1)) or (
                    t-timedelta(hours=2)).strftime("%Y-%m-%dT%H:%M:%SZ") != row["source_hour_utc"]:
                raise ValueError("Check feature order and replay cutoff")
            previous = t
            value = float(row["dst_nt"]) if row["dst_nt"] else float("nan")
            window.append((value, any(row[k] != "0" for k in flags)))
            if issue not in planned:
                continue
            target = planned.pop(issue)
            if len(window)!=24:
                raise ValueError("Missing warm-up input")
            if complete and any(flag for _,flag in window):
                continue
            prediction = sum(window[-i][0] for i in (1,2,3))/3
            if isfinite(prediction):
                yield issue,target,prediction
    if planned:
        raise ValueError("Missing scheduled feature hours")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--inputs",required=True,type=Path,help="Reconstructed inputs folder")
    cli.add_argument("--out",required=True,type=Path)
    cli.add_argument("--complete-only",action="store_true",help="Abstain on any gap in the 120 inputs")
    args = cli.parse_args()
    rows = list(forecasts(args.inputs/"issues.csv",args.inputs,args.complete_only))
    with args.out.open("x",encoding="utf-8",newline="") as f:
        w=csv.writer(f,lineterminator="\n")
        w.writerow(("issue_utc","target_utc","prediction"))
        w.writerows(rows)
    print(f"Issued {len(rows)} forecasts")
