"""Check the unified calendar report against reconstruction ledgers and original task studies."""
import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import fsum, isclose, sqrt
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory


PANELS = {
    "wind-field-grid": ("d1", 692, 671, 500, 491, 491, "filled.csv", "strict.csv"),
    "dst-grid": ("d2", 8760, 8760, 8055, 8055, 8055, "native_tree.csv", "strict_tree.csv"),
    "psp-to-solo-grid": ("solo", 522, 419, 443, 443, 381, "solo-relaxed_ar_kms.csv", "solo-ar_kms.csv"),
    "solo-to-psp-grid": ("psp", 818, 349, 268, 268, 224, "psp-relaxed_ar_kms.csv", "psp-ar_kms.csv"),
}


def check(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def table(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def mean(series):
    return fsum(series) / len(series)


def weighted(rows, loss):
    # A single group gives issue weighting for D1 and D2.
    groups = defaultdict(list)
    for row in rows:
        groups[row.get("orbit", "all")].append(loss(row))
    return mean([mean(group) for group in groups.values()])


def points(run, target, fallback):
    inputs, dst = run/"input-grid", run/"dst-grid"
    if target == "d1":
        rows = table(inputs/"d1/ledger.csv")
        left, right, y = "filled_nt", "strict_nt", "truth_nt"
        alt = "strong_nt" if fallback == "field-ridge" else "persistence_nt"
        ref = read(inputs/"d1/scores.json")["strata"]["calendar"]["filled_minus_policy"]
        interval = ref["strict_strong" if fallback == "field-ridge" else "strict_persistence"]["ci95"]
    elif target == "d2":
        rows = table(dst/"inputs/grid.csv")
        forecast = {r["issue_utc"]: r for r in table(dst/"baselines/grid.csv")}
        for r in rows:
            r.update(forecast[r["issue_utc"]])
        left, right, y, alt = "native_tree", "strict_tree", "truth_nt", "latest_dst"
        ref = read(dst/"study.json")["grid"]["native_tree_vs_strict_tree"]["strata"]["calendar"]
        interval = ref["policy"]["interval"]["delta_ci95_nt"]
    else:
        rows = [r for r in table(inputs/"d3/ledger.csv") if r["in_domain"] == "1" and r["mission"] == target]
        left, right, y, alt = "relaxed_ar_kms", "ar_kms", "truth_kms", None
        ref = read(inputs/"d3/scores.json")["directions"][target]["relaxed_minus_strict"]["calendar"]
        interval = ref["observed"]["ci95"]

    def prediction(row, name):
        return float(row[name] or (row[alt] if alt else 400.))

    def rmse(scope, name):
        return sqrt(weighted(scope, lambda r: (prediction(r, name)-float(r[y]))**2))

    measured = [r for r in rows if r[y]]
    common = [r for r in measured if r[left] and r[right]]
    policy_a, policy_b = rmse(measured, left), rmse(measured, right)
    unknown_diff = sum(not r[y] and prediction(r, left) != prediction(r, right) for r in rows)
    stats = dict(eligible=len(rows), verified=len(measured), unknown=len(rows)-len(measured),
                 common_verified=len(common), common_rmse_a=rmse(common, left), common_rmse_b=rmse(common, right),
                 policy_rmse_a=policy_a, policy_rmse_b=policy_b, policy_delta=policy_a-policy_b,
                 lower95=interval[0], upper95=interval[1], unverified_with_different_predictions=unknown_diff)
    for label, key in (("a", left), ("b", right)):
        stats["issued_"+label] = sum(bool(r[key]) for r in rows)
        stats["verified_"+label] = sum(bool(r[key]) for r in measured)
        stats["fallback_verified_"+label] = sum(not r[key] for r in measured)
    if target in ("solo", "psp"):
        def endpoint(row, reducer):
            a, b = prediction(row, left), prediction(row, right)
            possible = [float(row[y])] if row[y] else [125., 1000.]
            return reducer((a-t)**2-(b-t)**2 for t in possible)
        lo, hi = (weighted(rows, lambda r: endpoint(r, reducer)) for reducer in (min, max))
        stats.update(d3_full_mse_lower=lo, d3_full_mse_upper=hi)
    return stats


def verify(run, root, tmp, dataset=None):
    from dataset_catalog import inspect
    inspect(dataset,calendar=run,root=root)
    summary = read(run/"summary.json")
    data = table(run/"summary.csv")
    check(summary.get("dataset") == dataset, "Expected the same --dataset used for replay")
    tasks = {"D1": ("wind-field-grid",), "D2": ("dst-grid",),
             "D3": ("psp-to-solo-grid", "solo-to-psp-grid")}
    panels = {k: PANELS[k] for k in tasks.get(dataset, PANELS)}
    check(len(data) == len(summary["rows"]) == len(panels)+int("wind-field-grid" in panels),
          "Incomplete comparison set")
    expected = {(task, "fixed-400" if p[0] in ("psp", "solo") else "persistence")
                for task, p in panels.items()}
    if "wind-field-grid" in panels:
        expected.add(("wind-field-grid","field-ridge"))
    checks = 0
    for row, cells in zip(summary["rows"], data):
        task, fallback = row["task"], row["fallback"]
        check((task, fallback) in expected, "Unexpected or duplicate policy")
        expected.remove((task, fallback))
        target, n, v, gate, roster, common = PANELS[task][:6]
        check((row["eligible"], row["verified"], row["original_gate_eligible"], row["original_roster"],
               row["common_verified"]) == (n, v, gate, roster, common), "Calendar counts")
        check(row["analysis"] == ("sensitivity" if fallback == "field-ridge" else "primary"), "Analysis")
        check(row["unit"] == ("km/s" if target in ("solo","psp") else "nT"), "Units")
        check(cells == {k: "" if val is None else str(val) for k, val in row.items()}, "CSV/JSON discrepancy")
        check(row["report"] == f"comparisons/{task}-{fallback}.json", "Unexpected report name")
        original = read(run/row["report"])["calendar_summary"]
        check({k:v for k,v in row.items() if k not in ("report","analysis")} == original, "Detailed report drift")
        for field, value in points(run, target, fallback).items():
            check(isclose(row[field], value, abs_tol=1e-8, rel_tol=0), f"{task} {field}")
            checks += 1

    def execute(*args, failure=None):
        script = Path(__file__).resolve().with_name("run_calendar.py")
        out = tmp/("case-"+str(len(list(tmp.iterdir())))+".json")
        result = subprocess.run([sys.executable, "-B", script, "--root", root, *args, "--run", run, "--out", out],
                                capture_output=True, encoding="utf-8", errors="replace")
        if failure:
            check(result.returncode != 0 and failure in result.stderr and not out.exists(), "Rejected input check")
            return
        check(result.returncode == 0, result.stderr)
        return read(out)["calendar_summary"]

    for task, spec in panels.items():
        target = spec[0]
        path = run/"dst-grid/examples" if target == "d2" else run/"input-grid"/(target if target == "d1" else "d3")
        a, b = path/spec[-2], path/spec[-1]
        solo = execute("score", "--task", task, "--csv", a, "--partial")
        paired = execute("compare", "--task", task, "--a", a, "--b", b)
        ref = next(row for row in summary["rows"] if row["task"] == task and row["analysis"] == "primary")
        for k, val in paired.items():
            if k not in ("a", "b"):
                check(solo[k] == val == ref[k], f"Single/double command drift for {task} {k}")
    execute("score", "--task", task, "--csv", b, failure="--partial")
    invalid = "fixed-400" if dataset == "D1" else "field-ridge"
    execute("compare", "--task", task, "--a", a, "--b", b, "--fallback", invalid, failure="Invalid fallback")
    return dict(status="passed", rows=len(data), numeric_checks=checks, single_and_double_tasks=len(panels),
                negative_tests=["missing partial flag", "incompatible fallback"],
                scope="Independent ledger point scores and D3 bounds. Intervals checked against task outputs.",
                sha256={n:sha256((run/n).read_bytes()).hexdigest() for n in ("summary.csv","summary.json")})


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--dataset", choices=("D1","D2","D3"), help="Scope used for replay")
    args = p.parse_args()
    args.out.parent.mkdir(exist_ok=True,parents=True)
    with TemporaryDirectory(dir=args.out.parent) as folder:
        result = verify(args.run, args.root, Path(folder), args.dataset)
    with args.out.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(result))
