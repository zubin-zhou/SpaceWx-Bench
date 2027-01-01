"""Compare two submissions on one registered SpaceWx-Bench release cohort."""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
import csv
from dataclasses import dataclass
from fractions import Fraction
from hashlib import sha256
from io import StringIO
import math
from pathlib import Path
from zipfile import BadZipFile, ZipFile

import numpy as np

from score import REGISTERED_TASKS, TASK_ALIASES, INPUT_GRID
from benchmark import FIELDS, VERSION, save, utc
import score_submission as r2


ROOT = Path(__file__).resolve().parent
QC_KMS = (125.0, 1000.0)
D3_PANEL_SHA256 = {
    "daily_roster.csv": "23706b494d62ed3fa07732917763151ce2d57493fde9adb4fdae8f890272217d",
    "daily_pairs.csv": "b2c815c54784152099f59cd6098b59573845ee7bfee2fb565c8873aa08e1ce64",
}
D3_HORIZON_SHA256 = {
    "solo": "2d3e3a1fa0bc2422d668340a32f8be71325534d29f11a9845a7b6bb6816d23cc",
    "psp": "64325fc2a7b7c9c7ceea4385fe5864614d3ce669b71c0af71cfbfcabf7eab475",
}
D3_HORIZON_FIELDS = ("issue_utc", "target_utc", "orbit", "lead_hours", "truth_kms", "source_ar_kms")


@dataclass(frozen=True)
class Cohort:
    task: str
    lead: int
    units: str
    baseline: str
    keys: tuple
    truth: np.ndarray
    reference: np.ndarray
    orbits: np.ndarray | None = None
    leads: np.ndarray | None = None


def require_digest(path, expected):
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != expected:
        raise ValueError(f"Registered file checksum differs: {path.name}")
    return contents


def csv_text(contents):
    return StringIO(contents.decode("utf-8-sig"), newline="")


def load_cohort(kit, run, task, horizons=None):
    if task in r2.TASKS:
        if horizons is not None:
            raise ValueError("--d3-horizons applies only to the two D3 directions")
        manifest = kit / "r2" / "public_manifest.zip"
        r2.verify_manifest(manifest)
        with ZipFile(manifest) as archive:
            roster, clock = r2.public_rows(archive, task)
        truth, reference = r2.load_reference(
            run / "r2" / "references" / f"{task}_reference.npz", task, clock,
            ROOT / "r2" / "reports" / f"{task}.json",
        )
        _, baseline, lead = r2.TASKS[task]
        keys = tuple((row["issue_utc"], row["target_hour_start_utc"]) for row in roster)
        return Cohort(task, lead, "nT", baseline, keys, truth, reference)

    panel = run / "c5" / "base"
    require_digest(panel / "daily_roster.csv", D3_PANEL_SHA256["daily_roster.csv"])
    pairs = require_digest(panel / "daily_pairs.csv", D3_PANEL_SHA256["daily_pairs.csv"])
    manifest = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    hashes = {name: checksum for checksum, name in (line.split("  ", 1) for line in manifest)}
    origins = f"origins/{task}.csv"
    template = require_digest(kit / origins, hashes[origins])
    keys = tuple((row["issue_utc"], row["target_utc"]) for row in csv.DictReader(csv_text(template), strict=True))
    mission = task.split("-")[1]
    records = [row for row in csv.DictReader(csv_text(pairs), strict=True) if row["mission"] == mission]
    indexed = {(utc(row["issue"]), utc(row["target"])): row for row in records}
    issues = np.array([issue[:-1] for issue, _ in keys], dtype="datetime64[s]")
    targets = np.array([target[:-1] for _, target in keys], dtype="datetime64[s]")
    if (not keys or set(indexed) != set(keys) or len(indexed) != len(records) or len(keys) != len(set(keys))
            or len(np.unique(issues)) != len(keys) or len(np.unique(targets)) != len(keys)
            or not np.all(targets - issues == np.timedelta64(24, "h"))):
        raise ValueError("D3 replay keys differ from the registered single-lead roster")
    rows = [indexed[key] for key in keys]
    truth = np.array([float(row["truth"]) if row["truth"] else np.nan for row in rows])
    reference = np.array([float(row["ar"]) for row in rows])
    orbits = np.array([row["orbit"] for row in rows])
    if not np.isfinite(reference).all() or np.any(orbits == "") or np.isinf(truth).any():
        raise ValueError("D3 references, orbits or truth are malformed")
    registered = Cohort(task, 24, "km/s", "source_ar", keys, truth, reference, orbits)
    if horizons is None:
        return registered
    return load_d3_horizons(registered, horizons / f"d3-{mission}.csv", mission)


