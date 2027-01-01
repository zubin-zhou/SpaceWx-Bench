"""One entry point for the four SpaceWx-Bench calendar evaluations."""
import argparse
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark" / "issue_grid"))
from numeric_identity import match


# Dataset ID, lead, unit, registered v1.1.0 roster, registered input gate,
# expanded method, strict method, primary fallback, A and B submission paths.
TASKS = {
    "wind-field-grid": ("D1", 72, "nT", 491, 500, "filled Ridge96", "strict Ridge96",
                        "persistence", "d1/filled.csv", "d1/strict.csv"),
    "dst-grid": ("D2", 24, "nT", 8055, 8055, "native tree", "strict tree",
                 "persistence", "examples/native_tree.csv", "examples/strict_tree.csv"),
    "psp-to-solo-grid": ("D3", 24, "km/s", 443, 443, "relaxed AR", "strict AR",
                         "fixed-400", "d3/solo-relaxed_ar_kms.csv", "d3/solo-ar_kms.csv"),
    "solo-to-psp-grid": ("D3", 24, "km/s", 268, 268, "relaxed AR", "strict AR",
                         "fixed-400", "d3/psp-relaxed_ar_kms.csv", "d3/psp-ar_kms.csv"),
}
# Only the study comparison is pinned to these prediction bytes.
FORECASTS = {
    "d1/filled.csv": "eddfc11a12e982223e0a9ba93eb44516a968c25db83d4e0e01838e6d601c13b0",
    "d1/strict.csv": "a9968ebc67042f32b17f3879f156023733aa5441267c6384f62b851cb18e956a",
    "examples/native_tree.csv": "de059266e3b0a25b0ce086c87f589a470226bfe6d049af823288fd38e7b2d385",
    "examples/strict_tree.csv": "7e55710a62384abb4b03f1140940e74a3e3d1d75787eb9cd126bbe794937ec6a",
    "d3/solo-relaxed_ar_kms.csv": "d0b0d4c2f71f4e073acae9a7b195bfea088c102e8e01abbc4ac74fb3daf9c176",
    "d3/solo-ar_kms.csv": "9e11da91bbc65703f56d72f3292e6bcc03085440cfef8b961203f98db71d0f5b",
    "d3/psp-relaxed_ar_kms.csv": "2f2121e170035e4a2f665442663b4e4a4d7af55a2478f99969b65d29f85a8870",
    "d3/psp-ar_kms.csv": "097ae482f104cecb44aaa7eca972bf56f1d69bd76e0be74f2f058bbac8f12ccf",
}


