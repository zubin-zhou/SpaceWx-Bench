"""Automated acceptance for the documented submission interface."""

from argparse import ArgumentParser
import csv
import gzip
import json
from pathlib import Path
import subprocess
import sys
from zipfile import ZipFile

import numpy as np


HERE = Path(__file__).resolve().parent


def write(path, rows):
    with path.open("x", encoding="utf-8", newline="") as output:
        csv.writer(output).writerows(rows)
    return path


def main():
    parser = ArgumentParser(description=__doc__)
    for name in ("manifest", "inputs", "out"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir()
    receipt = {}
    for task, n in (("c1", 491), ("c2", 8055)):
        expected = HERE / "reports" / f"{task}.json"
        submission = args.inputs / f"{task}_example.csv"
        reference = args.inputs / f"{task}_reference.npz"
        dest = args.out / task
        dest.mkdir()
        with submission.open(encoding="utf-8", newline="") as f:
            header, *rows = csv.reader(f)

        def case(name, source, expected_error=None, extra=(), ref=None):
            report = dest / f"{name}.json"
            invocation = [sys.executable, "-B", str(HERE / "score_submission.py"),
                          "--task", task, "--manifest", str(args.manifest), "--expected", str(expected),
                          "--reference", str(ref or reference), "--submission", str(source),
                          "--out", str(report), *extra]
            run = subprocess.run(invocation, capture_output=True, text=True, encoding="utf-8")
            if expected_error is not None:
                if run.returncode != 2 or expected_error not in run.stderr or report.exists():
                    raise ValueError(f"Expected failure for {task}/{name}: {run.stderr}")
                return {"exit": 2, "reason": expected_error}
            if run.returncode or not report.is_file():
                raise ValueError(f"Scoring failed for {task}/{name}: {run.stderr}")
            return json.loads(report.read_bytes())

        full = case("full", submission, extra=("--require-full",))
        reversed_rows = case("reversed", write(dest / "reversed.csv", [header, *reversed(rows)]))
        if full["paired_issues_sha256"] != reversed_rows["paired_issues_sha256"] or full["scores"] != reversed_rows["scores"]:
            raise ValueError(f"Scoring changed with CSV row order for {task}")
        if full["eligible_coverage"]["n"] != n or full["submitted_coverage"]["n"] != n or full["missing_origin_n"] != 0:
            raise ValueError(f"Public {task} coverage did not match the registered holdout")
        with np.load(reference, allow_pickle=False) as data:
            truth, anchor = data["truth_nt"], data["baseline_nt"]
            tampered = {key: data[key] for key in data.files}
        np.testing.assert_allclose(full["scores"]["pooled"]["rmse_nt"]["submission"],
                                   np.sqrt(np.mean((np.array([float(row[2]) for row in rows]) - truth) ** 2)),
                                   rtol=0, atol=1e-12)

        partial_path = write(dest / "partial.csv", [header, rows[0]])
        partial = case("partial", partial_path)
        pooled = partial["scores"]["pooled"]
        if partial["missing_origin_n"] != n - 1 or pooled["interval_status"] != "insufficient_calendar_blocks":
            raise ValueError(f"Partial prediction coverage was not exposed correctly for {task}")
        np.testing.assert_allclose(pooled["rmse_nt"]["baseline"], abs(truth[0] - anchor[0]), rtol=0, atol=1e-12)

        issue, target, prediction = rows[0]
        tampered["baseline_nt"][0] += 0.5
        bad_reference = dest / "tampered.npz"
        np.savez_compressed(bad_reference, **tampered)
        cases = {
            "duplicate": ([header, rows[0], rows[0]], "duplicate issue"),
            "wrong_horizon": ([header, [issue, issue, prediction]], "verifying hour differs"),
            "non_utc": ([header, [issue[:-1] + "+01:00", target, prediction]], "unregistered UTC issue"),
            "nonfinite": ([header, [issue, target, "nan"]], "prediction_nt must be finite"),
            "empty": ([header], "CSV contains no registered predictions"),
        }
        rejected = {name: case(name, write(dest / (name + ".csv"), content), error)
                    for name, (content, error) in cases.items()}
        if task == "c2":
            with ZipFile(args.manifest) as bundle:
                origin = next(row for line in gzip.decompress(bundle.read("c2_dst24_origins.jsonl.gz")).splitlines()
                              if (row := json.loads(line))["is_historical_score_member"] and row["issue_utc"][:4] == "2026")
            blocked = [origin["issue_utc"], origin["target_hour_start_utc"], prediction]
            rejected["outside_public_subset"] = case("outside_public_subset",
                write(dest / "excluded_2026.csv", [header, blocked]), "unregistered UTC issue")
        rejected["missing_when_full_required"] = case("partial_strict", partial_path, "Full coverage requested",
                                                       extra=("--require-full",))
        rejected["reference_tampered"] = case("tampered", partial_path, "Registered prediction checksum differs",
                                               ref=bad_reference)
        receipt[task] = {
            "full_n": n, "external_demo": full["scores"]["pooled"], "public_coverage": full["eligible_coverage"],
            "reversed_row_order_parity": True, "one_row_paired_baseline_parity": True,
            "negative_cases": rejected,
        }
    (args.out / "verification.json").write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n",
                                                encoding="utf-8")
    print({task: item["full_n"] for task, item in receipt.items()})


if __name__ == "__main__":
    main()