def load_d3_horizons(legacy, path, mission):
    contents = require_digest(path, D3_HORIZON_SHA256[mission])
    with csv_text(contents) as stream:
        reader = csv.DictReader(stream, strict=True)
        if tuple(reader.fieldnames or ()) != D3_HORIZON_FIELDS:
            raise ValueError("Invalid registered multi-horizon CSV header")
        rows = list(reader)
    keys = tuple((row["issue_utc"], row["target_utc"]) for row in rows)
    truth = np.array([float(row["truth_kms"]) if row["truth_kms"] else np.nan for row in rows])
    reference = np.array([float(row["source_ar_kms"]) for row in rows])
    orbits = np.array([row["orbit"] for row in rows])
    leads = np.array([int(row["lead_hours"]) for row in rows])
    clocks = np.asarray([(issue[:-1], target[:-1]) for issue, target in keys], dtype="datetime64[s]")
    if (set(leads) != {24, 48, 72} or len(set(keys)) != len(keys)
            or not np.array_equal(clocks[:, 1] - clocks[:, 0], leads.astype("timedelta64[h]"))
            or not np.isfinite(reference).all() or np.any(orbits == "") or np.isinf(truth).any()):
        raise ValueError("Malformed registered multi-horizon D3 rows")
    indexed = {key: i for i, key in enumerate(keys) if leads[i] == 24}
    if indexed.keys() != set(legacy.keys):
        raise ValueError("The multi-horizon +24 h roster differs from v1.1.0")
    originals = [indexed[key] for key in legacy.keys]
    if (not np.array_equal(reference[originals], legacy.reference)
            or not np.array_equal(truth[originals], legacy.truth, equal_nan=True)
            or not np.array_equal(orbits[originals], legacy.orbits)):
        raise ValueError("The multi-horizon +24 h reference, observations or orbit groups differ")
    verifying = {}
    for (_, target), value in zip(keys, truth):
        known = value if np.isfinite(value) else None
        if verifying.setdefault(target, known) != known:
            raise ValueError("Conflicting data for one D3 verifying hour")
    return Cohort(legacy.task, 24, legacy.units, legacy.baseline, keys, truth, reference, orbits, leads)


def load_submission(path, cohort):
    lookup = {key: i for i, key in enumerate(cohort.keys)}
    forecast = np.full(len(cohort.keys), np.nan)
    contents = path.read_bytes()
    with csv_text(contents) as stream:
        reader = csv.reader(stream, strict=True)
        if tuple(next(reader, ())) != FIELDS:
            raise ValueError(f"{path.name}: require {','.join(FIELDS)} in this order")
        for line, row in enumerate(reader, 2):
            prefix = f"{path.name}, line {line}"
            if len(row) != 3:
                raise ValueError(f"{prefix}: require three fields")
            issue, target, value = row
            if (issue, target) not in lookup:
                raise ValueError(f"{prefix}: issue and target must match a single registered pair")
            i = lookup[(issue, target)]
            if np.isfinite(forecast[i]):
                raise ValueError(f"{prefix}: duplicate issue and target pair {issue}, {target}")
            try:
                prediction = float(value)
            except ValueError:
                raise ValueError(f"{prefix}: predictions must be finite; omit unissued rows") from None
            if not math.isfinite(prediction):
                raise ValueError(f"{prefix}: predictions must be finite; omit unissued rows")
            forecast[i] = prediction
    return forecast, sha256(contents).hexdigest()


