"""Inspect D1-D7 and compare R1 (Kp), R2 (F10.7) and R3 (flare days) on shared outages. KP uses joint validation calibration."""
import argparse
import csv
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
EXP = ROOT / "experiments"
sys.path.insert(0, str(EXP / "certify"))


from replay_ids import REPLAYS

VIEWS = {("KP" if r.forecast == "D7" else r.forecast): key for key, r in REPLAYS.items()}


def matrix(out, numbered=False):
    from tasks import load, need, write
    from guarantees import solve

    need(not out.exists(), "choose a fresh output folder")
    ref = EXP / "unified/matrix/out/pairs.csv"
    with ref.open(encoding="utf8") as f:
        lookup = {
            (r["task"], r["period"], frozenset([r["a"], r["b"]])): r
            for r in csv.DictReader(f)
            if r["protocol"] == ("joint5" if r["task"] == "KP" else "original")
            and r["metric"] in ("H", "negMAE") and r["pct"] == "5" and r["runs"] == "2"
        }
    if numbered:
        with (EXP / "unified/stability/out/d5_pairs.csv").open(encoding="utf8") as f:
            for r in csv.DictReader(f):
                if r["variant"] == "entrant" and r["metric"] == "H":
                    lookup["D5", r["year"], frozenset([r["a"], r["b"]])] = r
    rows, windows = [], []
    for task, make in load.items():
        kwargs = {"joint": True} if task == "KP" else {}
        if numbered and task == "D5":
            kwargs["matched"] = True
        for t in make(**kwargs):
            pairs = solve(t)
            keep = set(t.names)
            for pair in pairs:
                a, b = pair["a"], pair["b"]
                r = lookup[task, t.period, frozenset([a, b])]
                lo, hi = int(r["low"]), int(r["high"])
                if a != r["a"]:
                    lo, hi = -hi, -lo
                need((lo, hi) == (pair["low"], pair["high"]), "published interval")
                if lo > 0:
                    keep.discard(b)
            if numbered:
                for r in pairs:
                    r.update(code=REPLAYS[VIEWS[task]].protocol, view=VIEWS[task], fit="matched-5" if task == "D5" else t.rule)
            rows.extend(pairs)
            windows.append(dict(task=task, period=t.period, pairs=len(pairs),
                                independent=sum(int(p["separate"] > 0) for p in pairs),
                                shared=sum(int(p["low"] > 0) for p in pairs),
                                retained=" ".join(sorted(keep))))
            if numbered:
                windows[-1].update(code=REPLAYS[VIEWS[task]].protocol, view=VIEWS[task], fit="matched-5" if task == "D5" else t.rule)
            print({"KP": "joint-5, 12h notice, continuous events, any timely hit",
                   "D5": "5% negative days", "D6": "negative MAE"}[task],
                  "5% files, at most two runs", windows[-1], flush=True)
    need(len(rows) == 48, "incomplete core roster")
    out.mkdir(parents=True)
    write(out / "summary.csv", windows)
    write(out / "pairs.csv", rows)


if __name__ == "__main__":
    if sys.argv[1:2] == ["validate"]:
        raise SystemExit(subprocess.call([sys.executable, "-B", EXP / "validation/validate.py", *sys.argv[2:]]))
    if sys.argv[1:2] in (["tables"], ["audit"], ["enter"]):
        raise SystemExit(subprocess.call([sys.executable, "-B", EXP / "value/workflow.py", *sys.argv[1:]]))
    if sys.argv[1:2] == ["fetch"]:
        raise SystemExit(subprocess.call([sys.executable, "-B", EXP / "development/fetch.py", *sys.argv[2:]]))
    if sys.argv[1:2] == ["inputs"]:
        raise SystemExit(subprocess.call([sys.executable, EXP / "development/input_plan.py", *sys.argv[2:]]))
    if sys.argv[1:2] == ["time"]:
        parser = argparse.ArgumentParser(description="Rebuild date sensitivity tables")
        parser.add_argument("--out", type=Path, required=True)
        args = parser.parse_args(sys.argv[2:])
        raise SystemExit(subprocess.call([sys.executable, EXP / "unified/time/run_all.py", args.out]))
    if sys.argv[1:] == ["catalog"]:
        subprocess.run([sys.executable, EXP / "resource/catalog.py"], check=True)
    elif sys.argv[1:2] == ["study"] and (EXP / "unified/scope/run_all.py").is_file():
        parser = argparse.ArgumentParser(description="Full cross-score study with Linux g++ or MSVC x64")
        parser.add_argument("mode")
        parser.add_argument("--out", required=True, type=Path)
        args = parser.parse_args()
        subprocess.run([sys.executable, EXP / "unified/scope/run_all.py", ROOT, args.out], check=True)
    elif sys.argv[1:2] in (["matrix"], ["core"], ["views"], ["all"]):
        parser = argparse.ArgumentParser(description="Recompute core pairs or demo all tasks")
        parser.add_argument("mode", choices=["all", "matrix", "core", "views"])
        parser.add_argument("--out", required=True, type=Path)
        args = parser.parse_args()
        if args.out.exists():
            parser.error("choose a fresh output folder")
        if args.mode in ("matrix", "core"):
            matrix(args.out, numbered=args.mode == "core")
        else:
            for task in (("R1", "R2", "R3") if args.mode == "views" else ("KP", "D5", "D6")):
                subprocess.run([sys.executable, __file__, "demo", task,
                                "--out", args.out / task], check=True)
    elif len(sys.argv) == 1 or sys.argv[1] in ("--help", "-h"):
        print(__doc__)
        print("python analysis/tools/benchmark.py validate --out checks   # replay R1 events, flare and D6 contrasts")
        print("python analysis/tools/benchmark.py tables --out paper-tables  # standard library only")
        print("python analysis/tools/benchmark.py audit --out review          # version controls, radio flux and tables")
        print("python analysis/tools/benchmark.py enter D7 --out models     # D1-D7, scalar tasks need --calendar")
        print("python analysis/tools/benchmark.py enter R2 --model my.py --out trial")
        print("python analysis/tools/benchmark.py inputs --json               # inspect D1-D3 editions")
        print("python analysis/tools/benchmark.py fetch --tasks D2 --out raw  # contacts data providers")
        print("python analysis/tools/benchmark.py catalog                 # D1-D7 schedules and R1-R3 links")
        print("python analysis/tools/benchmark.py core --out result       # R1–R3 with aligned R3 fits")
        if (EXP / "unified/scope/run_all.py").is_file():
            print("python analysis/tools/benchmark.py study --out study       # complete matrix, Linux g++ or MSVC x64")
        print("KP demo/compare use joint-5 by default. Add --per-lead for separate caps.")
        print("python analysis/tools/benchmark.py views --out trial      # demo + replay R1-R3")
        print("python analysis/tools/benchmark.py matrix --out core      # verify 48 core pairs")
        print("python analysis/tools/benchmark.py {demo,prepare,example,compare,replay} {R1,R2,R3,T1,T2,T3,KP,D5,D6} --help")
    else:
        from run import main
        main(joint=True)
