"""Run the frozen D2 tree on complete and partial scalar windows without test labels."""

from argparse import ArgumentParser
import csv
from hashlib import sha256
from io import BytesIO, StringIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
from zipfile import ZipFile

sys.dont_write_bytecode = True

import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits


TASK = "c2_dst24"
START = "2023-01-01T00:00:00Z"
STOP = "2025-12-31T00:00:00Z"
YEARS = (2023, 2024, 2025)
LEAD = 24
EXPECTED_ROWS = {"grid": 8760, "hourly": 26280}
FIELDS = ("issue_utc", "strict_tree", "native_tree", "latest_dst", "missing_cells")
ARTIFACTS = ("grid.csv", "hourly.csv", "surya.csv", "receipt.json")
KIT_SHA = "d2a70b64d3cc59f2b371c4ef42af1bdddba33fa15a2039509c9927a7183bf9da"
MANIFEST_SHA = "9a89c168fe7cd6ef31ffc3a527ca08c7c39bad97d5e5578e0c6259703e403577"
TREE_PARAMETERS_SHA = "3a75f66276cad15dbee17a71261c54b233d383ced1234b6bb3a44069006ea08f"
SURYA_SHA = "5b59ca44d4072d543f4652c26a9af8224946bddcff27e961abee7ebcf3946d9c"


def require(status, message):
    if not status:
        raise ValueError(message)


def checked(path, expected=None):
    data = path.read_bytes()
    checksum = sha256(data).hexdigest()
    require(expected is None or expected == checksum, f"Unexpected source SHA-256 for {path.name}")
    return data, checksum


def import_public_release(kit):
    checksum_bytes, _ = checked(kit / "SHA256SUMS", KIT_SHA)
    for line in checksum_bytes.decode("utf-8").splitlines():
        checksum, name = line.split("  ", 1)
        checked(kit / name, checksum)
    r2 = kit / "r2"
    toolkit = r2 / "toolkit"
    sys.path[:0] = [str(toolkit), str(r2)]
    import rebuild_public_subset as public
    import replay as release
    from public_roster import public_rows

    require(Path(release.__file__).resolve() == toolkit / "replay.py", "The registered R2 replay module did not load")
    return public, release, public_rows, r2, toolkit


def fixed_grid(release, cadence):
    start, stop = release.clocks([START, STOP])
    return np.arange(start, stop, cadence * release.HOUR, dtype="<i8")


def verify_reference(path, public_rows_ns, expected, release):
    data, file_sha = checked(path)
    with np.load(BytesIO(data), allow_pickle=False) as reference:
        # The old archive contains a verification array. Do not access it here.
        require(reference["task"].item() == "c2", "Reference NPZ does not contain task c2")
        clocks = reference["issue_ns"]
        forecast = reference["baseline_nt"]
    require(np.array_equal(clocks, public_rows_ns) and forecast.shape == (8055,), "The original public roster has changed")
    require(np.isfinite(forecast).all() and release.array_hash(forecast, "<f8") == expected["prediction_sha256"],
            "The stored reference forecasts do not match the published values")
    return forecast, file_sha


def latest_dst(source, times, original_column, release):
    from alphasolar.data import omni

    spans = []
    for year in (2022, *YEARS):
        parsed = omni._parse_file(source / "omni" / f"omni2_{year}.dat")
        spans.append(parsed["dst"])
    series = pd.concat(spans, verify_integrity=True)
    historical_times = pd.to_datetime(times - 2 * release.HOUR, unit="ns", utc=True)
    previous = series.reindex(historical_times).to_numpy(dtype=np.float64)
    require(np.array_equal(previous, original_column, equal_nan=True), "The lag-0 Dst differs from the independent -2 h lookup")
    return previous


def predict_roster(model, x, issues, year, release, native, strict):
    split = release.year_of(issues) == year
    selected = x[split]
    complete = np.isfinite(selected).all(axis=1)
    predicted = model.predict(selected).astype(np.float64)
    strict_values = model.predict(selected[complete]).astype(np.float64)
    require(np.isfinite(predicted).all(), f"Native missing routing produced a nonfinite forecast in {year}")
    require(np.array_equal(predicted[complete], strict_values), f"Strict and native routes disagree on complete rows in {year}")
    native[split] = predicted
    selected_strict = np.full(len(selected), np.nan)
    selected_strict[complete] = strict_values
    strict[split] = selected_strict


def format_number(value):
    return repr(float(value)) if np.isfinite(value) else ""


def timestamps(clocks):
    # R2 clocks are int64 nanoseconds since the Unix epoch.
    instants = clocks.astype("datetime64[ns]")
    require(np.array_equal(instants.astype("datetime64[h]").astype("datetime64[ns]"), instants),
            "Non-hourly UTC issue")
    return [f"{stamp}Z" for stamp in instants.astype("datetime64[s]").astype(str)]


