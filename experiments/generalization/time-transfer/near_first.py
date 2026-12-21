"""A post hoc magnitude check on the four fixed D3 panels.

Run after the CPU workflow. Nothing is refitted or downloaded. Synthetic
witness values stay local and never enter model training or evaluation.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import numpy as np

from data import PANELS, hour, save, read, write, hashfile, require
from leaderboard import check_panel, NAMES, RULES, HERE, PLAN, stream, weights, analyze

DESIGN = "e7cfb57e693bf3c712d2fe047a724e815f9712e25824c799cdb5d24f2a2be3d7"
THRESHOLDS = (("0p1", 0.1), ("1", 1.), ("5", 5.))
BUFFER = 1.e-7


def summarize(rows):
    def describe(group, subset, scope):
        x = [r for r in subset if r["excluded"]]
        item = dict(scope=scope, group=group, pairs=len(subset), excluded=len(x))
        for field in ("mse_cost", "rmse_lower", "rmse_upper"):
            values = [r[field] for r in x]
            for name, op in (("min", min), ("median", np.median), ("max", max)):
                item[field + "_" + name] = float(op(values)) if x else ""
        for k, threshold in THRESHOLDS:
            above = sum(r["rmse_lower"] > threshold + BUFFER for r in x)
            within = sum(r["rmse_upper"] <= threshold - BUFFER for r in x)
            item.update({"above_" + k: above, "within_" + k: within,
                         "open_" + k: len(x) - above - within})
        return item

    for scope in ("primary", "wide_midnight"):
        part = [r for r in rows if r["scope"] == scope]
        yield describe("all", part, scope)
        for panel in PANELS:
            yield describe(panel, [r for r in part if r["panel"] == panel], scope)
        for same in (True, False):
            yield describe("same" if same else "different",
                           [r for r in part if bool(r["same"]) == same], scope)
        yield describe("beyond_pairs", [r for r in part if r["beyond_pairs"]], scope)


def run_transfer(cache, folder, dest):
    require(hashfile(HERE / "near-first-design.md") == DESIGN, "Changed magnitude plan")
    plan = HERE / "leaderboard-design.md"
    require(hashfile(plan) == PLAN, "Changed original design")
    doc = json.loads((folder / "winner-check.json").read_bytes())
    require(doc["status"] == "passed" and
            all(hashfile(folder/k) == v for k, v in doc["files"].items()), "Previous winner audit")
    seal = json.loads((folder / "forecast-seal.json").read_bytes())
    grid = read(folder / "joint-winners.csv")
    require(len(grid) == 104, "Original schedules")
    dest.mkdir(parents=True, exist_ok=False)
    pairs, witnesses = [], {}
    for panel in PANELS:
        path = folder / (panel + "-issuance-local.csv")
        data = read(path)
        check_panel(panel, path, seal, data, plan.read_text(encoding="utf8"))
        vals, _ = stream(cache, panel)
        targets = np.array([r["target_utc"] for r in data])
        y = np.array([vals.get(hour(k), np.nan) for k in targets])
        group = np.array([r["group"] for r in data])
        phases = np.array([r["issue_utc"][11:13] for r in data])
        raw = np.array([[float(r[k] or "nan") for k in ("relaxed","strict","median")]
                        for r in data])
        backup = np.array([[float(r[k]) for k in RULES] for r in data])
        completed = np.where(np.isnan(raw[:, None, :]), backup[:, :, None], raw[:, None, :])
        for g in grid:
            if g["panel"] != panel:
                continue
            phase = g["phase"]
            lo, hi = int(g["low"]), int(g["high"])
            main = lo == 125
            idx = (phases == phase) if phase != "pooled" else np.ones(len(y), bool)
            names = targets[idx]
            require(len(set(names)) == len(names), "Duplicate target within phase")
            wt = weights(group[idx], np.ones(len(names), bool), panel in ("solo_later","pvo"))
            def witness(ids, first, second):
                key = f"{panel}_{phase}_{lo}_" + "".join(NAMES[i] for i in ids)
                require(key not in witnesses, "Repeated witness")
                witnesses[key] = np.stack([first, second])
            result = analyze(NAMES, completed[idx], y[idx], wt, [lo, hi], names,
                             near_first=True, witness=witness)
            items = result["joint"]
            require(g["contenders"].split() == ["".join(r["winners"]) for r in items],
                    "Changed nominal pairs")
            for r in items:
                label = "".join(r["winners"])
                excluded = label in g["removed"].split()
                beyond = label in g["beyond_pairs"].split()
                require(r["feasible"] == ("no" if excluded else "yes") and
                        beyond == r.get("all_pairs_pass", False), "Changed original ranking")
                costs = r["near_first"]
                dl, du = costs["minimum_mse_excess"]
                lower, upper = costs["minimum_rmse_excess_bounds"]
                r1, r2 = costs["witness_rmse_excess"]
                pairs.append(dict(scope="primary" if main else "wide_midnight",
                                  panel=panel, phase=phase, low=lo, high=hi, nominees=label,
                                  same=int(label[0] == label[1]), excluded=int(excluded),
                                  beyond_pairs=int(beyond), mse_cost=dl, mse_cost_upper=du,
                                  best_upper=costs["best_rmse_upper"], rmse_lower=lower,
                                  rmse_upper=upper, first_rmse=r1, alternative_rmse=r2))
        print("Checked nominations", panel, flush=True)
    require(len(pairs) == len(witnesses), "Missing witnesses")
    write(dest / "pairs.csv", pairs)
    write(dest / "summary.csv", list(summarize(pairs)))
    np.savez_compressed(dest / "witnesses-local.npz", **witnesses)
    save(dest / "cost-seal.json",
         dict(created_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
              plan=DESIGN, program=hashfile(Path(__file__)),
              api=hashfile(HERE.parents[1] / "benchmark/possible_winners.py"),
              prior=hashfile(folder / "winner-check.json"),
              files={n: hashfile(dest/n) for n in ("pairs.csv","summary.csv","witnesses-local.npz")}))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", required=True, type=Path)
    p.add_argument("--cache", type=Path, help="Default RUN/inputs")
    p.add_argument("--out", type=Path, help="New output path, default RUN/near-first")
    a = p.parse_args()
    cache = a.cache or a.run / "inputs"
    dest = a.out or a.run / "near-first"
    run_transfer(cache / "transfer", a.run / "transfer", dest)
    from check_near_first import check
    check(cache / "transfer", a.run / "transfer", dest)
