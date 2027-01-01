"""Regenerate the paper's coverage diagnostic from the public release inputs."""

from argparse import ArgumentParser
from hashlib import sha256
import json
from math import isclose
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from manifest_gate import verify_manifest
from paper_figure import SURYA, coverage_totals, draw_figure, write_csv
from public_roster import TASKS, public_rows
from score_submission import coverage, digest, load_reference, load_submission
from statistics_paired import c1_draws, c2_draws, summarize


ROOT = Path(__file__).resolve().parent
CONTROLS = {
    "c1": ("ridge160_real", "ridge160_flat", "ridge160_zero"),
    "c2": ("lag_gru", "real_aia_residual", "zero_aia_residual"),
}
CONTROL_PAIRS = {
    "c1": ("ridge160_flat", "ridge160_real"),
    "c2": ("real_aia_residual", "zero_aia_residual"),
}


def score_panel(task, issues, rows, truth, forecasts, baseline):
    errors = (np.column_stack(list(forecasts.values())) - truth[:, None]) ** 2
    years = issues.astype("datetime64[ns]").astype("datetime64[Y]").astype(int) + 1970
    masks = {int(year): years == year for year in np.unique(years)}
    draws = (c1_draws if task == "c1" else c2_draws)(issues, errors, masks)
    contrasts = {name: (name, baseline) for name in forecasts if name != baseline}
    left, right = CONTROL_PAIRS[task]
    if left in forecasts and right in forecasts:
        contrasts[f"{left}_minus_{right}"] = (left, right)

    scores = {}
    scopes = {"pooled": list(masks), **{str(year): [year] for year in masks}}
    for scope, years_in_scope in scopes.items():
        totals = {name: sum(draws[year][name] for year in years_in_scope)
                  for name in draws[years_in_scope[0]]}
        in_scope = np.isin(years, years_in_scope)
        scores[scope] = summarize(errors[in_scope], list(forecasts), contrasts, totals)

    counts = coverage(rows)
    return {
        "scored_origin_sha256": digest(issues, "<i8"),
        "coverage": {
            "n": counts["n"],
            "by_year": counts["by_issue_year"],
            "by_speed_bin_km_s": counts["by_issue_speed_km_s"],
            "carrington_rotations": counts["carrington_rotations"],
            "associated_dst_episodes": counts["associated_dst_episodes"],
        },
        "scores": scores,
    }


def read_forecasts(task, rows, issues, prediction_manifest):
    methods = prediction_manifest["tasks"][task]["methods"]
    required_arms = (SURYA, *CONTROLS[task])
    if set(methods) != set(required_arms):
        raise ValueError(f"Unexpected released forecast arms for {task}")

    forecasts = {}
    for arm in required_arms:
        metadata = methods[arm]
        name = f"predictions/{task}/{arm}.csv"
        if metadata["path"] != name:
            raise ValueError(f"Unexpected forecast location for {task}/{arm}")
        path = ROOT / name
        if sha256(path.read_bytes()).hexdigest() != metadata["sha256"]:
            raise ValueError(f"Prediction-file checksum differs for {task}/{arm}")
        values = load_submission(path, rows)
        support = np.isfinite(values)
        if (int(support.sum()) != metadata["n"]
                or digest(issues[support], "<i8") != metadata["issue_sha256"]
                or digest(values[support], "<f8") != metadata["prediction_sha256"]):
            raise ValueError(f"Prediction values or scored support differ for {task}/{arm}")
        forecasts[arm] = values
    return forecasts


