"""Re-score four archived v1.1.0 submissions as partial calendar forecasts."""
import argparse
import csv
import io
import json
import math
import subprocess
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
from uuid import uuid4
from zipfile import ZipFile


KIT_SHA = "4d4a0ff1c7d8a08c4a4bbb20f7fdbdffdd2ae160ea62df0e364162d94470b9ba"
CHRONOS = "c5/results/chronos2.csv"
SURYA = "r2/predictions/{}/surya_plus_scalar_ridge.csv"
MEMBERS = {
    "expected_table.json": "713766fa3498ab6c744a4a163039b972ffc509d0c357b7eef2d61892fcd946d2",
    "origins/c1.csv": "dab993e0df746d09cf00d76d5b085c16a43244a2ad3eedd2a99e71aad1bc49e3",
    "origins/c2.csv": "c4b96d6886c48ceaedff5d1426e3c8e5ff57cd8b1a2099971d474c85198696f9",
    "origins/c5-solo.csv": "079459b59fa60b248ac5980a970b1d1f40ecaeb393cd5ea012b6daa471a755d9",
    "origins/c5-psp.csv": "ff470333850f3b6ef93c0ba5a94b4ec0d3a13947cd804c43c6f82aac3c9b9e98",
    CHRONOS: "4d634a38af65fe435243887875021b6bf3c9d76702f9976790ee3de5b4a94007",
    SURYA.format("c1"): "bf3cd0856a76897b6e38e99527b0e961f2cafec1c61feadfb908cb46c2677f79",
    SURYA.format("c2"): "5b59ca44d4072d543f4652c26a9af8224946bddcff27e961abee7ebcf3946d9c",
}
TASKS = {
    "c1": ("wind-field-grid", "Ridge96", "strict_nt"),
    "c2": ("dst-grid", "tree", "strict_tree"),
    "c5-solo": ("psp-to-solo-grid", "source AR", "ar_kms"),
    "c5-psp": ("solo-to-psp-grid", "source AR", "ar_kms"),
}


def check(ok, why):
    if not ok:
        raise ValueError(why)


def load(path):
    if path.is_file():
        data = path.read_bytes()
        check(sha256(data).hexdigest() == KIT_SHA, "Use the registered v1.1.0 core ZIP")
        with ZipFile(io.BytesIO(data)) as archive:
            files = {name: archive.read(name) for name in MEMBERS}
    else:
        files = {name: (path/name).read_bytes() for name in MEMBERS}
    for name, digest in MEMBERS.items():
        check(sha256(files[name]).hexdigest() == digest, f"Unexpected v1.1.0 member {name}")
    return files


def parse(data):
    return list(csv.DictReader(io.StringIO(data.decode("utf-8")), strict=True))


def key(row):
    return row["issue_utc"], row["target_utc"]


def calendar(run, old):
    if old == "c1":
        return parse((run/"d1/ledger.csv").read_bytes())
    if old == "c2":
        rows = parse((run/"inputs/grid.csv").read_bytes())
        for item, pred in zip(rows, parse((run/"baselines/grid.csv").read_bytes()), strict=True):
            check(item["issue_utc"] == pred["issue_utc"], "D2 baseline misaligned")
            item.update(strict_tree=pred["strict_tree"])
        check(sha256((run/"baselines/grid.csv").read_bytes()).hexdigest() ==
              "1491ac045e96038a28169e59e4ebe8a2877d72e79fac2b5d364b459283c0239f", "D2 tree identity")
        return rows
    return [r for r in parse((run/"d3/ledger.csv").read_bytes())
            if r["mission"] == old.split("-")[1] and r["in_domain"] == "1"]


def archive_rows(files, old, panel, column):
    keys = [key(r) for r in parse(files[f"origins/{old}.csv"])]
    check(keys == [k for k, r in panel.items() if r["legacy_member"] == "1"], "Roster mismatch")
    ref = {k: float(panel[k][column]) for k in keys}
    if old.startswith("c5"):
        target = old.split("-")[1]
        pairs = [((r["issue"].replace("+00:00", "Z"), r["target"].replace("+00:00", "Z")),
                  float(r["chronos2"])) for r in parse(files[CHRONOS]) if r["mission"] == target]
        check(len(pairs) == len(keys), "Missing archived Chronos-2 prediction")
    else:
        pairs = [(key(r), float(r["prediction_nt"])) for r in parse(files[SURYA.format(old)])]
    pred = dict(pairs)
    check(len(pred) == len(pairs) and pred.keys() <= ref.keys(), "Invalid archived support")
    return pred, ref


def evaluate(root, task, run, folder, a, b, fallback):
    args = [sys.executable, "-B", root/"benchmark/compare.py", "--task", task,
            "--run", run, "--fallback", fallback, "--out", folder/"native.json"]
    for arm, data in (("a", a), ("b", b)):
        path = folder/f"{arm}.csv"
        with path.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream, lineterminator="\n")
            writer.writerow(("issue_utc", "target_utc", "prediction"))
            writer.writerows((*k, data[k]) for k in sorted(data))
        args.extend(["--"+arm, path])
    subprocess.run(args, check=True)
    report = json.loads((folder/"native.json").read_bytes())
    if task == "dst-grid":
        data = report["strata"]["calendar"]
        pair, policy = data["paired"], data["policy"]
        return (pair["n"], pair["rmse_nt"], pair["interval"]["delta_ci95_nt"],
                policy["n"], policy["rmse_nt"], policy["interval"]["delta_ci95_nt"], {})
    pair = report["paired_forecast_scores"]
    policy = report["paired_fallback_policy_scores_on_known_truth"]
    bounds = report.get("d3_missing_truth_sensitivity", {}).get("fallback_policies_on_full_eligible_roster", {})
    return (pair["n"], [pair["a_rmse"], pair["b_rmse"]], pair["a_minus_b_rmse_ci95"],
            policy["n"], [policy["a_rmse"], policy["b_rmse"]], policy["a_minus_b_rmse_ci95"], bounds)


