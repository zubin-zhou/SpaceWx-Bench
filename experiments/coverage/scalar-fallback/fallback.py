"""Score a pre-specified scalar fallback on the full historical origin roster."""
import argparse
import json
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

def evaluate(kit, run):
    sys.path.insert(0, str(kit.resolve()))
    import benchmark
    import score_submission as native
    import numpy as np
    benchmark.verify()
    results = []
    for task in ("c1", "c2"):
        with ZipFile(kit / "r2/public_manifest.zip") as manifest:
            roster, issues = native.public_rows(manifest, task)
        truth, baseline = native.load_reference(
            run / "r2/references" / (task + "_reference.npz"), task, issues,
            kit / "r2/reports" / (task + ".json"))
        source = kit / "r2/predictions" / task / "surya_plus_scalar_ridge.csv"
        submitted = native.load_submission(source, roster)
        available = np.isfinite(submitted)
        routed = np.where(available, submitted, baseline)
        with TemporaryDirectory() as temp:
            csv_path = Path(temp) / "fallback.csv"
            benchmark.write(csv_path, benchmark.FIELDS, (
                (row["issue_utc"], row["target_hour_start_utc"], float(value))
                for row, value in zip(roster, routed)))
            score = benchmark.score(run, task, csv_path)
        covered = ((submitted[available] - truth[available]) ** 2 -
                   (baseline[available] - truth[available]) ** 2).mean()
        fraction = float(available.mean())
        difference = score["rmse"] ** 2 - score["matched_reference"] ** 2
        if abs(difference - fraction * covered) > 1e-10:
            raise ValueError("Full-roster MSE decomposition failed")
        results.append(dict(surya_n=int(available.sum()), fallback_n=int((~available).sum()),
                            mse_delta_full=difference, mse_delta_available=float(covered),
                            source_sha256=benchmark.digest(source), **score))
    return results

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    for name in ("kit", "run", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    results = evaluate(args.kit, args.run)
    with args.out.open("x", encoding="utf8") as stream:
        json.dump(results, stream, indent=2, allow_nan=False)
        stream.write("\n")