def summarize_task(task, manifest, reference, prediction_manifest):
    label, baseline, lead = TASKS[task]
    rows, issues = public_rows(manifest, task)
    expected_reference = ROOT / "reports" / f"{task}.json"
    truth, anchor = load_reference(reference, task, issues, expected_reference)
    registered = json.loads(expected_reference.read_bytes())
    forecasts = read_forecasts(task, rows, issues, prediction_manifest)

    controls = {name: forecasts[name] for name in CONTROLS[task]}
    if not all(np.isfinite(values).all() for values in controls.values()):
        raise ValueError(f"Incomplete full-roster control forecast for {task}")
    common = np.isfinite(forecasts[SURYA])
    common_rows = [row for row, keep in zip(rows, common) if keep]
    public = score_panel(task, issues, rows, truth, {baseline: anchor, **controls}, baseline)
    shared = score_panel(task, issues[common], common_rows, truth[common],
                         {baseline: anchor[common], SURYA: forecasts[SURYA][common]}, baseline)

    public_rmse = public["scores"]["pooled"]["rmse_nt"][baseline]
    np.testing.assert_allclose(public_rmse, registered["rmse_nt"], rtol=0, atol=1e-9)
    surya_rmse = shared["scores"]["pooled"]["rmse_nt"][SURYA]
    full_coverage = coverage_totals(public["coverage"])
    common_coverage = coverage_totals(shared["coverage"])
    return {
        "task": label,
        "lead_hours": lead,
        "registered_baseline": baseline,
        "public": public,
        "surya_common": shared,
        "coverage_retention": {
            key: {
                "common_n": common_coverage[key],
                "public_n": total,
                "fraction": common_coverage[key] / total if total else None,
            }
            for key, total in full_coverage.items()
        },
        "invalid_cross_support_comparison": {
            "description": "Illustration comparing different rosters; this is not a model effect estimate.",
            "public_baseline_rmse_nt": public_rmse,
            "common_surya_rmse_nt": surya_rmse,
            "apparent_delta_rmse_nt": surya_rmse - public_rmse,
            "apparent_relative_rmse_change_pct": 100 * (surya_rmse / public_rmse - 1),
        },
    }


def assert_same(actual, expected, key="coverage_bias"):
    if isinstance(expected, dict):
        same = isinstance(actual, dict) and actual.keys() == expected.keys()
        if same:
            for name, value in expected.items():
                assert_same(actual[name], value, f"{key}/{name}")
    elif isinstance(expected, list):
        same = isinstance(actual, list) and len(actual) == len(expected)
        if same:
            for index, (left, right) in enumerate(zip(actual, expected)):
                assert_same(left, right, f"{key}/{index}")
    elif isinstance(expected, float):
        same = isinstance(actual, (int, float)) and isclose(actual, expected, rel_tol=0, abs_tol=2e-9)
    else:
        same = actual == expected
    if not same:
        raise ValueError(f"Paper replay differs from its frozen report at {key}")


def paper_report(references):
    manifest_path = ROOT / "public_manifest.zip"
    verify_manifest(manifest_path)
    predictions = json.loads((ROOT / "predictions" / "prediction_manifest.json").read_bytes())
    with ZipFile(manifest_path) as manifest:
        tasks = {
            task: summarize_task(task, manifest, reference, predictions)
            for task, reference in references.items()
        }
    return {
        "scope": "Historical R2 replay. Public scored origins and frozen forecast arms.",
        "bootstrap": {
            "c1": "Registered 2,000 draws, 27-day calendar blocks stratified by year",
            "c2": "Registered 4,000 draws, 28-day circular window on the within-year 3-hour grid",
        },
        "delta": "Model RMSE minus reference RMSE. Positive values indicate higher error.",
        "coverage": "Fast wind is issue wind speed at least 550 km/s. Associated Dst episodes are distinct metadata IDs.",
        "tasks": tasks,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--c1-reference", type=Path, required=True)
    parser.add_argument("--c2-reference", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--expected", type=Path, help="Optional frozen coverage_bias.json for parity checking")
    args = parser.parse_args()
    report = paper_report({"c1": args.c1_reference, "c2": args.c2_reference})
    if args.expected:
        expected = json.loads(args.expected.read_bytes())
        # The prior report from the complete R2 board included this extra comparator.
        for source in expected["tasks"].values():
            for scores in source["surya_common"]["scores"].values():
                scores["rmse_nt"].pop("matched_train_scalar_ridge", None)
                scores["contrasts"].pop("matched_train_scalar_ridge", None)
                scores["contrasts"].pop(f"{SURYA}_minus_matched_train_scalar_ridge", None)
        assert_same(report, expected)
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "coverage_bias.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_csv(args.out / "coverage_bias.csv", report["tasks"])
    draw_figure(args.out, report["tasks"])
    print(f"Recomputed and rendered the public paper results in {args.out}")


if __name__ == "__main__":
    main()
