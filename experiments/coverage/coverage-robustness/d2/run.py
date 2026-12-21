"""D2 paired fallback, distinct-model and temporal-isolation checks."""
from pathlib import Path
import argparse
import csv
import json

import numpy as np

from forecast import FILES, check, digest, generate, hour, make, read_csv, stream

PROTOCOL = "d8a81a75cec55f2f93e7aa4673bf88d94f2c081e7af315a207f53887abf227dc"
INPUT = "366ad629e3ff70296efa5c6901c44b30fce3ac16ee2fa0a80300236316e8349a"
TREE = "1491ac045e96038a28169e59e4ebe8a2877d72e79fac2b5d364b459283c0239f"
DRAWS, STEP, SEED = 4000, 28*8, 314159


def write(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        table = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(rows)


def isolation(d, fits, issues, predictions, grid):
    """Hold all fits fixed. Poison every feature after each cut and change all score labels."""
    data = list(stream(d / "inputs"))
    labels = np.array([float(row["truth_nt"]) for row in grid])
    events = [row["episode_id"] for row in grid]
    trials = []
    for year in ("2023", "2024", "2025"):
        ix = [i for i, row in enumerate(issues) if row["issue_utc"].startswith(year)]
        for i in [ix[0], ix[len(ix)//2], ix[-1]]:
            end = hour(issues[i]["issue_utc"])
            poisoned = [(t, value if t <= end else value+777) for t, value in data]
            check(data[24+3*i][0] == end+1, "Cut clock error")
            # The legitimate model cannot see evaluation labels or events.
            def run_case(features, y, tags):
                good = list(generate(issues[:i+1], features, fits))
                # Both deliberately invalid controls peek beyond the forecast-time boundary.
                return good, features[24+3*i][1], (y[i], tags[i])
            before = run_case(data, labels, events)
            after = run_case(poisoned, labels+999, ["altered"]*len(events))
            check(before[0] == after[0] == predictions[:i+1], "Forecast or mask changed")
            check(before[1] != after[1] and before[2] != after[2], "Negative control failed")
            trials.append(issues[i]["issue_utc"])
    return dict(cuts=trials, feature_suffix_changed=True, test_labels_and_event_ids_changed=True,
                all_prefixes_unchanged=True, future_feature_control_detected=len(trials),
                future_label_control_detected=len(trials), scope="Frozen Ridge replay only")


def interval(a, b):
    z = a-b
    ok = np.isfinite(z)
    if ok.mean() < .95:
        return [None, None]
    return np.quantile(z[ok], [.025, .975]).tolist()


def design(years):
    rng = np.random.default_rng(SEED)
    desc = []
    for year in np.unique(years):
        rows = np.flatnonzero(years == year)
        n = len(rows)
        start = rng.integers(0, n, size=(DRAWS, (n+STEP-1)//STEP))
        stop = start + np.minimum(STEP, n-np.arange(0, n, STEP))
        desc.append((rows, start, stop))
    return desc


def contrast(mask, x, y, plan):
    """Paired RMSE on a measured set. x and y contain squared losses."""
    data = np.column_stack((mask, np.where(mask, x, 0), np.where(mask, y, 0)))
    agg = np.zeros((DRAWS, 3))
    for rows, start, end in plan:
        prefix = np.vstack([np.zeros(3), np.tile(data[rows], (2, 1)).cumsum(axis=0)])
        agg += (prefix[end] - prefix[start]).sum(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        a, b = np.sqrt(agg[:, 1:]/agg[:, :1]).T
    lo, hi = interval(a, b)
    if np.unique(np.flatnonzero(mask)//STEP).size < 2:
        lo = hi = None
    means = np.sqrt([x[mask].mean(), y[mask].mean()])
    return dict(n=int(mask.sum()), a=means[0], b=means[1],
                delta=means[0]-means[1], lo=lo, hi=hi), a-b


def score(out, y, strict, native, ridge, last, years, without_may):
    plan = design(years)
    pairs = [
        ("native_strict", native, strict, "persistence", last),
        ("native_strict", native, strict, "ridge", ridge),
        ("strict_ridge", strict, ridge, "persistence", last),
        ("native_ridge", native, ridge, "persistence", last),
    ]
    states, summary, changes = [], [], []
    scopes = dict(calendar=np.ones(len(y), bool), without_may=without_may,
                  incomplete=~np.isfinite(strict))
    scopes.update({year:years == year for year in np.unique(years)})
    for scope, subset in scopes.items():
        matched = []
        for name, a, b, kind, fallback in pairs:
            key = dict(scope=scope, pair=name, fallback=kind)
            fa, fb = np.isfinite(a), np.isfinite(b)
            xa, xb = np.where(fa, a, fallback), np.where(fb, b, fallback)
            losses_a, losses_b = (xa-y)**2, (xb-y)**2
            row, draws = contrast(subset, losses_a, losses_b, plan)
            both = subset & fa & fb
            paired = (contrast(both, losses_a, losses_b, plan)[0] if both.any() else
                      dict(n=0, a=None, b=None, delta=None, lo=None, hi=None))
            summary.append(dict(**key, **row, **{"paired_"+k:v for k, v in paired.items()}))
            if name == "native_strict":
                matched.append((row["delta"], draws))
            total = 0.
            for label, mask in [("both",fa & fb),("a_only",fa & ~fb),
                                ("b_only",~fa & fb),("neither",~fa & ~fb)]:
                keep = subset & mask
                gap = np.sum((xa[keep]-xb[keep])*(xa[keep]+xb[keep]-2*y[keep])) / subset.sum()
                states.append(dict(**key,state=label,n=int(keep.sum()),weight=keep.sum()/subset.sum(),
                                   weighted_mse_delta=gap))
                total += gap
            check(sum(s["n"] for s in states[-4:]) == subset.sum(), "Invalid state partition")
            check(abs(total-(row["a"]**2-row["b"]**2)) < 1e-8, "Loss attribution failed")
        (u, v), (w, z) = matched
        lo, hi = interval(z, v)
        # Common A cancels in each draw. Check by directly comparing the two B policies.
        p = np.where(np.isfinite(strict), strict, last)
        q = np.where(np.isfinite(strict), strict, ridge)
        checkrow, direct = contrast(subset, (p-y)**2, (q-y)**2, plan)
        np.testing.assert_allclose(direct, z-v, rtol=0, atol=1e-9)
        np.testing.assert_allclose(checkrow["delta"], w-u, rtol=0, atol=1e-9)
        changes.append(dict(scope=scope, delta_persistence=u, delta_ridge=w,
                            change=w-u, lo=lo, hi=hi))
    for i, old in [(0,(-.6936337112706639,-1.1482859487039412,-.2706347739343569)),
                   (4,(-.5170976522502038,-.9322735328932981,-.21720336642226373))]:
        np.testing.assert_allclose([summary[i][k] for k in ("delta","lo","hi")], old, atol=1e-9, rtol=0)
    write(out/"pairs.csv", summary)
    write(out/"states.csv", states)
    write(out/"changes.csv", changes)
    return summary, changes


def main(run, out):
    protocol = Path(__file__).with_name("protocol.md")
    from hashlib import sha256
    check(sha256(protocol.read_bytes().replace(b"\r\n",b"\n")).hexdigest() == PROTOCOL,
          "Unexpected study protocol")
    out.mkdir(exist_ok=False, parents=True)
    d = run/"dst-grid"
    fits, issues, forecasts, folds, err = make(run, out/"ridge.csv")
    # Only after writing the submission do we open the evaluation ledger.
    check(digest(d/"inputs/grid.csv") == INPUT and digest(d/"baselines/grid.csv") == TREE, "Ledger drift")
    grid, base = list(read_csv(d/"inputs/grid.csv")), list(read_csv(d/"baselines/grid.csv"))
    records = list(read_csv(out/"ridge.csv"))
    check(len(grid)==len(base)==len(records)==8760, "Wrong counts")
    for x, b, r in zip(grid, base, records):
        check(x["issue_utc"]==b["issue_utc"]==r["issue_utc"] and x["target_utc"]==r["target_utc"]
              and float(x["latest_dst"])==float(b["latest_dst"])
              and bool(b["strict_tree"])==(int(x["missing_cells"])==0), "Broken join")
    tests = isolation(d, fits, issues, forecasts, grid)
    y = np.array([float(x["truth_nt"]) for x in grid])
    last = np.array([float(x["latest_dst"]) for x in grid])
    years = np.array([x["issue_utc"][:4] for x in grid])
    without = np.array([x["episode_id"]!="2024-05-10T19:00:00Z" for x in grid])
    strict = np.array([float(x["strict_tree"] or "nan") for x in base])
    native = np.array([float(x["native_tree"]) for x in base])
    ridge = np.array([float(x["prediction"]) for x in records])
    check(np.isfinite([y, last, native, ridge]).all() and (~without).sum()==26
          and np.isfinite(strict).sum()==8055, "Changed coverage")
    table, changes = score(out,y,strict,native,ridge,last,years,without)
    result = dict(status="passed", protocol_sha256=PROTOCOL, inputs={**FILES, "inputs/grid.csv":INPUT,
                  "baselines/grid.csv":TREE}, n=len(ridge), fit=folds,
                  independent_prediction_max_error_nt=err, temporal_test=tests,
                  sampling=dict(seed=SEED,draws=DRAWS,circular_block_grid_issues=STEP),
                  outputs={name:digest(out/name) for name in ("ridge.csv","pairs.csv","changes.csv","states.csv")})
    (out/"receipt.json").write_bytes((json.dumps(result,indent=2,allow_nan=False)+"\n").encode())
    print("Verified D2 training and clocks.", changes[0], table[2])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    main(a.run, a.out)
