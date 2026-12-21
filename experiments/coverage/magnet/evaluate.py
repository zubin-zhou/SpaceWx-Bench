"""Fit and score the preregistered MagNet Dst+1 historical panel on the approved CPU host."""

import argparse
import csv
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import sys

for variable in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[variable] = "1"

import numpy as np

TEST_START = datetime(2001, 6, 1, tzinfo=timezone.utc)
BLOCKS = 39
OMITTED_BLOCK = 32  # Zero-based; the predeclared sensitivity drops block 33.
METHODS = {"max_iter": 120, "max_leaf_nodes": 15, "min_samples_leaf": 25, "l2_regularization": 1.0,
           "early_stopping": False, "random_state": 0}
METRIC_NAMES = ["strict_rmse_paired_nT", "reference_rmse_paired_nT", "reference_rmse_full_nT", "fallback_rmse_full_nT",
                "strict_minus_paired_reference_nT", "strict_minus_full_reference_nT", "reference_pair_minus_full_nT",
                "fallback_minus_full_reference_nT"]


def sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def write_json(path, report):
    with path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")


def verified_panel(root, name, manifest):
    path = root / name
    if sha256(path) != manifest["panel_sha256"][name]:
        raise ValueError(f"Panel failed the manifest digest: {name}")
    return np.load(path, allow_pickle=False)


def design_matrix(features, fields):
    return features[:, :, :fields, :].reshape(len(features), -1)


def predict(root, manifest):
    import sklearn
    from sklearn.ensemble import HistGradientBoostingRegressor
    from threadpoolctl import threadpool_info, threadpool_limits

    with verified_panel(root, "train.npz", manifest) as train, verified_panel(root, "test.npz", manifest) as test:
        y = train["target"]
        finite = np.isfinite(y)
        strict_training = finite & train["strict"]
        strict_receives = test["strict"]
        train_features = train["features"]
        test_features = test["features"]
        reference_arm = HistGradientBoostingRegressor(**METHODS)
        strict_arm = HistGradientBoostingRegressor(**METHODS)
        with threadpool_limits(limits=1):
            reference_arm.fit(design_matrix(train_features, 4)[finite], y[finite])
            strict_arm.fit(design_matrix(train_features, 5)[strict_training], y[strict_training])
            reference = reference_arm.predict(design_matrix(test_features, 4))
            strict = np.full(len(reference), np.nan)
            strict[strict_receives] = strict_arm.predict(design_matrix(test_features, 5)[strict_receives])
            threads = threadpool_info()
        issues, block = test["issue_hour"], test["block"]
    if not np.isfinite(reference).all() or not np.array_equal(np.isfinite(strict), strict_receives):
        raise ValueError("Model outputs disagree with registered forecast issuance masks")
    output = root / "predictions.npz"
    with output.open("xb") as stream:
        np.savez_compressed(stream, issue_hour=issues, block=block, reference=reference, strict=strict)
    write_json(root / "fit_receipt.json", {
        "fit_count": 2,
        "host": platform.node(), "system": platform.platform(), "python": sys.version.split()[0],
        "numpy": np.__version__, "scikit_learn": sklearn.__version__,
        "threads_during_fit_and_prediction": threads,
        "estimator_parameters": METHODS,
        "reference_training_labels": int(finite.sum()), "strict_training_labels": int(strict_training.sum()),
        "reference_forecasts": len(reference), "strict_forecasts": int(strict_receives.sum()),
        "predictions_sha256": sha256(output),
    })


def squared_sum(data, subset, blocks):
    return np.bincount(blocks[subset], weights=data[subset], minlength=BLOCKS)


def compute_metrics(components):
    all_n, pair_n, ref_all_se, ref_pair_se, strict_pair_se, fallback_se = np.moveaxis(components, -1, 0)
    strict_rmse = np.sqrt(strict_pair_se / pair_n)
    ref_paired = np.sqrt(ref_pair_se / pair_n)
    ref_full = np.sqrt(ref_all_se / all_n)
    fallback = np.sqrt(fallback_se / all_n)
    return np.stack([strict_rmse, ref_paired, ref_full, fallback,
                     strict_rmse - ref_paired, strict_rmse - ref_full, ref_paired - ref_full,
                     fallback - ref_full], axis=-1)


