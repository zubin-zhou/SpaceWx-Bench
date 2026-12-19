"""Check published numbers, rebuild paired tests, or reconstruct storm warnings."""
import argparse
import csv
import math
import os
from pathlib import Path
import statistics
import subprocess
import sys

HERE = Path(__file__).resolve().parent
POLICY = HERE / "policy" / "results"
PRIMARY = HERE / "primary" / "results"

def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def run(script, *args):
    subprocess.run([sys.executable, "-B", str(script), *map(str, args)], check=True)

def require(test, message):
    if not test:
        raise ValueError(message)

def check():
    for name in ("primary", "policy"):
        run(HERE / name / "verify.py")
    gains, lost, common, bulletin = 0, 0, 0, 0
    for r in rows(POLICY / "r1_event_sets.csv"):
        if r["scenario"] != "available":
            continue
        n = int(r["events"])
        a, b = int(r["Always_cal"]), int(r["Combined"])
        gains += n * (b > a)
        lost += n * (a > b)
        common += n * a * b
        bulletin += n * (b > a) * int(r["Bulletin"])
    require((gains, lost, common, bulletin) == (16, 19, 5, 15), "Storm overlap")
    print(f"Combined vs Always Native: +{gains}, -{lost}, {common} shared. Bulletin also hits {bulletin} gains.")
    for year in ("2025", "2026"):
        services = {r["model"]: int(r["hits"])*48 - int(r["false_hours"])
                    for r in rows(POLICY / "r1_scores.csv")
                    if r["scenario"] == "available" and r["year"] == year}
        ref = {r["metric"]: int(r["intact"]) for r in rows(PRIMARY / "gap_services.csv")
               if (r["task"], r["fit"], r["service"], r["year"]) == ("R1", "pooled", "linear", year)
               and r["metric"] in ("H", "F", "U")}
        require(ref["U"] == ref["H"]*48 - ref["F"], "Linear utility")
        vals = [services[k] for k in ("Always_cal", "Bulletin", "Combined")] + [ref["U"]]
        require(vals == {"2025": [225,276,288,318], "2026": [-147,-33,-36,84]}[year], "Utility")
        print(year, "U48 (h), no alert / Always Native / Bulletin / Combined / Linear:", 0, *vals)
    order = {(r["year"],r["window"]):r for r in rows(PRIMARY / "d2_windows.csv")}
    for year in ("all","2023","2024","2025"):
        old, new = (order[year, key] for key in ("delayed18","recent18"))
        g = float(old["ridge"]) - float(new["ridge"])
        m = float(old["ridge"]) - float(old["tree"])
        require(round(g-m,4) == {"all":.3779,"2023":.5412,"2024":-.1245,"2025":.9334}[year], "D2 contrast")
        print(f"D2 {year} RMSE reductions (nT), newer inputs {g:.3f}, tree {m:.3f}")
    main, = [r for r in rows(PRIMARY / "primary.csv") if r["task"] == "D6"]
    delta = rows(PRIMARY / "d6_change.csv")
    require(sorted(int(r["panel"]) for r in delta) == [21,45,69] and
            all(r["model"]=="delta" and int(r["verified"])==1004 for r in delta), "D6 leads")
    change = statistics.mean(float(r["loss"]) for r in delta)
    gaps = [v-float(main["ridge"]) for v in [float(main["LightGBM"]), change]]
    require([round(x,3) for x in gaps] == [13.495,1.185], "D6 change")
    print(f"D6 tree minus ridge MAE (sfu), level {gaps[0]:.3f}, change {gaps[1]:.3f}")

def warnings(out):
    root = HERE.parent
    runner = root / "experiments/forecast-audit/run.py"
    require(runner.is_file(), "Use the full checkout for warnings. The starter supports check and intervals.")
    out = out.resolve()
    require(not out.exists() and root not in out.parents, "Choose a new --out directory outside the checkout")
    run(runner, "R1", "--out", out / "base")
    target = out / "paired"
    run(HERE / "policy/native_control.py", "--repo", root, "--base", out / "base", "--out", target)
    for name in ("r1_scores", "r1_changes", "r1_event_sets", "r1_availability"):
        expected, actual = [rows(p / (name+".csv")) for p in (POLICY, target)]
        require(len(actual)==len(expected), name)
        for i, (x,y) in enumerate(zip(expected,actual),2):
            require(x.keys()==y.keys(),name)
            for k,v in x.items():
                if y[k]!=v:
                    require(math.isclose(float(y[k]),float(v),abs_tol=1e-8,rel_tol=0),f"{name} row {i} {k}")
    print("Table 5 and paired event counts verified. Read", target / "r1_scores.csv")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", nargs="?", choices=("check","intervals","warnings","matched"), default="check")
    p.add_argument("--out", type=Path, help="New directory outside the checkout for warnings")
    a = p.parse_args()
    if not __debug__ or (a.action=="warnings") != (a.out is not None):
        p.error("Use normal Python. Supply --out only for warnings, where it is required.")
    if a.action == "intervals":
        run(HERE / "primary/intervals.py")
    elif a.action == "matched":
        run(HERE / "matched/verify.py")
    elif a.action == "warnings":
        warnings(a.out)
    else:
        check()

if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        sys.exit(str(e))
