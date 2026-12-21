"""Replay equal-size forecast masks using AlphaSolar-Bench v1.1.0 artifacts."""
import argparse
import csv
import hashlib
import importlib.util
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd

DRAWS = 4000
SEED = 20261212
KIT_MANIFEST = "d2a70b64d3cc59f2b371c4ef42af1bdddba33fa15a2039509c9927a7183bf9da"
PROTOCOL = "e7d69a5e63c72ff598e74e2e6ae9e19877f3d5bc1e0abd7dd6602ce0f83dc291"
HOUR = 3600 * 10 ** 9
SCHEMES = ("uniform", "year", "year_speed_activity", "year_circular_shift")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save_json(path, value):
    with path.open("x", encoding="utf8", newline="") as stream:
        stream.write(json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n")


def save_csv(path, fields, rows):
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def strata(labels, selected):
    groups = defaultdict(list)
    for index, label in enumerate(labels):
        groups[label].append(index)
    result = []
    for label, indexes in sorted(groups.items()):
        indexes = np.asarray(indexes, dtype=int)
        result.append((label, indexes, int(selected[indexes].sum())))
    return result


def balance_record(groups):
    return [dict(stratum=list(label), eligible=len(indexes), kept=kept,
                 within_cell_resampling=0 < kept < len(indexes))
            for label, indexes, kept in groups]


def make_draws(groups, actual, errors, generator, shift=False):
    means = np.empty((DRAWS, errors.shape[1]))
    n = int(actual.sum())
    always = [indexes for _, indexes, kept in groups if len(indexes) == kept]
    fixed = np.concatenate(always) if always else np.empty(0, dtype=int)
    flexible = [(indexes, kept) for _, indexes, kept in groups if 0 < kept < len(indexes)]
    occupied = sum(kept for _, kept in flexible) + len(fixed)
    require(occupied == n, "Selected count changed across masks")
    # Check first and last actual selection per design, including stratum counts.
    fixed_total = errors[fixed].sum(axis=0)
    for draw in range(DRAWS):
        parts = []
        for indexes, kept in flexible:
            if shift:
                rolled = np.roll(actual[indexes], int(generator.integers(len(indexes))))
                parts.append(indexes[rolled])
            else:
                parts.append(generator.choice(indexes, size=kept, replace=False))
        adjustable = np.concatenate(parts) if parts else np.empty(0, dtype=int)
        if draw in (0, DRAWS - 1):
            indices = np.concatenate((fixed, adjustable))
            require(len(np.unique(indices)) == n, "Repeated origin")
            picked = np.zeros(len(actual), dtype=bool)
            picked[indices] = True
            require(all(picked[indexes].sum() == kept for _, indexes, kept in groups),
                    "Incorrect conditional cell size")
        means[draw] = np.sqrt((fixed_total + errors[adjustable].sum(axis=0)) / n)
    return means


def activity_at_issue(task, rows, issues, bundle, source_root):
    from benchmark import R
    spec = importlib.util.spec_from_file_location("r2_source_readers", R / "toolkit/replay.py")
    replay = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(replay)
    specs = replay.inventory(bundle, replay_task_name(task), issues, "refit")
    cutoff = issues - 2 * HOUR
    stamps = pd.DatetimeIndex(cutoff.astype("datetime64[ns]"))
    years = sorted(set(stamps.year))
    files = ([f"wind/{month}_wind_mag_1hour.asc" for month in sorted(set(stamps.strftime("%Y%m")))]
             + [f"wind/wind_merged_hr{year}.txt" for year in years] if task == "c1"
             else [f"omni/omni2_{year}.dat" for year in years])
    from public_roster import stamp_ns
    if task == "c1":
        anchor = [row["wind_history_hour_start_bounds_utc"][-1] for row in rows]
        allowed = stamp_ns([r["wind_history_latest_proxy_available_utc"] for r in rows]) <= issues
        require(np.all(allowed), "Invalid C1 input availability proxy")
    else:
        anchor = [row["legacy_scalar_latest_lag_anchor_utc"] for row in rows]
    require(np.array_equal(stamp_ns(anchor), cutoff), "Activity input must end at the registered lag")
    paths = [source_root / name for name in files]
    versions = {name: digest(path) for name, path in zip(files, paths)}
    require(all(versions[name] == specs[name]["sha256"] for name in files), "Source version mismatch")
    if task == "c1":
        values = replay.combine([p for p in paths if p.suffix == ".asc"], replay.load_mfi)["bz"].reindex(stamps)
        speeds = replay.combine([p for p in paths if p.suffix == ".txt"], replay.load_coho)["speed"].reindex(stamps)
        threshold, low, high = -5, "Bz<=-5nT", "Bz>-5nT"
    else:
        values = replay.combine(paths, replay.load_dst).reindex(stamps)
        def read_speed(path):
            table = pd.read_csv(path, sep=r"\s+", header=None, usecols=[0,1,2,24])
            series = pd.Series(table[24].to_numpy(dtype=float), index=replay.year_doy_hour(table))
            return series.where(series != 9999.)
        speeds = replay.combine(paths,read_speed).reindex(stamps)
        threshold, low, high = -50, "Dst<=-50nT", "Dst>-50nT"
    bins = ["unknown" if not np.isfinite(v) else "<400" if v < 400 else "400–<550" if v < 550 else ">=550"
            for v in speeds]
    expected = [r["issue_speed_bin_km_s"] for r in rows]
    require(bins == expected, f"{task} registration differs from speed measured at t-2 on "
            + str(sum(actual != old for actual,old in zip(bins,expected))) + " origins")
    labels = ["unknown" if not np.isfinite(x) else (low if x <= threshold else high) for x in values]
    return labels, versions


def replay_task_name(task):
    from public_roster import TASKS
    return TASKS[task][0]


def signed_shift_intervals(task, issues, years, errors, kept):
    from statistics_paired import c1_draws, c2_draws
    columns = np.column_stack((errors, errors * kept[:, None], kept.astype(float)))
    year_masks = {int(year): years == year for year in np.unique(years)}
    sampled = (c1_draws if task == "c1" else c2_draws)(issues, columns, year_masks)
    scheme = "27_day_calendar" if task == "c1" else "28_day_calendar"
    totals = sum(x[scheme] for x in sampled.values())
    total_n = totals[:, -1]
    kept_n = totals[:, -2]
    valid = (total_n > 0) & (kept_n > 0)
    width = errors.shape[1]
    total_rmse = np.sqrt(totals[valid, :width] / total_n[valid, None])
    kept_rmse = np.sqrt(totals[valid, width:2 * width] / kept_n[valid, None])
    return (np.quantile(kept_rmse - total_rmse, [.025, .975], axis=0).T,
            np.quantile(kept_rmse - kept_rmse[:, :1], [.025, .975], axis=0).T,
            int(valid.sum()), scheme)


def sample_summary(draws):
    return {"mean": float(np.mean(draws)), "central95_draws": np.quantile(draws, [.025, .975]).tolist()}


def rank_counts(rmse):
    # Tied methods share the smaller rank; normalization includes all masks.
    positions = 1 + (rmse[:, None, :] < rmse[:, :, None]).sum(axis=2)
    return positions


def task_report(kit, run, source, task, index):
    from public_roster import TASKS, public_rows
    import score_submission
    import benchmark
    r2 = kit / "r2"
    forecasts = json.loads((r2 / "predictions/prediction_manifest.json").read_bytes())["tasks"][task]["methods"]
    with ZipFile(r2 / "public_manifest.zip") as bundle:
        rows, issues = public_rows(bundle, task)
        labels, sources = activity_at_issue(task, rows, issues, bundle, source)
    truth, anchor = score_submission.load_reference(run / "r2/references" / (task + "_reference.npz"),
                                                    task, issues, r2 / "reports" / (task + ".json"))
    names, values = [TASKS[task][1]], [anchor]
    surya_name = "surya_plus_scalar_ridge"
    for method, spec in sorted(forecasts.items()):
        file = r2 / spec["path"]
        require(digest(file) == spec["sha256"], method)
        data = score_submission.load_submission(file, rows)
        if method == surya_name:
            surya = data
        else:
            require(np.isfinite(data).all(), "Complete model coverage required")
            names.append(method)
            values.append(data)
    kept = np.isfinite(surya)
    n = len(issues)
    k = int(kept.sum())
    require((n, k) == ((491, 346) if task == "c1" else (8055, 6058)), "Frozen mask changed")
    years = issues.astype("datetime64[ns]").astype("datetime64[Y]").astype(int) + 1970
    speeds = [r["issue_speed_bin_km_s"] for r in rows]
    by_year = strata([(int(y),) for y in years], kept)
    by_activity = strata(list(zip([int(y) for y in years], speeds, labels)), kept)
    global_group = strata([("all",)] * len(rows), kept)
    errors = np.square(np.column_stack(values) - truth[:, None])
    full = np.sqrt(errors.mean(axis=0))
    real = np.sqrt(errors[kept].mean(axis=0))
    omitted = np.sqrt(errors[~kept].mean(axis=0))
    observed = real - full
    real_ranks = rank_counts(real[None, :])[0]
    full_ranks = rank_counts(full[None, :])[0]
    intervals, contrast_intervals, replicates, scheme = signed_shift_intervals(task, issues, years, errors, kept)
    report = {"eligible": n, "real_kept": k, "real_missing": n-k,
              "real_kept_issue_sha256": hashlib.sha256(issues[kept].astype("<i8").tobytes()).hexdigest(),
              "registered_anchor": names[0], "units": "nT", "source_sha256": sources,
              "activity_counts": dict(Counter(labels)), "year_cells": balance_record(by_year),
              "matched_cells": balance_record(by_activity), "observed_bootstrap": scheme,
              "valid_bootstrap_draws": replicates, "actual": {}, "simulated": {}, "leave_one_year_out": []}
    main = {(r["task"], r["method"]): r for r in json.loads((run / "main.json").read_bytes())}
    for j,name in enumerate(names):
        if j:
            require(abs(full[j] - main[task,name]["rmse"]) < 1e-9, "Published full score mismatch")
        report["actual"][name] = dict(full=float(full[j]), full_rank=int(full_ranks[j]),
                                      actual=float(real[j]), actual_rank=int(real_ranks[j]),
                                      omitted=float(omitted[j]), effect=float(observed[j]),
                                      effect_ci95=intervals[j].tolist(),
                                      matched_vs_anchor=float(real[j]-real[0]),
                                      matched_vs_anchor_ci95=contrast_intervals[j].tolist())
    scalar_delta = real[0] - full[0]
    surya_rmse = np.sqrt(np.square(surya[kept]-truth[kept]).mean())
    external = main[task,surya_name]
    # The reference panel and the Surya forecasts have already passed byte-level registration.
    published_score = benchmark.score(run,task,run/"examples"/task/(surya_name+".csv"),partial=True)
    require(all(abs(x-y) < 1e-9 for x,y in [(surya_rmse, external["rmse"]),
                                             (real[0], external["matched_reference"]),
                                             (full[0], main[task,names[1]]["matched_reference"])]),
            "Registered Surya or baseline scores differ")
    require(published_score["paired_issues_sha256"] == report["real_kept_issue_sha256"]
            and published_score["ci95"] == external["ci95"], "Real roster or interval mismatch")
    report["observed_surya"] = {"rmse": float(surya_rmse), "matched_minus_anchor": float(surya_rmse - real[0]),
                                "matched_ci95": published_score["ci95"],
                                "different_support_minus_anchor": float(surya_rmse - full[0]),
                                "different_minus_matched": float(scalar_delta)}
    require(abs(report["observed_surya"]["different_support_minus_anchor"] -
                report["observed_surya"]["matched_minus_anchor"] - scalar_delta) < 1e-12, "Decomposition")
    for year in sorted(set(years)):
        use = years != year
        for j, name in enumerate(names):
            rr = float(np.sqrt(errors[use & kept, j].mean()))
            ff = float(np.sqrt(errors[use, j].mean()))
            report["leave_one_year_out"].append(dict(omit=int(year), method=name,
                                                      full_n=int(use.sum()), kept_n=int((use & kept).sum()),
                                                      effect=rr-ff))
    for offset, (design, groups) in enumerate(zip(SCHEMES,[global_group,by_year,by_activity,by_year]),1):
        seed = SEED + 100 * index + offset
        sims = make_draws(groups, kept, errors, np.random.default_rng(seed), offset == 4)
        ranks = rank_counts(sims)
        summary = {"draws": DRAWS, "seed": seed, "methods": {}}
        for j,name in enumerate(names):
            effect = sims[:, j] - full[j]
            summary["methods"][name] = dict(effect=sample_summary(effect),
                    observed_effect_minus_draw_mean=float(observed[j] - effect.mean()),
                    fraction_draws_at_or_below_observed=float((effect <= observed[j]).mean()),
                    matched_vs_anchor=sample_summary(sims[:,j] - sims[:,0]),
                    rank_frequencies={str(rank): float(np.mean(ranks[:,j] == rank))
                                      for rank in range(1,len(names)+1)})
        report["simulated"][design] = summary
    return report


def results_table(reports):
    for task, result in reports.items():
        for method, real in result["actual"].items():
            yield dict(task=task, method=method, design="actual", effect_nt=real["effect"],
                       low=real["effect_ci95"][0], high=real["effect_ci95"][1],
                       interval="paired_time_bootstrap", matched_minus_anchor_nt=real["matched_vs_anchor"],
                       full_rank=real["full_rank"], actual_rank=real["actual_rank"], fraction_rank_first="")
            for design, sample in result["simulated"].items():
                values = sample["methods"][method]
                low,high = values["effect"]["central95_draws"]
                yield dict(task=task, method=method, design=design, effect_nt=values["effect"]["mean"],
                           low=low, high=high, interval="conditional_mask_draws",
                           matched_minus_anchor_nt=values["matched_vs_anchor"]["mean"],
                           full_rank=real["full_rank"], actual_rank="", fraction_rank_first=values["rank_frequencies"]["1"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("kit", "run", "source-r2", "out"):
        parser.add_argument("--" + name, required=True, type=Path)
    args = parser.parse_args()
    kit = args.kit.resolve()
    require(digest(kit / "SHA256SUMS") == KIT_MANIFEST,
            "Use the v1.1.0 unified release")
    require(digest(Path(__file__).resolve().with_name("protocol.md")) == PROTOCOL, "Protocol checksum")
    sys.path.insert(0, str(kit))
    import benchmark
    benchmark.verify()
    args.out.mkdir(parents=True)
    report = {task: task_report(kit,args.run,args.source_r2,task,number)
              for number, task in enumerate(("c1","c2"),1)}
    save_json(args.out / "mask_report.json",
              {"protocol_sha256": PROTOCOL, "kit_manifest_sha256": KIT_MANIFEST,
               "code_sha256": digest(Path(__file__)), "tasks": report})
    table = list(results_table(report))
    save_csv(args.out / "mask_results.csv", list(table[0]), table)
    for task,res in report.items():
        print(task,res["eligible"],res["real_kept"],res["observed_surya"])

if __name__ == "__main__":
    main()
