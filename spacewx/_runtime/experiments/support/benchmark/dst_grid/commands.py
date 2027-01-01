"""Entry points shared by D2 replay, single-submission and paired comparisons."""
from __future__ import annotations
import csv
from pathlib import Path

import numpy as np

from .evaluation import Panel, FIELDS, expected_file, load_submission, evaluate, save, digest


def fixed_forecasts(run, panel):
    def numeric(values):
        return np.asarray([float(v) if v != "" else np.nan for v in values])

    source = expected_file(run, f"baselines/{panel.schedule}.csv")
    with source.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if [x["issue_utc"] for x in rows] != [i for i,_ in panel.keys]:
        raise ValueError("Forecast timestamps differ from the calendar")
    if (not np.array_equal(numeric(x["latest_dst"] for x in rows), panel.persistence)
            or not np.array_equal(numeric(x["missing_cells"] for x in rows)>0, panel.gaps)):
        raise ValueError("Clocked features disagree with reconstruction")
    tree = numeric(x["strict_tree"] for x in rows)
    native = numeric(x["native_tree"] for x in rows)
    if not (np.array_equal(np.isnan(tree), panel.gaps)
            and np.isfinite(native).all() and np.array_equal(tree[~panel.gaps], native[~panel.gaps])):
        raise ValueError("Strict and native forecasts differ on intact windows")
    methods = dict(strict_tree=tree, native_tree=native, persistence=panel.persistence)
    if panel.schedule == "grid":
        source = expected_file(run,"baselines/surya.csv")
        with source.open(encoding="utf-8", newline="") as f:
            lookup = {r["issue_utc"]:float(r["prediction"]) for r in csv.DictReader(f)}
        values = np.array([lookup.get(i, np.nan) for i,_ in panel.keys])
        present = np.isfinite(values)
        if present.sum()!=6058 or len(lookup)!=6058 or np.any(present & ~panel.legacy):
            raise ValueError("Archived Surya coverage differs")
        methods["surya"] = values
    return methods


def score_grid(args, single):
    p = Panel.read(args.run)
    a, a_id = load_submission(args.csv if single else args.a, p, args.partial if single else True)
    if single:
        b = fixed_forecasts(args.run, p)["strict_tree"]
        b_id = digest(args.run/"baselines/grid.csv")
    else:
        b, b_id = load_submission(args.b, p)
    result = evaluate(p, a, b, ["submission", "strict_tree"] if single else ["a","b"])
    result["files_sha256"] = dict(a=a_id,b=b_id)
    save(args.out,result)


def export(path, keys, values):
    path.parent.mkdir(exist_ok=True,parents=True)
    with path.open("x",encoding="utf-8",newline="") as f:
        w = csv.writer(f,lineterminator="\n")
        w.writerow(FIELDS)
        w.writerows((i,t,float(v)) for (i,t),v in zip(keys,values) if np.isfinite(v))


def identity(report, p):
    scope = report["strata"]
    change = lambda r: float(np.subtract(*np.square(r["policy"]["rmse_nt"])))
    key = "added_grid" if p.schedule=="grid" else "incomplete"
    share = scope[key]["truth_known"]/scope["calendar"]["truth_known"]
    delta, scaled = change(scope["calendar"]), share*change(scope[key])
    if not np.isclose(delta, scaled, rtol=1e-9,atol=1e-8):
        raise ValueError("The full-calendar MSE difference does not reconcile")
    return dict(subset=key, weight=share, calendar_delta_mse_nt2=delta,
                weighted_subset_delta_mse_nt2=scaled, discrepancy_nt2=delta-scaled)


def study(run):
    reports, summary = {}, []
    for schedule in ("grid","hourly"):
        p = Panel.read(run, schedule)
        fixed = fixed_forecasts(run, p)
        if schedule=="grid":
            for name,values in fixed.items():
                export(run/"examples"/(name+".csv"),p.keys,values)
        pairs = [("native_tree","strict_tree"),("strict_tree","persistence"),("native_tree","persistence")]
        if schedule=="grid":
            pairs.extend([("surya","strict_tree"),("surya","persistence")])
        sections = {}
        for left,right in pairs:
            comparison = left+"_vs_"+right
            report = evaluate(p,fixed[left],fixed[right],[left,right])
            if comparison=="native_tree_vs_strict_tree":
                report["mse_identity"] = identity(report,p)
            sections[comparison] = report
            for scope,v in report["strata"].items():
                for mode in ("policy", "paired"):
                    scores = v[mode]
                    inter = scores["interval"] or {}
                    summary.append([schedule,scope,left,right,mode,v["eligible"],v["truth_known"],
                                    v["a"]["issued"],v["b"]["issued"],scores["n"],
                                    *(scores["rmse_nt"] or [None,None]),scores["delta_nt"],
                                    *(inter.get("delta_ci95_nt") or [None,None])])
        reports[schedule] = sections
    save(run/"study.json",reports)
    with (run/"scores.csv").open("x",encoding="utf-8",newline="") as f:
        writer = csv.writer(f,lineterminator="\n")
        writer.writerow(["schedule","scope","a","b","mode","eligible","verified","issued_a","issued_b",
                         "scored","a_rmse_nt","b_rmse_nt","a_minus_b_nt","lower95","upper95"])
        writer.writerows(summary)
    return reports
