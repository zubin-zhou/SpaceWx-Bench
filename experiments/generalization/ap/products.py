"""Verify both NOAA Ap product sensitivities using frozen score-only data."""

import argparse
import csv
import json
from collections import defaultdict
from datetime import date, timedelta
from hashlib import sha256
from math import isclose
from pathlib import Path

import numpy as np


SEED = 841659
DRAWS = 10_000
SCORE_NAMES = ("aswfc_available", "noaa_common", "noaa_full", "aswfc_with_noaa_fallback")
CONTRASTS = (
    "own_support_difference",
    "paired_difference",
    "reference_support_difference",
    "fixed_fallback_difference",
)


def draw_blocks(years, columns):
    """Sample the observed number of blocks independently within each year."""
    generator = np.random.default_rng(SEED)
    total = np.zeros(columns, dtype=np.int64)
    sampled = np.zeros((DRAWS, columns), dtype=np.int64)
    for blocks in years.values():
        values = np.asarray(blocks, dtype=np.int64)
        if (
            values.ndim != 2
            or values.shape[1] != columns
            or np.any(values < 0)
            or np.any(values[:, 0] == 0)
        ):
            raise ValueError("Invalid calendar block statistics.")
        total += values.sum(axis=0)
        index = generator.integers(0, len(values), size=(DRAWS, len(values)))
        sampled += values[index].sum(axis=1)
    return total, sampled


def calculate_score(totals):
    n, covered, aus, noaa_common, noaa_full, fallback = np.moveaxis(totals, -1, 0)
    if np.any(covered > n) or np.any(covered == 0) or np.any(noaa_common > noaa_full):
        raise ValueError("The common support totals are inconsistent.")
    scores = np.sqrt((aus / covered, noaa_common / covered, noaa_full / n, fallback / n))
    a, b, c, d = scores
    return scores, np.stack((a - c, a - b, b - c, d - c), axis=-1)


def score(years):
    count_blocks = sum(map(len, years.values()))
    known_missing_blocks = sum(row[0] > row[1] for blocks in years.values() for row in blocks)
    totals, bootstrap = draw_blocks(years, 6)
    n, covered = (int(value) for value in totals[:2])
    if n - covered < 5 or known_missing_blocks < 3:
        raise ValueError("A scores cohort fails the registered support threshold.")
    rmses, differences = calculate_score(totals)
    _, sampled_differences = calculate_score(bootstrap)
    ci = np.quantile(sampled_differences, (0.025, 0.975), axis=0).T
    return {
        "scoring_cohort": n,
        "known_unavailable": n - covered,
        "blocks_with_known_unavailable": known_missing_blocks,
        "status": "scored",
        "aswfc_covered": covered,
        "year_stratified_time_blocks": count_blocks,
        "rmse_ap": dict(zip(SCORE_NAMES, rmses.tolist())),
        "contrasts": {
            name: {"delta_ap": float(delta), "ci95_ap": interval.tolist()}
            for name, delta, interval in zip(CONTRASTS, differences, ci)
        },
    }


def policy(record):
    def difference(totals):
        n, early, midnight = np.moveaxis(totals, -1, 0)
        return np.sqrt(midnight / n) - np.sqrt(early / n)

    totals = None
    intervals = {}
    for width, years in record["shared_day_blocks"].items():
        point, draws = draw_blocks(years, 3)
        if totals is not None and not np.array_equal(totals, point):
            raise ValueError("The policies must use the same target days at every block length.")
        totals = point
        intervals[width] = np.quantile(difference(draws), (0.025, 0.975)).tolist()
    return {
        "n": int(totals[0]),
        "squared_error_saving_ap2": int(totals[1] - totals[2]),
        "combined_conflict_days_savings_ap2": record["combined_conflict_days_savings_ap2"],
        "midnight_minus_2345_rmse_ap": float(difference(totals)),
        "ci95_by_block_days": intervals,
    }


def audit_matches(path, scope):
    counts = defaultdict(lambda: [0, 0, 0])
    days = set()
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            target = date.fromisoformat(row["target_day"])
            issue_day = date.fromisoformat(row["nominal_issue_utc"][:10])
            first, triple = (
                int(row[field]) for field in ("first_day_disagrees", "three_day_disagrees")
            )
            if (
                target in days
                or target - issue_day != timedelta(days=1)
                or not 0 <= first <= triple <= 1
            ):
                raise ValueError("Invalid matched-product audit row.")
            for field in ("rsga_sha256", "daypre_sha256"):
                if len(row[field]) != 64 or len(bytes.fromhex(row[field])) != 32:
                    raise ValueError("Invalid source bulletin hash.")
            days.add(target)
            values = counts[str(target.year)]
            for index, value in enumerate((1, first, triple)):
                values[index] += value
    fields = ("matched_dates", "first_day_ap_disagreements", "three_day_ap_disagreements")
    for year, values in scope["by_target_year"].items():
        if counts[year] != [values[key] for key in fields]:
            raise ValueError(f"Matched date counts disagree for {year}.")
    if [str(min(days)), str(max(days))] != [scope["first_target"], scope["last_target"]]:
        raise ValueError("Matched archive date range disagrees.")
    matched, first, triple = (sum(values[i] for values in counts.values()) for i in range(3))
    statuses = [code for _, code in scope["month_http_statuses"]]
    if (
        any(code not in (200, 404) for code in statuses)
        or scope["daypre_listed_reports"] != scope["daypre_verified_reports"]
    ):
        raise ValueError("Unexpected archive inventory status.")
    return {
        "matched": matched,
        "first_day_disagrees": first,
        "three_day_disagrees": triple,
        "official_months": statuses.count(200),
        "official_missing_months": statuses.count(404),
        "verified_listed_reports": scope["daypre_verified_reports"],
    }


def verify(actual, expected, name):
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(f"Result keys differ at {name}.")
        for key in expected:
            verify(actual[key], expected[key], f"{name}.{key}")
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(f"Result lengths differ at {name}.")
        for index, (value, target) in enumerate(zip(actual, expected)):
            verify(value, target, f"{name}[{index}]")
    elif isinstance(expected, float):
        if not isclose(actual, expected, rel_tol=0, abs_tol=1e-12):
            raise ValueError(f"Result differs at {name}: {actual} versus {expected}.")
    elif actual != expected:
        raise ValueError(f"Result differs at {name}: {actual} versus {expected}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write to a new result file")
    parser.add_argument("--study", type=Path, required=True, help="Verified public study directory")
    args = parser.parse_args()

    def read_json(name):
        return json.loads((args.study / name).read_bytes())

    expected = read_json("expected.json")
    for name, digest in expected.pop("input_sha256").items():
        if sha256((args.study / name).read_bytes()).hexdigest() != digest:
            raise ValueError(f"The frozen input differs: {name}.")
    inputs = read_json("block_totals.json")
    result = {
        "archive": audit_matches(
            args.study / "matched_products.csv", read_json("archive_scope.json")
        ),
        "scores": {
            scenario: {deadline: score(years) for deadline, years in panel.items()}
            for scenario, panel in inputs["scores"].items()
        },
        "policies": {scenario: policy(record) for scenario, record in inputs["policies"].items()},
    }
    verify(result, expected, "Ap")
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(rendered)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