def analyze(args, files, old):
    task, baseline, column = TASKS[old]
    run = args.run / ("dst-grid" if old == "c2" else "input-grid")
    rows = calendar(run, old)
    panel = {key(r): r for r in rows}
    check(len(panel) == len(rows), "Duplicate calendar keys")
    a, b = archive_rows(files, old, panel, column)
    d3 = old.startswith("c5")
    model_id = "chronos2" if d3 else "surya_plus_scalar_ridge"
    expected, = [r for r in json.loads(files["expected_table.json"])
                 if r["task"] == old and r["id"] == model_id]
    fallback = "fixed-400" if d3 else "persistence"
    temp = args.out.parent / (".transfer-" + uuid4().hex)
    temp.mkdir()
    try:
        n, pair, ci, v, policy, pi, bounds = evaluate(args.root, task, run, temp, a, b, fallback)
    finally:
        for name in ("a.csv", "b.csv", "native.json"):
            (temp/name).unlink(missing_ok=True)
        temp.rmdir()

    truth = "truth_kms" if d3 else "truth_nt"
    measured = {k for k, r in panel.items() if r[truth]}
    old_measured, paired = measured & b.keys(), measured & a.keys()
    check(n == len(paired) == expected["scored"] and v == len(measured)
          and len(b) == expected["eligible"], "Scoring denominators differ")

    def rmse(prediction, keys):
        grouped = defaultdict(list)
        for k in sorted(keys):
            row = panel[k]
            substitute = 400. if d3 else float(row["persistence_nt" if old == "c1" else "latest_dst"])
            err = prediction.get(k, substitute) - float(row[truth])
            grouped[row["orbit"] if d3 else "all"].append(err**2)
        return math.sqrt(math.fsum(math.fsum(g)/len(g) for g in grouped.values())/len(grouped))

    def same(x, y):
        check(math.isclose(x, y, abs_tol=1e-10, rel_tol=0), "Score reconciliation failed")

    for x, y in zip(pair, (expected["rmse"], expected["reference"]), strict=True):
        same(x, y)
    same(pair[0]-pair[1], expected["delta"])
    for i, pred in enumerate((a, b)):
        same(rmse(pred, paired), pair[i])
        same(rmse(pred, measured), policy[i])
    old_scores = [rmse(pred, old_measured) for pred in (a, b)]
    lo, hi = bounds.get("a_minus_b_mse_bounds_km2_s2", (None, None))
    return dict(task=task, units="km/s" if d3 else "nT", a=expected["method"], b=baseline,
                scheduled=len(panel), measured=v, original=len(b), original_measured=len(old_measured),
                outside_original=len(panel)-len(b), outside_original_measured=v-len(old_measured),
                archived_a=len(a), original_without_a=len(b)-len(a), archived_b=len(b),
                paired_measured=n, paired_rmse_a=pair[0], paired_rmse_b=pair[1],
                paired_delta=pair[0]-pair[1], paired_lower95=ci[0], paired_upper95=ci[1],
                fallback=fallback, original_policy_rmse_a=old_scores[0], original_policy_rmse_b=old_scores[1],
                original_policy_delta=old_scores[0]-old_scores[1], fallback_measured_a=v-n,
                fallback_measured_b=v-len(old_measured), policy_rmse_a=policy[0], policy_rmse_b=policy[1],
                policy_delta=policy[0]-policy[1], policy_lower95=pi[0], policy_upper95=pi[1],
                full_mse_lower=lo, full_mse_upper=hi, full_ranking=bounds.get("ranking_under_qc"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2],
                        help="SpaceWx-Bench checkout when this script is run separately")
    parser.add_argument("--kit", type=Path, required=True, help="v1.1.0 core ZIP or extracted directory")
    parser.add_argument("--run", type=Path, required=True, help="Combined calendar replay directory")
    parser.add_argument("--out", type=Path, required=True, help="Unused output directory")
    args = parser.parse_args()
    if args.out.exists():
        parser.error("--out must not already exist")
    args.out.parent.mkdir(exist_ok=True, parents=True)
    files = load(args.kit)
    rows = [analyze(args, files, old) for old in TASKS]
    args.out.mkdir()
    with (args.out/"transfer.csv").open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    result = dict(archive="v1.1.0", calendar="calendar-v1", matched_reference_check="passed",
                  policy_check="passed", tolerance=1e-10,
                  scope="Neither arm attempted outside the old roster. No failure labels inferred.",
                  sign="A minus B. Negative RMSE difference favors A.", rows=rows)
    (args.out/"transfer.json").write_bytes((json.dumps(result, indent=2, allow_nan=False)+"\n").encode())
    print(args.out/"transfer.csv")


if __name__ == "__main__":
    main()