def weights(cohort, mask):
    if cohort.orbits is None:
        n = int(mask.sum())
        return np.full(n, 1.0 / n)
    orbits = cohort.orbits[mask]
    if cohort.leads is None:
        groups, inverse, counts = np.unique(orbits, return_inverse=True, return_counts=True)
        return 1.0 / (len(groups) * counts[inverse])
    leads = cohort.leads[mask]
    supported = np.unique(leads)
    result = np.empty(len(leads))
    for lead in supported:
        keep = leads == lead
        groups, inverse, counts = np.unique(orbits[keep], return_inverse=True, return_counts=True)
        result[keep] = 1.0 / (len(supported) * len(groups) * counts[inverse])
    return result


def rmse(cohort, forecast, mask):
    if not mask.any():
        return None
    errors = np.square(forecast[mask] - cohort.truth[mask])
    return float(np.sqrt(weights(cohort, mask) @ errors))


def paired_interval(cohort, errors, mask):
    if cohort.orbits is not None:
        orbits = cohort.orbits[mask]
        groups = np.unique(orbits)
        if cohort.leads is None:
            if len(groups) < 2:
                return None, len(groups), "test_orbit", {}
            draw = np.random.default_rng(20261212).integers(len(groups), size=(10000, len(groups)))
            orbit_mse = np.array([errors[orbits == group].mean(axis=0) for group in groups])
            sampled = np.sqrt(orbit_mse[draw].mean(axis=1))
            details = {}
        else:
            leads = cohort.leads[mask]
            represented = np.unique(leads)
            counts_by_lead = {str(lead): len(np.unique(orbits[leads == lead])) for lead in represented}
            details = {"test_orbits_by_lead": counts_by_lead, "valid_orbit_draw_fraction": 0.0,
                       "interval_status": "insufficient_orbits_by_lead"}
            if not counts_by_lead or min(counts_by_lead.values()) < 2:
                return None, len(groups), "test_orbit", details
            draw = np.random.default_rng(20261212).integers(len(groups), size=(10000, len(groups)))
            lead_scores = []
            for lead in represented:
                membership = [(orbits == group) & (leads == lead) for group in groups]
                present = np.array([keep.any() for keep in membership])
                means = np.array([errors[keep].mean(axis=0) if has else [0.0, 0.0]
                                  for keep, has in zip(membership, present)])
                counts = present[draw].sum(axis=1)
                totals = means[draw].sum(axis=1)
                means_on_draw = np.divide(totals, counts[:, None], out=np.full_like(totals, np.nan),
                                          where=counts[:, None] > 0)
                lead_scores.append(means_on_draw)
            mse_by_draw = np.array(lead_scores).mean(axis=0)
            valid = np.isfinite(mse_by_draw).all(axis=1)
            sampled = np.sqrt(mse_by_draw[valid])
            details.update(valid_orbit_draw_fraction=float(valid.mean()),
                           interval_status="computed" if len(sampled) else "no_valid_orbit_draws")
        if not len(sampled):
            return None, len(groups), "test_orbit", details
        return np.quantile(sampled[:, 0] - sampled[:, 1], [.025, .975]).tolist(), len(groups), "test_orbit", details

    days, block = (27, "27_day_calendar") if cohort.task == "c1" else (28, "28_day_calendar")
    times = np.asarray([i[:-1] for i, _ in cohort.keys], dtype="datetime64[ns]")[mask]
    clock = times.astype("<i8")
    years = times.astype("datetime64[Y]").astype(int) + 1970
    by_year = {int(year): years == year for year in np.unique(years)}
    count = sum(len(np.unique((clock[keep] - r2.year_start(year)) // (days * r2.DAY))) for year, keep in by_year.items())
    if count < 2:
        return None, count, block, {}
    draws = (r2.c1_draws if cohort.task == "c1" else r2.c2_draws)(clock, errors, by_year)
    totals = sum(draws[year][block] for year in by_year)
    totals = totals[totals[:, -1] > 0]
    sampled = np.sqrt(totals[:, :-1] / totals[:, -1, None])
    interval = np.quantile(sampled[:, 0] - sampled[:, 1], [.025, .975]).tolist() if len(sampled) else None
    return interval, count, block, {}


def compare_known(cohort, left, right, mask):
    if cohort.task == "wind-field-grid":
        from issue_grid.d1.measure import Blocks
        stats = Blocks([{"issue_utc":key[0]} for key in cohort.keys])
        v = stats.compare(left-cohort.truth, right-cohort.truth, mask, mask) or {}
        return dict(n=int(mask.sum()), a_rmse=v.get("a_rmse"), b_rmse=v.get("b_rmse"),
                    a_minus_b_rmse=v.get("delta_rmse"), a_minus_b_rmse_ci95=v.get("ci95"),
                    groups=v.get("groups_a",0), group="27_day_calendar", valid_draws=v.get("valid_draws",0))
    lead_info = ({"represented_lead_hours": np.unique(cohort.leads[mask]).tolist()}
                 if cohort.leads is not None else {})
    if not mask.any():
        if cohort.leads is not None:
            lead_info.update(test_orbits_by_lead={}, valid_orbit_draw_fraction=0.0, interval_status="no_known_truth_rows")
        return {
            "n": 0, "a_rmse": None, "b_rmse": None, "a_minus_b_rmse": None,
            "a_minus_b_rmse_ci95": None, "groups": 0,
            "group": {"c1": "27_day_calendar", "c2": "28_day_calendar"}.get(cohort.task, "test_orbit"),
            **lead_info,
        }
    errors = np.square(np.column_stack((left[mask], right[mask])) - cohort.truth[mask, None])
    a, b = np.sqrt(weights(cohort, mask) @ errors).tolist()
    interval, groups, group, details = paired_interval(cohort, errors, mask)
    return {"n": int(mask.sum()), "a_rmse": a, "b_rmse": b, "a_minus_b_rmse": a - b,
            "a_minus_b_rmse_ci95": interval, "groups": groups, "group": group, **lead_info, **details}


def rational_bounds(cohort, left, right, scope):
    """Evaluate the reported decimal values and registered count weights exactly."""
    indices = np.flatnonzero(scope)
    leads = cohort.leads if cohort.leads is not None else np.full(len(cohort.keys), cohort.lead)
    counts = Counter((leads[i], cohort.orbits[i]) for i in indices)
    orbit_counts = Counter(lead for lead, _ in counts)
    known = Fraction(0)
    row_low, row_high = Fraction(0), Fraction(0)
    by_target = defaultdict(list)
    range_low, range_high = map(lambda x: Fraction(str(x)), QC_KMS)
    for i in indices:
        lead, orbit = leads[i], cohort.orbits[i]
        weight = Fraction(1, len(orbit_counts) * orbit_counts[lead] * counts[lead, orbit])
        a, b = Fraction(str(left[i])), Fraction(str(right[i]))
        slope = -2 * weight * (a - b)
        intercept = weight * (a - b) * (a + b)
        if np.isfinite(cohort.truth[i]):
            known += intercept + slope * Fraction(str(cohort.truth[i]))
        else:
            low = intercept + slope * range_low
            high = intercept + slope * range_high
            by_target[cohort.keys[i][1]].append((low, high))
            row_low += min(low, high)
            row_high += max(low, high)
    ends = [tuple(map(sum, zip(*rows))) for rows in by_target.values()]
    return (known + sum(min(pair) for pair in ends), known + sum(max(pair) for pair in ends)), (
        known + row_low, known + row_high), len(by_target), sum(len(rows) > 1 for rows in by_target.values())


def compare_bounds(cohort, left, right, scope):
    """Bound the weighted MSE gap using one unknown speed per target hour."""
    scoped_truth = cohort.truth[scope]
    unknown = ~np.isfinite(scoped_truth)
    result = {
        "n": int(scope.sum()), "known_truth": int((~unknown).sum()), "unknown_truth": int(unknown.sum()),
        "unknown_truth_weight": None, "a_minus_b_mse_bounds_km2_s2": None,
        "ranking_under_qc": "no_comparison_support",
    }
    if cohort.leads is not None:
        result.update(represented_lead_hours=np.unique(cohort.leads[scope]).tolist(),
                      unknown_verification_hours=0, shared_unknown_verification_hours=0,
                      independent_row_mse_bounds_km2_s2=None, width_reduction_fraction=None)
    if not scope.any():
        return result
    shared, independent, unknown_hours, repeat_hours = rational_bounds(cohort, left, right, scope)
    w = weights(cohort, scope)
    low, high = shared
    endpoints = [float(low), float(high)]
    if cohort.leads is not None:
        naive_width = independent[1] - independent[0]
        reduction = float(1 - (high - low) / naive_width) if naive_width else 0.0
        result.update(unknown_verification_hours=unknown_hours, shared_unknown_verification_hours=repeat_hours,
                      independent_row_mse_bounds_km2_s2=list(map(float, independent)), width_reduction_fraction=reduction)
    else:
        # Preserve the displayed single-lead calculation when the endpoint signs agree.
        a, b = left[scope], right[scope]
        at_low = (a - b) * (a + b - 2 * np.where(unknown, QC_KMS[0], scoped_truth))
        at_high = (a - b) * (a + b - 2 * np.where(unknown, QC_KMS[1], scoped_truth))
        rounded = [float(w @ np.minimum(at_low, at_high)), float(w @ np.maximum(at_low, at_high))]
        endpoints = [old if exact != 0 and (old > 0) == (exact > 0) and old != 0 else float(exact)
                     for old, exact in zip(rounded, shared)]
        if endpoints[0] > endpoints[1]:
            endpoints = list(map(float, shared))
    ranking = "unresolved"
    if high < 0:
        ranking = "a_lower_error_throughout"
    elif low > 0:
        ranking = "b_lower_error_throughout"
    elif low == high == 0:
        ranking = "exact_tie"
    result.update(unknown_truth_weight=float(w[unknown].sum()), a_minus_b_mse_bounds_km2_s2=endpoints,
                  ranking_under_qc=ranking)
    return result


def compare(cohort, a, b):
    truth = np.isfinite(cohort.truth)
    issue_a, issue_b = np.isfinite(a), np.isfinite(b)
    common = issue_a & issue_b
    paired = common & truth
    all_cases = np.ones(len(truth), dtype=bool)
    fallback_a = np.where(issue_a, a, cohort.reference)
    fallback_b = np.where(issue_b, b, cohort.reference)
    n = len(truth)
    clocks = np.asarray([i[:-1] for i, _ in cohort.keys], dtype="datetime64[ns]").astype("<i8")
    multi = cohort.leads is not None
    with np.errstate(over="raise", invalid="raise"):
        result = {
            "version": VERSION, "task": cohort.task, "lead_hours": np.unique(cohort.leads).tolist() if multi else cohort.lead,
            "units": cohort.units, "weighting": "lead_then_orbit" if multi else "issue" if cohort.orbits is None else "orbit",
            "eligible": n, "known_truth": int(truth.sum()), "unknown_truth": int((~truth).sum()),
            "issued_by_both": int(common.sum()), "paired_known_truth": int(paired.sum()),
            "paired_issues_sha256": r2.digest(np.sort(clocks[paired]), "<i8"),
            "submissions": {},
            "paired_forecast_scores": compare_known(cohort, a, b, paired),
            "reference_rmse_on_all_known_truth": rmse(cohort, cohort.reference, truth),
            "reference_rmse_on_paired_known_truth": rmse(cohort, cohort.reference, paired),
            "fallback_policy": {"name": "registered-reference", "reference": cohort.baseline,
                                "rule": "Use each model where issued and the registered reference on its unissued issues"},
            "paired_fallback_policy_scores_on_known_truth": compare_known(cohort, fallback_a, fallback_b, truth),
        }
        for name, forecast, issued in (("a", a, issue_a), ("b", b, issue_b)):
            scored = issued & truth
            result["submissions"][name] = {
                "issued": int(issued.sum()), "issued_fraction": float(issued.mean()), "issued_with_known_truth": int(scored.sum()),
                "issued_with_unknown_truth": int((issued & ~truth).sum()), "unissued": int((~issued).sum()),
                "rmse_on_own_issued_known_truth": rmse(cohort, forecast, scored),
                "reference_rmse_on_own_issued_known_truth": rmse(cohort, cohort.reference, scored),
            }
        if cohort.orbits is not None:
            result["d3_missing_truth_sensitivity"] = {
                "target_key": ["spacecraft", "target_utc"], "qc_speed_range_kms": list(QC_KMS),
                "assumption": "Every unknown verifying speed lies within the registered QC range",
                "forecasts_on_joint_issuance_roster": compare_bounds(cohort, a, b, common),
                "fallback_policies_on_full_eligible_roster": compare_bounds(cohort, fallback_a, fallback_b, all_cases),
            }
        if multi:
            target = np.asarray([t[:-1] for _, t in cohort.keys], dtype="datetime64[ns]").astype("<i8")
            pair_order = np.lexsort((target[paired], clocks[paired]))
            pairs = np.column_stack((clocks[paired][pair_order], target[paired][pair_order]))
            result["paired_issue_target_sha256"] = r2.digest(pairs, "<i8")
            result["by_lead"] = {}
            for lead in np.unique(cohort.leads):
                subset = cohort.leads == lead
                keys = tuple(key for key, keep in zip(cohort.keys, subset) if keep)
                sliced = Cohort(cohort.task, int(lead), cohort.units, cohort.baseline, keys,
                                cohort.truth[subset], cohort.reference[subset], cohort.orbits[subset])
                result["by_lead"][str(lead)] = compare(sliced, a[subset], b[subset])
            result["fallback_policy"]["rule"] += " using source AR fitted for that lead"
    return result


def grid_score(args, single=False):
    """Use the fixed calendar and the applicable common fallback on each side."""
    from issue_grid.d1.measure import read as read_wind
    from issue_grid.d3.measure import LEDGER
    wind = args.task == "wind-field-grid"
    mission = None if wind else ("solo" if args.task == "psp-to-solo-grid" else "psp")
    default = "persistence" if wind else "fixed-400"
    fallback = default if single else args.fallback
    if fallback != default and not (wind and fallback == "field-ridge"):
        raise ValueError("Expected --fallback " + default + (" or field-ridge" if wind else ""))
    if getattr(args, "d3_horizons", None):
        raise ValueError("Multi-lead tables belong to the original D3 roster")
    ledger = args.run / ("d1" if wind else "d3") / "ledger.csv"
    if wind:
        rows = read_wind(ledger)
    else:
        with csv_text(require_digest(ledger, LEDGER)) as f:
            rows = [r for r in csv.DictReader(f) if r["mission"] == mission and r["in_domain"] == "1"]
    array = lambda key: np.array([float(r[key]) if r[key] else np.nan for r in rows])
    truth = array("truth_nt" if wind else "truth_kms")
    strict = array("strict_nt" if wind else "ar_kms")
    substitute = (array("strong_nt" if fallback == "field-ridge" else "persistence_nt")
                  if wind else np.full(len(rows), 400.))
    keys = tuple((r["issue_utc"], r["target_utc"]) for r in rows)
    orbits = None if wind else np.asarray([r["orbit"] for r in rows])
    cohort = Cohort(args.task, 72 if wind else 24, "nT" if wind else "km/s", fallback, keys,
                    truth, substitute, orbits)
    left, ha = load_submission(args.csv if single else args.a, cohort)
    if single:
        if not args.partial and not np.isfinite(left).all():
            raise ValueError("Use --partial to report missing forecasts")
        right, hb = strict, None
    else:
        right, hb = load_submission(args.b, cohort)
    with np.errstate(over="raise", invalid="raise"):
        for prediction in (left, right):
            np.square(prediction[np.isfinite(prediction)]).sum()
    result = compare(cohort, left, right)
    result["version"] = "calendar-v1"
    result["ledger_sha256"] = sha256(ledger.read_bytes()).hexdigest()
    result["fallback_policy"]["name"] = fallback
    result["fallback_policy"]["rule"] = {
        "persistence": "Last field at t-2, else the annual training target mean",
        "field-ridge": "Field Ridge for intact field histories, else last field, else training target mean",
        "fixed-400": "Fixed 400 km/s",
    }[fallback]
    labels = np.array([r["reason"] for r in rows])
    for tag, pred, digest in (("a",left,ha), ("b",right,hb)):
        record = result["submissions"][tag]
        record.update(sha256=digest, source=("Ridge96" if wind else "source AR") if digest is None else "submission",
                      fallback_on_verified=int((~np.isfinite(pred) & np.isfinite(truth)).sum()))
    known = np.isfinite(truth)
    issued = np.isfinite(left) & np.isfinite(right)
    a, b = (np.where(np.isfinite(pred), pred, substitute) for pred in (left, right))
    result["by_input_status"] = {}
    for name, mask in [("all_gaps",labels!="ready")] + [(k,labels==k) for k in sorted(set(labels))]:
        matched, observed = mask & known & issued, mask & known
        result["by_input_status"][name] = dict(eligible=int(mask.sum()), verified=int(observed.sum()),
            a_issued=int((mask & np.isfinite(left)).sum()), b_issued=int((mask & np.isfinite(right)).sum()),
            matched=compare_known(cohort,left,right,matched), policy=compare_known(cohort,a,b,observed))
    result["unverified_with_different_policy_forecasts"] = int((~known & (a!=b)).sum())
    if wind:
        result["unverified_scope"] = "Observed scores only. No assumed upper bound on unobserved magnetic field."
    save(args.out, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, help="Extracted v1.1.0 benchmark kit for the original tasks")
    parser.add_argument("--run", type=Path, required=True, help="Completed benchmark replay or D3 example run")
    parser.add_argument("--d3-horizons", type=Path, help="24/48/72 h registry from build_d3_horizons.py")
    parser.add_argument("--task", choices=(*TASK_ALIASES, *REGISTERED_TASKS, "dst-grid", *INPUT_GRID), required=True)
    parser.add_argument("--a", type=Path, required=True, help="First forecast CSV")
    parser.add_argument("--b", type=Path, required=True, help="Second forecast CSV")
    parser.add_argument("--fallback", choices=("registered-reference","persistence","field-ridge","fixed-400"), required=True)
    parser.add_argument("--out", type=Path, required=True, help="New comparison JSON")
    args = parser.parse_args()
    try:
        if args.task in INPUT_GRID:
            grid_score(args)
            return
        if args.task == "dst-grid":
            if args.fallback != "persistence" or args.d3_horizons is not None:
                parser.error("dst-grid requires --fallback persistence and no D3 horizon file")
            from dst_grid.commands import score_grid
            score_grid(args, single=False)
            return
        if not args.kit or args.fallback != "registered-reference":
            parser.error("The original tasks require --kit and --fallback registered-reference")
        task = TASK_ALIASES.get(args.task, args.task)
        cohort = load_cohort(args.kit, args.run, task, args.d3_horizons)
        a, a_sha256 = load_submission(args.a, cohort)
        b, b_sha256 = load_submission(args.b, cohort)
        result = compare(cohort, a, b)
        result["submissions"]["a"]["sha256"] = a_sha256
        result["submissions"]["b"]["sha256"] = b_sha256
        save(args.out, result)
    except (BadZipFile, EOFError) as error:
        parser.error(f"Rebuild the incomplete reference or release archive ({error})")
    except (ValueError, OSError, OverflowError, FloatingPointError, csv.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
