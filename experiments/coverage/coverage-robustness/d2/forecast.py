"""Reconstruct complete training folds and produce one causal Dst-only submission."""
import csv
import gzip
import io
import json
from collections import deque
from hashlib import sha256
from zipfile import ZipFile

import numpy as np
from sklearn.linear_model import Ridge
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


MANIFEST = "9a89c168fe7cd6ef31ffc3a527ca08c7c39bad97d5e5578e0c6259703e403577"
FILES = {
    "inputs/issues.csv": "eb8e3f48354de3f9b26d86251268b65f096238d9e92cdae25cf5c4d48581042f",
    "inputs/features.csv": "fcb04343cccf74cd8ae94df9321cd0270317cde13991e427b61fe0e3ba4be5e6",
    "inputs/features_warmup.csv": "32dd2e81aa43012402d0b34691e287d8910f01147221f09d3b96cf6ab4b88972",
}
YEARS = (2023, 2024, 2025)
HOUR = 3600 * 10**9
ZERO = np.datetime64("2010-01-01T00", "h").astype(int)


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def array_digest(values, dtype):
    return sha256(np.ascontiguousarray(values, dtype=dtype).tobytes()).hexdigest()


def hour(utc):
    check(utc.endswith(":00:00Z"), "Expected UTC hour")
    return int(np.datetime64(utc[:-1], "h").astype(int)) - ZERO


