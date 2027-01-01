"""Refit R2 scalar baselines from public data on a predeclared subset."""

from argparse import ArgumentParser
from collections import Counter
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from manifest_gate import verify_manifest
from public_roster import TASKS, parent_rows, public_mask


def select(root, inventory, replay, require_all=False):
    out = []
    for name, spec in inventory.items():
        value = root / name
        if value.is_file():
            replay.require(replay.file_hash(value) == spec["sha256"], f"Unexpected source version: {name}")
            out.append(value)
        elif require_all:
            raise ValueError(f"Expected source is missing: {name}")
    return out


def wind_pipeline(args, bundle, replay):
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler

    inputs = replay.inventory(bundle, "c1_wind_b72", np.array([], dtype="int64"), "refit")
    paths = select(args.source, inputs, replay)
    magnetic = replay.combine([p for p in paths if p.suffix == ".asc"], replay.load_mfi)
    plasma = replay.combine([p for p in paths if p.suffix == ".txt"], replay.load_coho)
    data = magnetic.join(plasma, how="outer", validate="one_to_one")
    lags = np.arange(2, 26) * replay.HOUR

    def features(times):
        lookup = pd.DatetimeIndex((times[:, None] - lags).ravel().astype("datetime64[ns]"))
        lag_values = data.reindex(lookup)[["field", "speed", "density", "bz"]].to_numpy()
        return np.asfortranarray(np.concatenate([lag_values[:, i].reshape(-1, 24) for i in range(4)], axis=1))

    def labels(times):
        return data["field"].reindex(pd.DatetimeIndex((times + 72 * replay.HOUR).astype("datetime64[ns]"))).to_numpy()

    def predict(train_x, train_y, test_x):
        train_x = np.asfortranarray(train_x)
        test_x = np.asfortranarray(test_x)
        with threadpool_limits(limits=1):
            standardize = StandardScaler()
            model = Ridge(alpha=1.).fit(standardize.fit_transform(train_x), train_y)
            return model.predict(standardize.transform(test_x))

    missing = sorted(set(inputs) - {f"wind/{p.name}" for p in paths})
    return features, labels, predict, {"exact_files": len(paths), "missing_exact_files": missing}


def dst_pipeline(args, bundle, replay):
    from sklearn.ensemble import HistGradientBoostingRegressor
    from vendor._lag_cache import base_lag_frame
    from vendor.formal_scalar_prepare import OMNI_COLUMNS, attach_clocks
    from alphasolar.data import omni
    from alphasolar.data.builder import SplitConfig, build_dataset
    from alphasolar.tasks.geomag_forecast import ForecastTaskConfig

    inventory = replay.inventory(bundle, "c2_dst24", np.array([], dtype="int64"), "refit")
    inventory = {k: v for k, v in inventory.items() if k.startswith("omni/") and k != "omni/omni2_2026.dat"}
    annual = []
    for file in select(args.source, inventory, replay, require_all=True):
        year = int(file.stem[-4:])
        frame = omni._parse_file(file)
        expected = pd.date_range(f"{year}-01-01", f"{year + 1}-01-01", freq="h", tz="UTC", inclusive="left")
        replay.require(frame.index.equals(expected), f"Unexpected OMNI2 interval labels in {file.name}")
        annual.append(frame)
    source = pd.concat(annual, verify_integrity=True).sort_index()
    # The frozen HistGBDT uses the four OMNI columns plus lagged Dst. GFZ
    # fields are prepared by the full-archive step but never reach this model.
    inputs = {"omni": source[list(OMNI_COLUMNS)], "dst": source[["dst"]]}
    split = SplitConfig(train_end=pd.Timestamp("2019-12-31", tz="UTC"),
                        val_end=pd.Timestamp("2021-12-31", tz="UTC"), buffer=pd.Timedelta(days=27))
    data = attach_clocks(build_dataset(inputs, split), inputs)
    frame, columns = base_lag_frame(data, ForecastTaskConfig(target="dst__dst", cadence_hours=1))
    replay.require(len(columns) == 120, "R2 C2 feature width changed")
    params = json.loads((args.candidate / "tree_parameters.json").read_bytes())
    x = frame[columns].astype(np.float32)
    targets = pd.Series(data["dst__dst"].to_numpy(), index=frame.index)

    def features(times):
        return x.reindex(pd.DatetimeIndex(times.astype("datetime64[ns]"))).to_numpy()

    def labels(times):
        return targets.reindex(pd.DatetimeIndex((times + 24 * replay.HOUR).astype("datetime64[ns]"))).to_numpy()

    def predict(train_x, train_y, test_x):
        with threadpool_limits(limits=2):
            return HistGradientBoostingRegressor(**params).fit(train_x, train_y).predict(test_x).astype(float)

    return features, labels, predict, {"exact_omni_years": sorted(int(p["year"]) for p in inventory.values()),
                                       "lagged_features": list(ForecastTaskConfig(target="dst__dst").all_feature_cols()),
                                       "gfz_model_input": False}