def execute(script, *arguments):
    env = dict(os.environ, LOKY_MAX_CPU_COUNT="1", OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1")
    subprocess.run([sys.executable, "-B", script, *arguments], env=env, check=True)


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(obj, stream, indent=2, allow_nan=False)
        stream.write("\n")


def normalize(task, data, fallback, a_model, b_model):
    dataset, lead, unit, old, gate = TASKS[task][:5]
    if task == "dst-grid":
        body = data["strata"]["calendar"]
        n, v = body["eligible"], body["truth_known"]
        a, b = body["a"], body["b"]
        av, bv = a["issued_verified"], b["issued_verified"]
        common, policy = body["paired"], body["policy"]
        ma, mb = common["rmse_nt"] or [None, None]
        pa, pb = policy["rmse_nt"]
        delta = policy["delta_nt"]
        interval = policy["interval"]["delta_ci95_nt"]
    else:
        n, v = data["eligible"], data["known_truth"]
        a, b = data["submissions"]["a"], data["submissions"]["b"]
        av, bv = a["issued_with_known_truth"], b["issued_with_known_truth"]
        common = data["paired_forecast_scores"]
        policy = data["paired_fallback_policy_scores_on_known_truth"]
        ma, mb = common["a_rmse"], common["b_rmse"]
        pa, pb = policy["a_rmse"], policy["b_rmse"]
        delta, interval = policy["a_minus_b_rmse"], policy["a_minus_b_rmse_ci95"]
    bounds = data.get("d3_missing_truth_sensitivity", {}).get("fallback_policies_on_full_eligible_roster", {})
    lo, hi = bounds.get("a_minus_b_mse_bounds_km2_s2", [None, None])
    if policy["n"] != v or common["n"] > min(av, bv):
        raise ValueError("Inconsistent scoring support")
    return dict(task=task, dataset=dataset, lead_hours=lead, unit=unit,
                weighting="orbit" if dataset == "D3" else "issue", eligible=n, verified=v, unknown=n-v,
                original_roster=old, original_gate_eligible=gate, a=a_model, b=b_model,
                issued_a=a["issued"], issued_b=b["issued"], verified_a=av, verified_b=bv,
                common_verified=common["n"], common_rmse_a=ma, common_rmse_b=mb,
                fallback=fallback, fallback_verified_a=v-av, fallback_verified_b=v-bv,
                policy_rmse_a=pa, policy_rmse_b=pb, policy_delta=delta,
                lower95=interval[0], upper95=interval[1],
                unverified_with_different_predictions=data.get("unverified_with_different_policy_forecasts", 0),
                d3_full_mse_lower=lo, d3_full_mse_upper=hi, d3_ranking=bounds.get("ranking_under_qc"))


def evaluate(root, task, folder, out, a, b=None, fallback=None, partial=False, study=False):
    default = TASKS[task][7]
    fallback = fallback or default
    if fallback != default and (task, fallback) != ("wind-field-grid", "field-ridge"):
        raise ValueError(f"Invalid fallback for {task}")
    if out.exists():
        raise FileExistsError(out)
    command = "compare.py" if b else "score.py"
    params = (["--a", a, "--b", b, "--fallback", fallback] if b else
              ["--csv", a] + (["--partial"] if partial else []))
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        result = Path(tmp)/"native.json"
        execute(root/"benchmark"/command, "--task", task, "--run", folder, "--out", result, *params)
        report = json.loads(result.read_bytes())
    left, right = TASKS[task][5:7] if study else ("submission A", "submission B" if b else TASKS[task][6])
    summary = normalize(task, report, fallback, left, right)
    report["calendar_summary"] = summary
    save(out, report)
    return summary


def summarize(root, inputs, dst, output, dataset=None):
    comparisons = output/"comparisons"
    comparisons.mkdir(parents=True, exist_ok=False)
    rows = []
    for task, spec in TASKS.items():
        if dataset and spec[0] != dataset:
            continue
        directory = dst if task == "dst-grid" else inputs
        a, b = spec[-2:]
        for name in (a, b):
            if not match((directory/name).read_bytes(), FORECASTS[name]):
                raise ValueError(f"Study forecast changed: {name}")
        for fallback in ([spec[7], "field-ridge"] if task == "wind-field-grid" else [spec[7]]):
            dest = comparisons/(task+"-"+fallback+".json")
            row = evaluate(root, task, directory, dest, directory/a, directory/b, fallback, study=True)
            row["analysis"] = "primary" if fallback == spec[7] else "sensitivity"
            row["report"] = dest.relative_to(output).as_posix()
            rows.append(row)
    with (output/"summary.csv").open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    save(output/"summary.json", {
        "version": "calendar-v1",
        **({"dataset": dataset} if dataset else {}),
        "contrast": "Policy RMSE A minus B on observed targets. Negative favors A.",
        "sampling": "Pointwise paired 95% intervals within task. Never pool these rows.",
        "bounds": "D3 only, full-calendar MSE difference in (km/s)^2 assuming 125 to 1000 km/s.",
        "rows": rows,
    })
    print(output/"summary.csv")


def replay(args):
    root, run, dataset = args.root, args.run, args.dataset
    for name, valid in (("wind", {"D1"}), ("spacecraft", {"D3"}), ("omni", {"D2"}),
                        ("kit", {"D1","D2"}), ("cache", {"D1","D3"})):
        if dataset and dataset not in valid and getattr(args, name):
            raise ValueError(f"--{name} is unrelated to {dataset}")
    run.mkdir(parents=True, exist_ok=False)
    cache = args.cache or (run/"observations" if dataset else Path(".replay/observations"))
    kit = json.loads((root/"reproduce/ARTIFACTS.json").read_bytes())["core"]["file"]
    if dataset != "D3":
        with TemporaryDirectory(dir=run) as tmp:
            source = args.kit
            if dataset and not source:
                from public_materials import prepare
                pins = Path(tmp)/"pins"
                prepare(pins, subset={"release.zip"})
                source = pins/"release.zip"
            execute(root/"reproduce/fetch_release.py", "core", "--directory", run/"artifacts",
                    *(["--extract", run/"kit"] if dataset != "D1" else []),
                    *(["--source", source] if source else []))
    selected = ["--dataset", dataset] if dataset else []
    extra = ["--cache", cache]
    for name in ("wind", "spacecraft"):
        if path := getattr(args, name):
            extra.extend(["--"+name, path])
    if dataset == "D3" and not args.spacecraft:
        from public_materials import primary_vectors
        primary_vectors(cache)
    if dataset != "D2":
        execute(root/"benchmark/issue_grid/replay.py",
                *(["--kit", run/"artifacts"/kit] if dataset != "D3" else []),
                "--run", run/"input-grid", "--python-d1", args.python_d1, *selected, *extra)
    if dataset in (None, "D2"):
        execute(root/"benchmark/dst_grid/replay.py", "--kit", run/"kit", "--run", run/"dst-grid",
                *(["--omni", args.omni] if args.omni else []))
    summarize(root, run/"input-grid", run/"dst-grid", run, dataset)
    if args.example:
        execute(root/"reproduce/prepare_folds.py", "--calendar", run, "--out", run/"folds",
                *selected, *extra)
        scores = {}
        for task, spec in TASKS.items():
            if dataset and spec[0] != dataset:
                continue
            execute(root/"examples/fit/train.py", "--folds", run/"folds", "--task", task,
                    "--out", run/"fitted")
            folder = run / ("dst-grid" if task == "dst-grid" else "input-grid")
            scores[task] = evaluate(root, task, folder, run/"fitted/scores"/(task+".json"),
                                    run/"fitted"/(task+".csv"), partial=spec[0]=="D3")
        save(run/"example.json", scores)
        print("Example scores against the strict baselines:", run/"example.json")


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1],
                     help="Source checkout if this script is run separately")
    commands = cli.add_subparsers(dest="command", required=True)
    start = commands.add_parser("replay", help="Rebuild one or all datasets and write study scores")
    start.add_argument("--run", type=Path, required=True)
    start.add_argument("--dataset", choices=("D1","D2","D3"), help="Reconstruct just one dataset")
    start.add_argument("--example", action="store_true", help="Also build training folds, fit and score a model")
    start.add_argument("--python-d1", type=Path, default=Path(sys.executable),
                       help="Optional separate Wind interpreter. Defaults to the current Python 3.11.")
    start.add_argument("--kit", type=Path, help="Existing v1.1.0 core ZIP")
    start.add_argument("--wind", type=Path, help="Exact Wind files")
    start.add_argument("--spacecraft", type=Path, help="COHOWeb and Horizons data with receipts")
    start.add_argument("--omni", type=Path, help="16 exact OMNI2 annual files")
    start.add_argument("--cache", type=Path, help="Wind and spacecraft download cache")
    table = commands.add_parser("summary", help="Recompute the five frozen comparisons in a new folder")
    table.add_argument("--run", type=Path)
    table.add_argument("--input-grid", type=Path)
    table.add_argument("--dst-grid", type=Path)
    table.add_argument("--out", type=Path, required=True)
    board = commands.add_parser("winners",help="Which entries can finish first on the full calendar?")
    board.add_argument("--task",choices=TASKS,required=True)
    board.add_argument("--run",type=Path,required=True)
    board.add_argument("--entry",nargs=2,metavar=("NAME","CSV"),action="append",required=True)
    board.add_argument("--alternate",type=Path,help="Complete CSV as the second fallback")
    board.add_argument("--wind-cap",type=float,help="D1 sensitivity cap in nT for missing targets")
    board.add_argument("--near-first",action="store_true",
                       help="Bound the smallest common error tolerance for both first places")
    board.add_argument("--review-decision",action="store_true",
                       help="Find single readings that could guarantee winners under both fallbacks")
    board.add_argument("--review-hours",type=int,metavar="K",
                       help="Suggest K missing targets to reduce marginal MSE and MAE gap widths")
    board.add_argument("--out",type=Path,required=True)
    for name in ("score", "compare", "policies", "absolute"):
        action = commands.add_parser(name)
        action.add_argument("--task", choices=TASKS, required=True)
        action.add_argument("--run", type=Path, required=True)
        action.add_argument("--out", type=Path, required=True)
        if name == "score":
            action.add_argument("--csv", type=Path, required=True)
            action.add_argument("--partial", action="store_true")
        else:
            action.add_argument("--a", type=Path, required=True)
            action.add_argument("--b", type=Path, required=True)
            if name in ("policies", "absolute"):
                action.add_argument("--alternate", type=Path, help="Optional complete fallback CSV")
            else:
                action.add_argument("--fallback", choices=("persistence", "field-ridge", "fixed-400"))
    args = cli.parse_args()
    try:
        if args.command == "replay":
            replay(args)
        elif args.command == "winners":
            execute(args.root/"experiments/coverage-robustness/winners.py",
                    "--task",args.task,"--run",args.run,"--out",args.out,
                    *(v for pair in args.entry for v in ("--entry",*pair)),
                    *(["--alternate",args.alternate] if args.alternate else []),
                    *(["--wind-cap",str(args.wind_cap)] if args.wind_cap is not None else []),
                    *(["--near-first"] if args.near_first else []),
                    *(["--review-decision"] if args.review_decision else []),
                    *(["--review-hours",str(args.review_hours)] if args.review_hours is not None else []))
        elif args.command in ("policies", "absolute"):
            script = ("experiments/coverage-robustness/evaluate.py" if args.command == "policies"
                      else "experiments/absolute-loss/paired.py")
            execute(args.root/script,
                    "--task",args.task,"--run",args.run,"--out",args.out,"--a",args.a,"--b",args.b,
                    *(["--alternate",args.alternate] if args.alternate else []))
        elif args.command == "summary":
            if args.run and not (args.input_grid or args.dst_grid):
                inputs, dst = args.run/"input-grid", args.run/"dst-grid"
            elif not args.run and args.input_grid and args.dst_grid:
                inputs, dst = args.input_grid, args.dst_grid
            else:
                cli.error("Choose either --run or both --input-grid and --dst-grid")
            args.out.mkdir(parents=True, exist_ok=False)
            summarize(args.root, inputs, dst, args.out)
        else:
            folder = args.run/("dst-grid" if args.task == "dst-grid" else "input-grid")
            if args.command == "score":
                evaluate(args.root, args.task, folder, args.out, args.csv, partial=args.partial)
            else:
                evaluate(args.root, args.task, folder, args.out, args.a, args.b, args.fallback)
    except (OSError, ValueError, subprocess.CalledProcessError) as problem:
        cli.error(str(problem))


if __name__ == "__main__":
    main()