def emission(path, issues, strict, native, dst, missing):
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(FIELDS)
        writer.writerows((issue, format_number(a), format_number(b), format_number(value), int(gaps))
                         for issue, a, b, value, gaps in zip(timestamps(issues), strict, native, dst, missing))
    with path.open(encoding="utf-8", newline="") as stream:
        reader = csv.reader(stream, strict=True)
        require(tuple(next(reader, ())) == FIELDS, "Emission header changed")
        rows = list(reader)
    require([row[0] for row in rows] == timestamps(issues), "The emitted issue order differs from the fixed roster")
    data = np.array([[float(value) if value else np.nan for value in row[1:]] for row in rows])
    require(np.array_equal(data, np.column_stack((strict, native, dst, missing)), equal_nan=True),
            "The emitted numeric values do not roundtrip")
    return {"issued_rows": len(issues), "strict_tree_issued": int(np.isfinite(strict).sum()),
            "native_tree_issued": int(np.isfinite(native).sum()), "rows_with_missing_lags": int((missing > 0).sum()),
            "latest_dst_available": int(np.isfinite(dst).sum()), "no_input_rows": int((missing == 120).sum()),
            "sha256": checked(path)[1]}


def extract_surya(r2, registered, path):
    method = "surya_plus_scalar_ridge"
    info = json.loads((r2 / "predictions/prediction_manifest.json").read_bytes())["tasks"]["c2"]["methods"][method]
    require(info["n"] == 6058 and info["sha256"] == SURYA_SHA, "Surya prediction registration changed")
    raw, checksum = checked(r2 / "predictions/c2" / f"{method}.csv", SURYA_SHA)
    reader = csv.DictReader(StringIO(raw.decode("utf-8")), strict=True)
    require(tuple(reader.fieldnames or ()) == ("issue_utc", "target_utc", "prediction_nt"), "Unexpected Surya CSV schema")
    predictions = {}
    for row in reader:
        issue = row["issue_utc"]
        value = float(row["prediction_nt"])
        require(issue not in predictions and registered.get(issue) == row["target_utc"] and np.isfinite(value),
                f"Invalid frozen Surya forecast at {issue}")
        predictions[issue] = value
    require(len(predictions) == 6058, "Wrong frozen Surya issuance count")
    with path.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, lineterminator="\n")
        writer.writerow(("issue_utc", "prediction"))
        writer.writerows((issue, format_number(predictions[issue])) for issue in sorted(predictions))
    with path.open(encoding="utf-8", newline="") as stream:
        reread = {row["issue_utc"]: float(row["prediction"]) for row in csv.DictReader(stream, strict=True)}
    require(reread == predictions, "Surya CSV roundtrip mismatch")
    return {"issued_rows": len(predictions), "source_sha256": checksum, "sha256": checked(path)[1]}


