"""Reproduce the external Ap scores using only squared errors and eligibility."""

import argparse
import csv
import json
from collections import Counter, defaultdict
from datetime import date
from hashlib import sha256
from math import isclose
from pathlib import Path

import numpy as np


DEADLINES = ("2345", "midnight")
REPEATS = 10_000
CONTRASTS = (
    "own_support_difference",
    "paired_difference",
    "reference_support_difference",
    "fixed_fallback_difference",
)


def load_panel(path):
    panels = {deadline: [] for deadline in DEADLINES}
    with path.open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream):
            available = row["available"] == "1"
            panels[row["deadline"]].append(
                (
                    date.fromisoformat(row["target_day"]),
                    row["storm"] == "1",
                    available,
                    int(row["noaa_squared_error"]),
                    int(row["aswfc_squared_error"]) if available else 0,
                )
            )
    for rows in panels.values():
        days = [row[0] for row in rows]
        if days != sorted(set(days)):
            raise ValueError("Each deadline requires unique dates in chronological order")
    return panels


def blocks_by_year(rows):
    years = defaultdict(lambda: defaultdict(list))
    for index, (day, *_) in enumerate(rows):
        years[day.year][(day - date(day.year, 1, 1)).days // 27].append(index)
    return years


def losses_to_scores(totals):
    count, covered, aus, common, full, fallback = np.moveaxis(totals, -1, 0)
    return np.sqrt((aus / covered, common / covered, full / count, fallback / count))


def differences(scores):
    aus, common, full, fallback = scores
    return np.stack((aus - full, aus - common, common - full, fallback - full), axis=-1)


def compare(rows):
    groups = blocks_by_year(rows)
    loss = np.array(
        [
            (1, int(available), aus, noaa * available, noaa, aus if available else noaa)
            for _, _, available, noaa, aus in rows
        ],
        dtype=np.float64,
    )
    count, covered, *_ = total = loss.sum(axis=0)
    late_blocks = sum(
        any(not rows[index][2] for index in indices)
        for blocks in groups.values()
        for indices in blocks.values()
    )
    outcome = {
        "scoring_cohort": int(count),
        "known_unavailable": int(count - covered),
        "blocks_with_known_unavailable": late_blocks,
    }
    if count - covered < 5 or late_blocks < 3 or not covered:
        return outcome | {"status": "qualification_failed"}
    generator = np.random.default_rng(841659)
    bootstrap = np.zeros((REPEATS, loss.shape[1]))
    for blocks in groups.values():
        totals = np.stack([loss[indices].sum(axis=0) for indices in blocks.values()])
        sampled = generator.integers(0, len(totals), size=(REPEATS, len(totals)))
        bootstrap += totals[sampled].sum(axis=1)
    point_scores = losses_to_scores(total)
    estimates = differences(point_scores)
    intervals = np.quantile(differences(losses_to_scores(bootstrap)), (0.025, 0.975), axis=0).T
    contrasts = {
        name: {"delta_ap": estimate, "ci95_ap": interval.tolist()}
        for name, estimate, interval in zip(CONTRASTS, estimates, intervals)
    }
    return outcome | {
        "status": "scored",
        "aswfc_covered": int(covered),
        "year_stratified_time_blocks": sum(map(len, groups.values())),
        "contrasts": contrasts,
        "rmse_ap": dict(
            zip(
                ("aswfc_available", "noaa_common", "noaa_full", "aswfc_with_noaa_fallback"),
                point_scores,
            )
        ),
    }


def mask_control(rows, generator):
    noaa = np.array([row[3] for row in rows], dtype=np.int64)
    unavailable = np.array([not row[2] for row in rows])
    recorded = np.sqrt(noaa[~unavailable].mean()) - np.sqrt(noaa.mean())
    designs = {
        "uniform": [()] * len(rows),
        "target_year": [(day.year,) for day, *_ in rows],
        "target_year_verified_storm_day": [(day.year, storm) for day, storm, *_ in rows],
    }
    outcomes = {}
    for name, strata in designs.items():
        groups = defaultdict(list)
        for index, key in enumerate(strata):
            groups[key].append(index)
        removed_counts = Counter(key for key, missing in zip(strata, unavailable) if missing)
        removed_losses = np.zeros(REPEATS, dtype=np.int64)
        for key, indices in groups.items():
            values = noaa[indices]
            count = removed_counts[key]
            if count == len(values):
                removed_losses += values.sum()
            elif count:
                for repeat in range(REPEATS):
                    removed_losses[repeat] += values[
                        generator.choice(len(values), size=count, replace=False)
                    ].sum()
        simulated = np.sqrt((noaa.sum() - removed_losses) / (~unavailable).sum()) - np.sqrt(
            noaa.mean()
        )
        outcomes[name] = {
            "mean_delta_ap": float(simulated.mean()),
            "delta_ap_p025_median_p975": np.quantile(simulated, (0.025, 0.5, 0.975)).tolist(),
            "draws_below_actual": int(np.count_nonzero(simulated < recorded - 1e-12)),
            "draws_tied_actual": int(
                np.count_nonzero(np.isclose(simulated, recorded, rtol=0, atol=1e-12))
            ),
        }
    return {"designs": outcomes}


def verify(actual, expected, location="scores"):
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(f"Keys differ at {location}")
        for key in expected:
            verify(actual[key], expected[key], f"{location}.{key}")
    elif isinstance(expected, list):
        if len(actual) != len(expected):
            raise ValueError(f"Lengths differ at {location}")
        for index, (a, e) in enumerate(zip(actual, expected)):
            verify(a, e, f"{location}[{index}]")
    elif isinstance(expected, float):
        if not isclose(actual, expected, rel_tol=0, abs_tol=1e-12):
            raise ValueError(f"Numeric mismatch at {location}: {actual} versus {expected}")
    elif actual != expected:
        raise ValueError(f"Mismatch at {location}: {actual} versus {expected}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="Write the verified result to a new file")
    parser.add_argument("--study", type=Path, required=True, help="Verified public study directory")
    args = parser.parse_args()
    expected = json.loads((args.study / "expected.json").read_bytes())
    daily = args.study / "daily_squared_errors.csv"
    if sha256(daily.read_bytes()).hexdigest() != expected.pop("daily_squared_errors_sha256"):
        raise ValueError("Input CSV differs from the registered version")
    panels = load_panel(daily)
    mask_random = np.random.default_rng(20261212)
    result = {
        "comparison": {key: compare(rows) for key, rows in panels.items()},
        "storm_day_comparison": {
            key: compare([row for row in rows if row[1]]) for key, rows in panels.items()
        },
        "equal_count_masks": {key: mask_control(rows, mask_random) for key, rows in panels.items()},
    }
    verify(result, expected)
    rendered = json.dumps(result, indent=2, allow_nan=False) + "\n"
    if args.out:
        with args.out.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(rendered)
    else:
        print(rendered, end="")


if __name__ == "__main__":
    main()