def read_csv(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def get_source(folder, inventory):
    years = []
    for year in range(2010, 2026):
        path = folder / f"omni2_{year}.dat"
        blob = path.read_bytes()
        check(sha256(blob).hexdigest() == inventory[year], f"Changed OMNI2 {year}")
        # Channel order used by the original Dst tree. Only column 40 reaches Ridge.
        data = np.loadtxt(io.BytesIO(blob), usecols=(0, 1, 2, 40, 24, 23, 16, 8))
        n = hour(f"{year+1}-01-01T00:00:00Z") - hour(f"{year}-01-01T00:00:00Z")
        t = np.arange(n)
        check(len(data) == n and np.all(data[:, 0] == year)
              and np.array_equal(data[:, 1], t // 24 + 1) and np.array_equal(data[:, 2], t % 24),
              f"Missing, repeated or unordered source hour in {year}")
        x = data[:, 3:]
        x[x == np.array([99999, 9999, 999.9, 999.9, 999.9])] = np.nan
        # Match the reference parser's representation of signed zero.
        x[x == 0.] = 0.
        years.append(x)
    return np.concatenate(years)


def fit(run):
    manifest = run / "kit/r2/public_manifest.zip"
    check(digest(manifest) == MANIFEST, "Changed public roster or inventory")
    with ZipFile(manifest) as z:
        inventory = json.loads(z.read("c2_scalar_raw_file_manifest.json"))["OMNI2_and_Kyoto_Dst"]
        folds = json.loads(z.read("folds.json"))["c2_dst24"]
        membership = {y: [] for y in YEARS}
        with gzip.GzipFile(fileobj=z.open("c2_training_memberships.jsonl.gz")) as f:
            for line in f:
                row = json.loads(line)
                for y in row["tree_fit_years"]:
                    if y in membership:
                        membership[y].append(hour(row["issue_utc"]))
    d = run / "dst-grid"
    src = get_source(d / "source/omni", {r["year"]: r["sha256"] for r in inventory})
    reference = json.loads((d / "baselines/receipt.json").read_bytes())["folds"]
    fits, audits = {}, {}
    for y in YEARS:
        f, ref = folds[str(y)], reference[str(y)]
        t = np.asarray(membership[y], dtype=np.int64)
        cutoff = f["fit_cutoff_utc"]
        t_sha = array_digest((ZERO+t) * HOUR, "<i8")
        check(len(t) == f["legacy_scalar_fit_n"] == ref["training_issues"]
              and t_sha == f["reconstructed_tree_fit_issue_ns_sha256"] == ref["training_issue_sha256"],
              "Training membership mismatch")
        check(t.min() >= 25 and (np.diff(t) > 0).all() and cutoff == f"{y-1}-12-05T00:00:00Z"
              and np.all(t + 26 < hour(cutoff)), "Training clock mismatch")
        # First verify all 120 inputs against the tree replay, then discard non-Dst channels.
        lag = np.arange(2, 26)
        inputs = src[t[:, None] - lag]
        labels = src[t+24, 0]
        check(np.isfinite(inputs).all() and np.isfinite(labels).all(), "Missing training value")
        x_sha = array_digest(inputs.transpose(0, 2, 1), "<f4")
        y_sha = array_digest(labels, "<f8")
        check(x_sha == ref["training_scalar_sha256"] and y_sha == ref["training_target_sha256"],
              f"Training features or labels differ from the original fold {y}")
        x = np.ascontiguousarray(inputs[:, :, 0])
        with threadpool_limits(limits=1):
            scaler = StandardScaler().fit(x)
            xs = scaler.transform(x)
            model = Ridge(alpha=1., fit_intercept=True, solver="cholesky").fit(xs, labels)
            # Separate centered normal equations, solved using the unscaled input for prediction.
            centered = xs - xs.mean(axis=0)
            beta = np.linalg.solve(centered.T @ centered + np.eye(24), centered.T @ (labels-labels.mean()))
            ref_slope = beta / scaler.scale_
            ref_intercept = labels.mean() - x.mean(axis=0) @ ref_slope
        slope = model.coef_ / scaler.scale_
        intercept = model.intercept_ - scaler.mean_ @ slope
        fits[y] = (slope, intercept, ref_slope, ref_intercept)
        audits[str(y)] = dict(fit_cutoff_utc=cutoff, n=len(t), issue_sha256=t_sha,
                              tree_features_sha256=x_sha, target_sha256=y_sha,
                              ridge_inputs_sha256=array_digest(x, "<f8"))
    return fits, audits, src[:, 0].copy()


def stream(folder):
    for name in ("features_warmup.csv", "features.csv"):
        for row in read_csv(folder / name):
            t = hour(row["issue_utc"])
            value = float(row["dst_nt"])
            check(hour(row["source_hour_utc"]) == t-2 and row["dst_nt_missing"] == "0"
                  and np.isfinite(value), "Invalid lag clock or missing Dst")
            yield t, value


def generate(issues, data, fits):
    """Consume the hourly stream only up to the issue being forecast."""
    data = iter(data)
    buffer = deque(maxlen=24)
    clock = hour("2023-01-01T00:00:00Z") - 24
    for i, row in enumerate(issues):
        t, year = hour(row["issue_utc"]), int(row["fold"])
        check(t == hour("2023-01-01T00:00:00Z") + 3*i and year == int(row["issue_utc"][:4])
              and hour(row["target_utc"]) == t+24, "Wrong schedule or lead")
        while clock < t:
            stamp, value = next(data)
            check(stamp == clock+1, "Missing or unordered feature")
            buffer.appendleft(value)
            clock = stamp
        slope, intercept, *_ = fits[year]
        value = np.dot(slope, buffer) + intercept
        check(len(buffer) == 24 and np.isfinite(value), "No legal Ridge forecast")
        yield row["issue_utc"], row["target_utc"], float(value)


def make(run, destination):
    d = run / "dst-grid"
    for n, h in FILES.items():
        check(digest(d / n) == h, f"Changed input {n}")
    fits, audit, dst = fit(run)
    issues = list(read_csv(d / "inputs/issues.csv"))
    forecasts = list(generate(issues, stream(d / "inputs"), fits))
    check(len(forecasts) == 8760, "Incomplete schedule")
    with destination.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(["issue_utc", "target_utc", "prediction"])
        w.writerows(forecasts)
    # Rebuild predictions from raw Dst lookup, independently of the streamed features.
    error = 0.
    for issue, _, value in forecasts:
        t, year = hour(issue), int(issue[:4])
        _, _, slope, intercept = fits[year]
        other = float(slope @ dst[t-np.arange(2, 26)] + intercept)
        check(np.isfinite(other), "Nonfinite independent forecast")
        error = max(error, abs(value-other))
    check(error < 1e-8, "Linear prediction mismatch")
    return fits, issues, forecasts, audit, error
