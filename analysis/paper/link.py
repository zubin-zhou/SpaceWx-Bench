"""One training pass, two official scorers, an auditable crosswalk. Offline OMNI."""
import argparse
import csv
from dataclasses import replace
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
WARN = ROOT / "analysis/warnings"
sys.path.insert(0, str(WARN))
import matched
from matched import bridge, require, read_csv


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, help="Trusted D7 adapter")
    parser.add_argument("--out", type=Path, required=True, help="New path outside the package")
    a = parser.parse_args()
    out = a.out.resolve()
    require(not out.exists() and ROOT not in out.parents, "Use a fresh output outside the kit")
    if a.model:
        spec = importlib.util.spec_from_file_location("user_predictor", a.model.resolve())
        adapter = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(adapter)
        grid = adapter.candidates("D7")
    else:
        grid = bridge.candidates([0, 1, 2])
    z, _, batch, options, panels, _ = matched.load(omni=True)
    split = bridge.Controlled("KP").split
    batch = replace(batch, columns=split.train.columns)
    out.mkdir(parents=True)
    meta = bridge.emit(out, split, grid, options, batch)
    calls = read_csv(out/"calls.csv")
    raw = {(x["issue_utc"], x["target_utc"]): float(x["prediction"]) for x in calls}
    require(len(raw) == len(calls) == 9664, "Incomplete D7 forecasts")
    values = bridge.read_options(out/"options.csv", options)
    pred = np.array([values[x["id"]] for x in options])
    data = []
    truth = {x["target_utc"]: int(x["gfz"]) for x in matched.read("KP", "verify")}
    for p in panels[1:]:
        r1 = matched.score_options(p, pred, z["fallback"])[:, 0]
        for pos, j in enumerate(p.ix):
            i = j - len(split.train) - len(split.val)
            issue, target = split.test.issue[i], split.test.target[i]
            lead = int(split.test.x[i, 2])
            proba = raw.pop((issue, target))
            loc = p.loc[pos, 0]
            if loc >= 0:
                require(abs(proba-r1[pos]) <= 1e-10,
                        "D7 and R1 disagree on the same input. Check batch-dependent predictions.")
            data.append(dict(issue=issue, target=target, lead=lead,
                             path="bulletin" if loc >= 0 else "fallback",
                             file=options[loc]["file"] if loc >= 0 else "", d7=proba, r1=r1[pos]))
    for (issue, target), v in raw.items():
        require((np.datetime64(target[:-1])-np.datetime64(issue[:-1])) == np.timedelta64(24, "h"),
                "Unexpected unpaired lead")
        data.append(dict(issue=issue, target=target, lead=24, path="unpaired", file="", d7=v, r1=""))
    with (out/"calls_by_path.csv").open("x", encoding="utf8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=list(data[0]))
        writer.writeheader()
        writer.writerows(data)
    def run(*args):
        subprocess.run([sys.executable, "-B", ROOT/"wxbench.py", *args], check=True)
    run("score", "D7", "--csv", out/"calls.csv", "--out", out/"forecast")
    run("matched", "--omni", "--csv", out/"options.csv", "--out", out/"warning", "--stress")
    service, = [x for x in read_csv(out/"warning/scores.csv") if x["year"]=="all" and x["model"]=="User"]
    def brier(rows, field):
        return float(np.mean([(r[field]-truth[r["target"]])**2 for r in rows]))
    full = [r for r in data if r["lead"]==24]
    paired = [r for r in data if r["path"]!="unpaired"]
    common = [r for r in paired if r["lead"]==24]
    fallback = [r for r in paired if r["path"]=="fallback"]
    require((len(full),len(common),len(paired),len(fallback))==(4840,4824,9648,630), "Wrong schedule")
    require(all(x["lead"]==48 for x in fallback), "Unexpected fallback")
    require(abs(brier(full,"d7")-float(read_csv(out/"forecast/primary.csv")[0]["score"]))<1e-10,
            "Unexpected D7 score")
    require(abs(brier(paired,"r1")-float(service["brier"]))<1e-10, "Unexpected R1 score")
    result = dict(feed="retrospective OMNI", adapter_sha256=matched.sha(a.model) if a.model else None, **meta,
                  d7_primary_24h=brier(full,"d7"), d7_paired_24h=brier(common,"d7"),
                  d7_paired_both=brier(paired,"d7"), r1_paired_both=brier(paired,"r1"),
                  paired_targets=len(common), unpaired=len(raw), matched=len(paired)-len(fallback),
                  fallbacks=len(fallback), hits=int(service["H"]), false_hours=int(service["F"]))
    (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    print("Brier | D7 24 h %.6f | paired 24 h %.6f | both %.6f | R1 %.6f" %
          (result["d7_primary_24h"], result["d7_paired_24h"],
           result["d7_paired_both"], result["r1_paired_both"]))
    print("One fit | OMNI | 4,840 at 24 h -> 4,824 paired targets | 9,018 matches + 630 fallbacks")
    print("User:", service["H"], "storms,", service["F"], "false hours. See", out/"summary.json")


if __name__=="__main__":
    main()
