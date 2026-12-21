"""Build the preregistered MagNet panel and test coverage without fitting or scoring."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import zipfile

import numpy as np
import pandas as pd


HERE = Path(__file__).resolve().parent
FIELDS = ["speed", "density", "bt", "bz_gsm", "temperature"]
BLOCK_HOURS = 27 * 24
TEST_BLOCKS = 39
FIRST_ISSUE_HOUR = 6
LAST_TRAIN_LABEL_KEY = 684 * 24 - 2  # Final 23:00 UTC key closes at 00:00:30.
ARCHIVES = {
    "public": "3f9b3ef7fa405dc67ab0f7b50a1736f9",
    "private": "ed5cdc66cf63608490e00e3166180811",
}
LOCKED_PROTOCOLS = {
    "protocol.md": "870718df4b0abcfb2fcce196863245ed4911918944ddab134efaf2bfffb703ba",
    "overlap_addendum.md": "aed666a3d26377456c17c8be942b1d6c71f5368dd4a24af21c9c85332ef6ba5e",
    "window_binding.md": "a981de1521fa97d4a43cd5dac8d870e31b53983dd1d33144e6e2c13987eaa986",
}


def hashes(path):
    md5 = hashlib.md5()
    sha256 = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b""):
            md5.update(chunk)
            sha256.update(chunk)
    return {"md5": md5.hexdigest(), "sha256": sha256.hexdigest(), "bytes": path.stat().st_size}


def keys_of(series, unit):
    nanos = pd.to_timedelta(series, errors="raise").to_numpy(dtype="timedelta64[ns]").astype(np.int64)
    unit_ns = {"minute": 60, "hour": 3600}[unit] * 1_000_000_000
    if np.any(nanos < 0) or np.any(nanos % unit_ns):
        raise ValueError(f"Non-integer or negative {unit} relative key")
    return nanos // unit_ns


def exact_rows(left, right):
    return np.all((left == right) | (np.isnan(left) & np.isnan(right)))


def read_period(archive_path, prefix, period, n_hours, official_hours):
    minute_values = np.full((n_hours * 60, len(FIELDS)), np.nan)
    minute_seen = np.zeros(len(minute_values), dtype=bool)
    matched_period_rows = 0
    with zipfile.ZipFile(archive_path) as archive:
        cols = ["period", "timedelta", *FIELDS]
        with archive.open(f"{prefix}/solar_wind.csv") as stream:
            for chunk in pd.read_csv(stream, usecols=cols, chunksize=200_000, dtype={"period": str, "timedelta": str, **{name: float for name in FIELDS}}):
                chunk = chunk[chunk["period"] == period]
                if chunk.empty:
                    continue
                matched_period_rows += len(chunk)
                keys = keys_of(chunk["timedelta"], "minute")
                if np.any(keys >= official_hours * 60):
                    raise ValueError(f"Minute key crosses the registered {period} boundary")
                in_scope = keys < len(minute_values)
                keys = keys[in_scope]
                values = chunk[FIELDS].to_numpy()[in_scope]
                if len(np.unique(keys)) != len(keys):
                    first = {}
                    for index, key in enumerate(keys):
                        previous = first.setdefault(key, index)
                        if previous != index and not exact_rows(values[previous], values[index]):
                            raise ValueError(f"Conflicting minute key: {period} {int(key)}")
                seen = minute_seen[keys]
                if np.any(seen) and not exact_rows(minute_values[keys[seen]], values[seen]):
                    raise ValueError(f"Conflicting source rows for {period}")
                minute_seen[keys] = True
                minute_values[keys] = values

        with archive.open(f"{prefix}/dst_labels.csv") as stream:
            raw = pd.read_csv(stream, dtype={"period": str, "timedelta": str, "dst": float})
    raw = raw[raw["period"] == period].copy()
    raw["key"] = keys_of(raw["timedelta"], "hour")
    labels = np.full(official_hours, np.nan)
    if np.any(raw["key"] >= len(labels)):
        raise ValueError(f"Label key crosses the registered {period} boundary")
    for key, values in raw[raw.duplicated(subset="key", keep=False)].groupby("key")["dst"]:
        numeric = values.to_numpy()
        if not exact_rows(numeric, numeric[0]):
            raise ValueError(f"Conflicting hourly label key: {period} {key}")
    labels[raw["key"].to_numpy()] = raw["dst"].to_numpy()

    hourly = minute_values.reshape(n_hours, 60, len(FIELDS))
    finite = np.isfinite(hourly)
    counts = finite.sum(axis=1)
    sums = np.where(finite, hourly, 0.0).sum(axis=1)
    means = np.divide(sums, counts, out=np.full_like(sums, np.nan), where=counts > 0)
    joint_good = finite.all(axis=2).sum(axis=1) >= 45
    stats = {"archive_period_minute_rows": matched_period_rows, "unique_scope_minute_rows": int(minute_seen.sum()),
             "archive_period_target_rows": len(raw)}
    return means, counts, joint_good, labels, stats


def make_panel(period, original_hours, start, stop, archive, prefix):
    means, counts, good, labels, stats = read_period(archive, prefix, period, stop, original_hours)
    hour = np.arange(start, stop, dtype=np.int32)
    window = hour[:, None] - np.arange(6, 0, -1)
    strict = good[window].all(axis=1)
    target = labels[hour + 1]
    feature = np.stack([means[window], counts[window]], axis=3)
    blocks = hour // BLOCK_HOURS
    return hour, blocks, feature, strict, target, stats


def coverage(strict, labels):
    truth = np.isfinite(labels)
    return {"scheduled": len(strict), "strict_issued": int(strict.sum()), "finite_truth": int(truth.sum()),
            "paired": int((strict & truth).sum()), "truth_without_strict": int((~strict & truth).sum())}


def verify_label_provenance(path, public):
    provenance = json.loads(path.read_text(encoding="utf-8"))
    if (provenance.get("status") != "passed" or provenance.get("fit_cutoff") != "2001-06-01T00:00:00+00:00"
            or provenance.get("identical_hours") != 16_416 or provenance.get("mismatch_count") != 0
            or provenance.get("shared_hours") != 16_416 or provenance.get("missing_magnet_hour_count") != 0
            or provenance.get("training_labels_start") != "1998-02-16T00:00:00+00:00"
            or provenance.get("training_labels_end_exclusive") != "2000-01-01T00:00:00+00:00"):
        raise ValueError("Training label version has no passing provenance for the locked fit cutoff")
    with zipfile.ZipFile(public) as archive:
        label_sha = hashlib.sha256(archive.read("public/dst_labels.csv")).hexdigest()
    if label_sha != provenance["zenodo_public_archive"]["label_member_sha256"]:
        raise ValueError("Full public archive uses different training labels from the provenance check")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("public", type=Path)
    parser.add_argument("private", type=Path)
    parser.add_argument("provenance", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    for path in (args.public, args.private, args.provenance):
        if not path.is_file():
            raise FileNotFoundError(path)
    if any(hashes(HERE / name)["sha256"] != locked_sha for name, locked_sha in LOCKED_PROTOCOLS.items()):
        raise ValueError("A registered protocol or addendum has changed")
    verified = {prefix: hashes(getattr(args, prefix)) for prefix in ARCHIVES}
    if any(info["md5"] != ARCHIVES[prefix] for prefix, info in verified.items()):
        raise ValueError("An input archive differs from the registered Zenodo artifact")
    verify_label_provenance(args.provenance, args.public)
    train_hour, _, train, train_strict, train_y, train_stats = make_panel(
        "train_a", 1201 * 24, FIRST_ISSUE_HOUR, LAST_TRAIN_LABEL_KEY, args.public, "public"
    )
    test_hour, block, test, strict, truth, test_stats = make_panel(
        "test_a", 1065 * 24, FIRST_ISSUE_HOUR, TEST_BLOCKS * BLOCK_HOURS, args.private, "private"
    )
    train_masks = coverage(train_strict, train_y)
    test_masks = coverage(strict, truth)
    groups = [dict(block=i + 1, **coverage(strict[block == i], truth[block == i])) for i in range(TEST_BLOCKS)]
    gates = {
        "train_pair_count_at_least_1000": train_masks["paired"] >= 1000,
        "test_pair_count_at_least_100": test_masks["paired"] >= 100,
        "test_unissued_truth_at_least_100": test_masks["truth_without_strict"] >= 100,
        "test_pairs_in_at_least_6_blocks": sum(item["paired"] > 0 for item in groups) >= 6,
        "test_unissued_truth_in_at_least_6_blocks": sum(item["truth_without_strict"] > 0 for item in groups) >= 6,
        "at_least_12_blocks_75_percent_truth": sum(item["finite_truth"] * 4 >= item["scheduled"] * 3 for item in groups) >= 12,
    }
    args.out.mkdir(parents=True)
    manifest = {
        "status": "coverage_pass" if all(gates.values()) else "stopped_coverage_gate",
        "screened_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "registered_protocol_sha256": hashes(HERE / "protocol.md")["sha256"],
        "overlap_sensitivity_sha256": hashes(HERE / "overlap_addendum.md")["sha256"],
        "window_binding_sha256": hashes(HERE / "window_binding.md")["sha256"],
        "training_label_provenance_sha256": hashes(args.provenance)["sha256"],
        "verified_zenodo_archives": verified,
        "training_final_origin_excluded_after_physical_window_check": "1999-12-31T22:00:00Z",
        "features": FIELDS,
        "training": dict(**train_masks, **train_stats),
        "test_a": dict(**test_masks, **test_stats),
        "groups": groups,
        "gates": gates,
    }
    if all(gates.values()):
        np.savez_compressed(args.out / "train.npz", issue_hour=train_hour, features=train, strict=train_strict, target=train_y)
        np.savez_compressed(args.out / "test.npz", issue_hour=test_hour, block=block, features=test, strict=strict)
        np.savez_compressed(args.out / "truth.npz", issue_hour=test_hour, target=truth)
        manifest["panel_sha256"] = {name: hashes(args.out / name)["sha256"] for name in ("train.npz", "test.npz", "truth.npz")}
    (args.out / "screen.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"status": manifest["status"], "training": train_masks, "test_a": test_masks, "gates": gates}))


if __name__ == "__main__":
    main()