def group_analysis(components):
    draws = np.random.default_rng(12495).integers(0, len(components), (5000, len(components)))
    resampled = components[draws].sum(axis=1)
    nonempty = (resampled[:, 0] > 0) & (resampled[:, 1] > 0)
    intervals = np.quantile(compute_metrics(resampled[nonempty]), [0.025, 0.975], axis=0)
    combined = components.sum(axis=0)
    point = compute_metrics(combined)
    return {
        "block_count": len(components), "truth_n": int(combined[0]), "paired_n": int(combined[1]),
        "valid_bootstrap_draws": int(nonempty.sum()),
        "estimates": {name: float(value) for name, value in zip(METRIC_NAMES, point)},
        "paired_block_percentile_95": {name: [float(lo), float(hi)] for name, lo, hi in zip(METRIC_NAMES, *intervals)},
    }


def score(root, manifest):
    fit = json.loads((root / "fit_receipt.json").read_text(encoding="utf-8"))
    prediction_file = root / "predictions.npz"
    if sha256(prediction_file) != fit["predictions_sha256"]:
        raise ValueError("Saved forecasts differ from the fit receipt")
    with np.load(prediction_file, allow_pickle=False) as pred, verified_panel(root, "truth.npz", manifest) as ground_truth:
        issues, block = pred["issue_hour"], pred["block"]
        ref, strict, truth = pred["reference"], pred["strict"], ground_truth["target"]
        if not np.array_equal(issues, ground_truth["issue_hour"]):
            raise ValueError("Forecast and verifying Dst issue keys differ")
    finite = np.isfinite(truth)
    paired = finite & np.isfinite(strict)
    reference_error = (ref - truth) ** 2
    strict_error = (strict - truth) ** 2
    fallback_error = np.where(np.isfinite(strict), strict_error, reference_error)
    components = np.column_stack([
        np.bincount(block[finite], minlength=BLOCKS), np.bincount(block[paired], minlength=BLOCKS),
        squared_sum(reference_error, finite, block), squared_sum(reference_error, paired, block),
        squared_sum(strict_error, paired, block), squared_sum(fallback_error, finite, block),
    ])
    main = group_analysis(components)
    sensitivity = group_analysis(components[np.arange(BLOCKS) != OMITTED_BLOCK])
    point = main["estimates"]
    if not np.isclose(point["strict_minus_full_reference_nT"], point["strict_minus_paired_reference_nT"] + point["reference_pair_minus_full_nT"], atol=1e-12, rtol=0):
        raise ValueError("Unmatched/paired/coverage decomposition identity failed")

    counts = {"scheduled": len(issues), "reference_issued": int(np.isfinite(ref).sum()),
              "strict_issued": int(np.isfinite(strict).sum()), "finite_truth": int(finite.sum()), "paired": int(paired.sum())}
    if any(counts[name] != manifest["test_a"][name] for name in ("scheduled", "strict_issued", "finite_truth", "paired")):
        raise ValueError("Four denominators differ from the frozen coverage report")
    table = root / "paired.csv"
    with table.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(["issue_utc", "target_utc", "block_27day", "reference", "strict", "dst"])
        for h, b, r, p, y in zip(issues, block, ref, strict, truth):
            issue = TEST_START + timedelta(hours=int(h))
            writer.writerow([issue.isoformat(), (issue + timedelta(hours=1)).isoformat(), int(b) + 1,
                             r, p if np.isfinite(p) else "", y if np.isfinite(y) else ""])
    write_json(root / "scores.json", {
        "task": "MagNet test_a Dst +1 historical replay", "units": "nT",
        "fit_receipt_sha256": sha256(root / "fit_receipt.json"), "screen_sha256": sha256(root / "screen.json"),
        "paired_table_sha256": sha256(table), "coverage_counts": counts,
        "primary": main, "sensitivity_excluding_bgs_header_overlap_block_33": sensitivity,
        "uncertainty": {"unit": "fixed 27-day blocks", "draws": 5000, "rng_seed": 12495},
    })


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase", choices=("predict", "score"))
    parser.add_argument("panel_dir", type=Path)
    args = parser.parse_args()
    manifest = json.loads((args.panel_dir / "screen.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "coverage_pass" or not manifest.get("gates") or not all(manifest["gates"].values()):
        raise ValueError("A passed frozen coverage manifest is required")
    (predict if args.phase == "predict" else score)(args.panel_dir, manifest)


if __name__ == "__main__":
    main()
