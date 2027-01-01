"""Score an arbitrary prediction CSV on the verified AlphaSolar public task."""

from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import json
import math
from pathlib import Path
from zipfile import ZipFile

import numpy as np

from manifest_gate import verify_manifest
from public_roster import TASKS, public_rows
from statistics_paired import DAY, c1_draws, c2_draws, summarize, year_start


FIELDS = ("issue_utc", "target_utc", "prediction_nt")


def digest(values, dtype):
    return sha256(np.asarray(values, dtype=dtype).tobytes()).hexdigest()


def load_reference(path, task, issues, expected_path):
    expected = json.loads(expected_path.read_bytes())
    name, baseline, lead = TASKS[task]
    if (expected["task"], expected["baseline"], expected["lead_hours"], expected["n"]) != (
            name, baseline, lead, len(issues)):
        raise ValueError("Verification report is for a different task or public roster")
    with np.load(path, allow_pickle=False) as reference:
        if set(reference.files) != {"task", "issue_ns", "truth_nt", "baseline_nt"} or reference["task"].item() != task:
            raise ValueError("Reference schema or task differs; run the verified baseline rebuild")
        clock, truth, anchor = (reference[name] for name in ("issue_ns", "truth_nt", "baseline_nt"))
    if (not np.array_equal(clock, issues) or truth.shape != issues.shape or anchor.shape != issues.shape
            or not np.isfinite(truth).all() or not np.isfinite(anchor).all()):
        raise ValueError("Reference origins or values differ from the public task")
    for field, values, dtype in (("issue", clock, "<i8"), ("target", truth, "<f8"), ("prediction", anchor, "<f8")):
        if digest(values, dtype) != expected[f"{field}_sha256"]:
            raise ValueError(f"Registered {field} checksum differs; rebuild the local reference")
    return truth, anchor


def load_submission(path, rows):
    lookup = {row["issue_utc"]: index for index, row in enumerate(rows)}
    values = np.full(len(rows), np.nan)
    with path.open(newline="", encoding="utf-8-sig") as file:
        reader = csv.reader(file, strict=True)
        if tuple(next(reader, ())) != FIELDS:
            raise ValueError(f"CSV header must be {','.join(FIELDS)}")
        for line, row in enumerate(reader, 2):
            if len(row) != len(FIELDS):
                raise ValueError(f"CSV row {line}: expected three fields")
            issue, target, raw = row
            if issue not in lookup:
                raise ValueError(f"CSV row {line}: unregistered UTC issue {issue!r}")
            i = lookup[issue]
            if target != rows[i]["target_hour_start_utc"]:
                raise ValueError(f"CSV row {line}: verifying hour differs from the registered horizon")
            if np.isfinite(values[i]):
                raise ValueError(f"CSV row {line}: duplicate issue {issue}")
            estimate = float(raw)
            if not math.isfinite(estimate):
                raise ValueError(f"CSV row {line}: prediction_nt must be finite")
            values[i] = estimate
    if np.isnan(values).all():
        raise ValueError("CSV contains no registered predictions")
    return values


def coverage(rows):
    return {
        "n": len(rows),
        "by_issue_year": dict(Counter(row["issue_utc"][:4] for row in rows)),
        "by_issue_speed_km_s": dict(Counter(row["issue_speed_bin_km_s"] for row in rows)),
        "carrington_rotations": len({row["carrington_rotation"] for row in rows
                                    if row["carrington_rotation"] is not None}),
        "associated_dst_episodes": len({row["dst_storm_episode_start_at_target_utc"] for row in rows
                                        if row["dst_storm_episode_start_at_target_utc"]}),
    }


def comparisons(task, issues, truth, anchor, pred):
    years = issues.astype("datetime64[ns]").astype("datetime64[Y]").astype(int) + 1970
    masks = {int(year): years == year for year in np.unique(years)}
    calendar = 27 if task == "c1" else 28
    with np.errstate(over="raise", invalid="raise"):
        errors = np.square(np.column_stack((pred, anchor)) - truth[:, None])
        draws = (c1_draws if task == "c1" else c2_draws)(issues, errors, masks)
    blocks = {year: len(np.unique((issues[mask] - year_start(year)) // (calendar * DAY)))
              for year, mask in masks.items()}
    output = {}
    for name, selected_years in {"pooled": list(masks), **{str(y): [y] for y in masks}}.items():
        mask = np.isin(years, selected_years)
        occupied = sum(blocks[year] for year in selected_years)
        if occupied < 2:
            rmse = np.sqrt(errors[mask].mean(axis=0))
            result = {"n": int(mask.sum()), "rmse_nt": dict(zip(("submission", "baseline"), rmse.tolist())),
                      "contrasts": {"submission_minus_baseline": {"delta_rmse_nt": float(rmse[0] - rmse[1]),
                                                                  "paired_intervals": {}}}}
        else:
            totals = {method: sum(draws[year][method] for year in selected_years)
                      for method in draws[selected_years[0]]}
            result = summarize(errors[mask], ["submission", "baseline"],
                               {"submission_minus_baseline": ("submission", "baseline")}, totals)
        result["occupied_calendar_blocks"] = occupied
        result["interval_status"] = "computed" if occupied >= 2 else "insufficient_calendar_blocks"
        output[name] = result
    return output


def score(args):
    verify_manifest(args.manifest)
    with ZipFile(args.manifest) as manifest:
        rows, issues = public_rows(manifest, args.task)
    expected = args.expected or Path(__file__).resolve().parent / "reports" / f"{args.task}.json"
    truth, anchor = load_reference(args.reference, args.task, issues, expected)
    pred = load_submission(args.submission, rows)
    keep = np.isfinite(pred)
    if args.require_full and not keep.all():
        raise ValueError(f"Full coverage requested; {int((~keep).sum())} registered issues are absent")
    kept_rows = [row for row, included in zip(rows, keep) if included]
    _, baseline, lead = TASKS[args.task]
    return {
        "task": args.task, "lead_hours": lead, "baseline": baseline, "scope": "public historical archive replay",
        "submission_sha256": sha256(args.submission.read_bytes()).hexdigest(),
        "paired_issues_sha256": digest(issues[keep], "<i8"),
        "eligible_coverage": coverage(rows), "submitted_coverage": coverage(kept_rows),
        "missing_origin_n": int((~keep).sum()), "coverage_fraction": float(keep.mean()),
        "registered_baseline_full_rmse_nt": float(np.sqrt(np.mean(np.square(anchor - truth)))),
        "scores": comparisons(args.task, issues[keep], truth[keep], anchor[keep], pred[keep]),
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--task", required=True, choices=TASKS)
    for key in ("manifest", "reference", "submission", "out"):
        parser.add_argument("--" + key, required=True, type=Path)
    parser.add_argument("--expected", type=Path)
    parser.add_argument("--require-full", action="store_true")
    args = parser.parse_args()
    try:
        result = score(args)
        contents = json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
        with args.out.open("x", encoding="utf-8") as output:
            output.write(contents)
    except (ValueError, OverflowError, OSError, FloatingPointError, csv.Error) as error:
        parser.error(str(error))
    print(f"{args.task}: {result['submitted_coverage']['n']}/{result['eligible_coverage']['n']} matched")


if __name__ == "__main__":
    main()