def run(args, stage):
    kit = args.kit.resolve()
    public, release, public_rows, r2, toolkit = import_public_release(kit)
    path = args.omni.resolve()
    source = path.parent if path.name == "omni" else path
    require((source / "omni").is_dir(), "--omni must point to omni/ or its parent")
    manifest, _ = checked(r2 / "public_manifest.zip", MANIFEST_SHA)
    parameters = json.loads(checked(toolkit / "tree_parameters.json", TREE_PARAMETERS_SHA)[0])
    expected = json.loads((r2 / "reports/c2.json").read_bytes())
    require(expected["task"] == TASK and expected["lead_hours"] == LEAD and expected["n"] == 8055,
            "Unexpected public release scoring metadata")
    with ZipFile(BytesIO(manifest)) as bundle:
        roster, registered_issues = public_rows(bundle, "c2")
        folds = json.loads(bundle.read("folds.json"))[TASK]
        memberships = release.record_rows(bundle, "c2_training_memberships.jsonl.gz")
        options = SimpleNamespace(source=source, candidate=toolkit)
        window, training_labels, _, source_versions = public.dst_pipeline(options, bundle, release)
    require(len(registered_issues) == 8055 and release.array_hash(registered_issues, "<i8") == expected["issue_sha256"],
            "Original public issue digest changed")
    expected_forecast, ref_sha = verify_reference(args.reference, registered_issues, expected, release)
    require(source_versions["exact_omni_years"] == list(range(2010, 2026))
            and source_versions["lagged_features"][0] == "dst__dst", "Original D2 feature/observation registration changed")
    panels = {name: fixed_grid(release, delta) for name, delta in (("grid", 3), ("hourly", 1))}
    inputs = {name: window(issues) for name, issues in panels.items()}
    require(all((len(panels[name]), inputs[name].shape) == (n, (n, 120)) for name, n in EXPECTED_ROWS.items()),
            "Unexpected fixed issue grid or feature width")
    require(all(not np.isinf(values).any() for values in inputs.values()), "Unexpected infinite scalar feature")
    require(np.array_equal(panels["grid"], panels["hourly"][::3])
            and np.array_equal(inputs["grid"], inputs["hourly"][::3], equal_nan=True), "3h and 1h scalar windows differ on overlap")
    d2_lag0 = latest_dst(source, panels["hourly"], inputs["hourly"][:, 0], release)
    strict = {name: np.full(len(issues), np.nan) for name, issues in panels.items()}
    native = {name: np.full(len(issues), np.nan) for name, issues in panels.items()}
    training = {}
    for year in YEARS:
        year_key = str(year)
        train = release.clocks(row["issue_utc"] for row in memberships if year in row["tree_fit_years"])
        cutoff = release.clocks([folds[year_key]["fit_cutoff_utc"]])[0]
        train_sha = release.array_hash(train, "<i8")
        require(np.all(np.diff(train) > 0) and np.all(train + (LEAD + 2) * release.HOUR < cutoff),
                f"Registration or label deadline violated for {year}")
        require(len(train) == expected["folds"][year_key]["fit_n"] == folds[year_key]["legacy_scalar_fit_n"]
                and train_sha == expected["folds"][year_key]["fit_issue_sha256"]
                == folds[year_key]["reconstructed_tree_fit_issue_ns_sha256"], f"Frozen tree training roster changed for {year}")
        x, y = window(train), training_labels(train)
        require(np.isfinite(x).all() and np.isfinite(y).all(), f"Missing frozen training row in {year}; no rows are amended")
        with threadpool_limits(limits=2):
            estimator = HistGradientBoostingRegressor(**parameters).fit(x, y)
            for name, clocks in panels.items():
                predict_roster(estimator, inputs[name], clocks, year, release, native[name], strict[name])
        training[year_key] = {"training_issues": len(train), "training_issue_sha256": train_sha,
                              "training_scalar_sha256": release.array_hash(x, "<f4"),
                              "training_target_sha256": release.array_hash(y, "<f8"),
                              "fit_cutoff_utc": folds[year_key]["fit_cutoff_utc"],
                              "last_train_issue_utc": timestamps(train[-1:])[0],
                              "last_train_target_ready_utc": timestamps(train[-1:] + 26 * release.HOUR)[0],
                              "registered_replay_test_n": int((release.year_of(registered_issues) == year).sum())}

    locations = np.searchsorted(panels["grid"], registered_issues)
    require((locations < len(panels["grid"])).all() and np.array_equal(panels["grid"][locations], registered_issues),
            "The old public issues are outside the new fixed grid")
    parity = strict["grid"][locations]
    require(np.array_equal(parity, expected_forecast)
            and release.array_hash(parity, "<f8") == expected["prediction_sha256"], "The 8055 original tree predictions did not reproduce")
    require(all(np.array_equal(arm["grid"], arm["hourly"][::3], equal_nan=True) for arm in (strict, native)),
            "Independent 3h and 1h prediction passes disagree on overlap")
    missing = {name: np.count_nonzero(np.isnan(matrix), axis=1) for name, matrix in inputs.items()}
    require(all(np.array_equal(np.isnan(strict[name]), gaps > 0) for name, gaps in missing.items()),
            "The strict tree did not preserve the complete-input issuance mask")

    board = {name: emission(stage / f"{name}.csv", issues, strict[name], native[name],
                            d2_lag0[::3] if name == "grid" else d2_lag0, missing[name]) for name, issues in panels.items()}
    board["surya"] = extract_surya(r2, {row["issue_utc"]: row["target_hour_start_utc"] for row in roster}, stage / "surya.csv")
    receipt = {"task": TASK, "lead_hours": LEAD, "issue_start_utc_inclusive": START, "issue_stop_utc_exclusive": STOP,
               "reference_kit_sha256s_sha256": KIT_SHA, "public_manifest_sha256": MANIFEST_SHA,
               "tree_parameters_sha256": TREE_PARAMETERS_SHA, "original_reference_npz_sha256": ref_sha,
               "runtime": {"python": sys.version.split()[0], "numpy": np.__version__, "sklearn": sklearn.__version__},
               "tree_fit_count": len(training), "folds": training, "source": source_versions,
               "latest_dst_clock": "Value at issue minus two hours; blank if absent",
               "test_verification_values_used": False, "original_registered_predictions_matched": len(parity),
               "original_registered_predictions_sha256": release.array_hash(parity, "<f8"),
               "maximum_original_prediction_error_nt": float(np.max(abs(parity - expected_forecast))),
               "independent_hourly_overlap_exact": True, "output": board}
    with (stage / "receipt.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(receipt, stream, indent=2, allow_nan=False)
        stream.write("\n")
    return receipt


def main():
    parser = ArgumentParser(description=__doc__)
    for option in ("kit", "omni", "reference", "out"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    out = args.out.resolve()
    if any((out / name).exists() for name in ARTIFACTS):
        parser.error("Choose an output directory without prior forecast files")
    out.mkdir(exist_ok=True, parents=True)
    stage = out / ".staged"
    stage.mkdir()
    try:
        receipt = run(args, stage)
        for file in ARTIFACTS:
            (stage / file).rename(out / file)
    except (ValueError, OSError, KeyError, TypeError, FloatingPointError) as error:
        for file in stage.iterdir():
            file.unlink()
        parser.error(str(error))
    finally:
        stage.rmdir()
    print(json.dumps(receipt["output"], indent=2))


if __name__ == "__main__":
    main()