def rmse(truth, prediction):
    return float(np.sqrt(np.mean(np.square(truth - prediction))))


def group_counts(rows, keep):
    selected = [r for r, selected in zip(rows, keep) if selected]
    return {"by_issue_year": dict(Counter(r["issue_utc"][:4] for r in selected)),
            "by_issue_speed_km_s": dict(Counter(r["issue_speed_bin_km_s"] for r in selected)),
            "carrington_rotations": len({r["carrington_rotation"] for r in selected if r["carrington_rotation"]}),
            "dst_episodes_at_target": len({r["dst_storm_episode_start_at_target_utc"] for r in selected
                                           if r["dst_storm_episode_start_at_target_utc"]})}


def rebuild(args):
    sys.path.insert(0, str(args.candidate.resolve()))
    import replay

    task, baseline, lead = TASKS[args.task]
    verify_manifest(args.manifest)
    with ZipFile(args.manifest) as bundle:
        rows = parent_rows(bundle, args.task)
        times = replay.clocks(r["issue_utc"] for r in rows)
        folds = json.loads(bundle.read("folds.json"))[task]
        scoped = public_mask(rows, args.task)
        if args.task == "c1":
            features, labels, predict, versions = wind_pipeline(args, bundle, replay)
            membership = {year: replay.clocks(item["target_valid_fit_origins_utc"]) for year, item in folds.items()}
        else:
            features, labels, predict, versions = dst_pipeline(args, bundle, replay)
            train_rows = replay.record_rows(bundle, "c2_training_memberships.jsonl.gz")
            membership = {year: replay.clocks(r["issue_utc"] for r in train_rows if int(year) in r["tree_fit_years"])
                          for year in folds}

    year = replay.year_of(times)
    x, y = features(times), labels(times)
    complete = np.isfinite(x).all(axis=1) & np.isfinite(y)
    keep = scoped & complete
    predicted = np.full(len(rows), np.nan)
    summaries = {}
    for fold_year, train in membership.items():
        is_fold = year == int(fold_year)
        test = keep & is_fold
        cutoff = replay.clocks([folds[fold_year]["fit_cutoff_utc"]])[0]
        replay.require(np.all(train + (lead + 2) * replay.HOUR < cutoff), "Training crossed frozen cutoff")
        if not test.any():
            summaries[fold_year] = {"r2_test_n": int(is_fold.sum()), "test_n": 0, "r2_fit_n": len(train), "fit_n": 0,
                                    "fit_issue_sha256": replay.array_hash(train[:0], "<i8"), "rmse_nt": None}
            continue
        xt, yt = features(train), labels(train)
        fit = np.isfinite(xt).all(axis=1) & np.isfinite(yt)
        predicted[test] = predict(xt[fit], yt[fit], x[test])
        summaries[fold_year] = {
            "r2_test_n": int(is_fold.sum()), "test_n": int(test.sum()), "r2_fit_n": len(train), "fit_n": int(fit.sum()),
            "fit_issue_sha256": replay.array_hash(train[fit], "<i8"),
            "rmse_nt": rmse(y[test], predicted[test]),
        }
    replay.require(keep.any() and np.isfinite(predicted[keep]).all(), "No valid predictions to score")
    result = {
        "task": task, "lead_hours": lead, "baseline": baseline, "interpretation": "public historical archive replay",
        "r2_n": len(rows), "scope_n": int(scoped.sum()), "n": int(keep.sum()), "coverage": group_counts(rows, keep),
        "folds": summaries, "rmse_nt": rmse(y[keep], predicted[keep]), "sources": versions,
        "issue_sha256": replay.array_hash(times[keep], "<i8"), "target_sha256": replay.array_hash(y[keep], "<f8"),
        "prediction_sha256": replay.array_hash(predicted[keep], "<f8"),
    }
    if args.parent_board:
        with np.load(args.parent_board / "inputs" / f"{args.task}_predictions.npz", allow_pickle=False) as original:
            replay.require(np.array_equal(original["t0_ns"], times), "R2 issue order differs")
            parent = original[baseline][keep]
            parent_truth = original["truth_nt"][keep]
            result["parent_r2_on_same_origins"] = {
                "target_values_differ": int(np.count_nonzero(y[keep] != parent_truth)),
                "predictions_differ": int(np.count_nonzero(predicted[keep] != parent)),
                "forecast_max_absolute_difference_nt": float(np.max(np.abs(predicted[keep] - parent))),
                "rmse_against_rebuilt_truth_nt": rmse(y[keep], parent),
            }
    return result, times[keep], y[keep], predicted[keep]


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--task", choices=TASKS, required=True)
    for key in ("source", "manifest", "candidate", "out"):
        cli.add_argument("--" + key, required=True, type=Path)
    cli.add_argument("--parent-board", type=Path)
    cli.add_argument("--expected", type=Path)
    cli.add_argument("--reference-out", type=Path, help="Write a local scorer reference after exact verification")
    args = cli.parse_args()
    if args.reference_out and not args.expected:
        cli.error("--reference-out requires the registered --expected report")
    if args.reference_out and (args.reference_out.exists() or args.reference_out.resolve() == args.out.resolve()):
        cli.error("--reference-out needs a fresh path distinct from --out")
    report, issue, labels, predictions = rebuild(args)
    if args.expected:
        expected = json.loads(args.expected.read_bytes())
        exact_keys = ("task", "lead_hours", "baseline", "r2_n", "scope_n", "n", "coverage", "issue_sha256", "target_sha256")
        if any(report[key] != expected[key] for key in exact_keys):
            raise ValueError("Public subset labels or coverage differ from the verification receipt")
        if abs(report["rmse_nt"] - expected["rmse_nt"]) > 1e-9:
            raise ValueError("Pooled RMSE differs from the verification receipt")
        for year, values in report["folds"].items():
            other = expected["folds"][year]
            for key in ("test_n", "fit_n", "fit_issue_sha256"):
                if values[key] != other[key]:
                    raise ValueError(f"Frozen public fold membership differs in {year}")
            if values["test_n"] and abs(values["rmse_nt"] - other["rmse_nt"]) > 1e-9:
                raise ValueError(f"RMSE differs from the verification receipt in {year}")
        if args.reference_out and report["prediction_sha256"] != expected["prediction_sha256"]:
            raise ValueError("Registered per-origin baseline differs. Use the pinned inference environment for scoring.")
    if args.reference_out:
        with args.reference_out.open("xb") as artifact:
            np.savez_compressed(artifact, task=np.array(args.task), issue_ns=issue.astype("<i8"),
                                truth_nt=labels.astype("<f8"), baseline_nt=predictions.astype("<f8"))
    with args.out.open("x", encoding="utf-8") as output:
        json.dump(report, output, indent=2, allow_nan=False)
        output.write("\n")
    print(report["task"], report["n"], report["rmse_nt"], report.get("parent_r2_on_same_origins", {}))


if __name__ == "__main__":
    main()
