"""Check the cost calculation by rebuilding schedules and evaluating both witnesses."""
import argparse
import json
import math
from pathlib import Path
import statistics
import sys

import numpy as np
from data import read, save, require, hashfile, PANELS
from check_inputs import rebuild
from check_scores import row_weights
from check_winners import ENTRIES, interior

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "benchmark"))
from possible_winners import analyze, from_csv


def simple():
    # The two policies favor A on y < 1/2 and y > 2 respectively. The
    # simultaneous minimum excess MSE is 2, attained at y = 1.5. This
    # witness misses first place by 1 in RMSE. Other completions may tie it.
    x = np.array([[[0., 1.], [3., 1.]]])
    def aa(v, ids, w):
        r = analyze(["A","B"], v, [np.nan]*len(v), w, (0,3), ids, near_first=True)
        return next(row for row in r["joint"] if row["winners"] == ["A","A"])
    r = aa(x, ["h"], [1])
    def verify(row):
        c = row["near_first"]
        require(row["feasible"] == "no" and
                np.allclose(c["minimum_mse_excess"], [2.,2.], rtol=0., atol=1.e-10)
                and math.isclose(c["minimum_rmse_excess_bounds"][1], 1.)
                and abs(c["minimum_rmse_excess_bounds"][0] - (math.sqrt(6.) - 2.)) < 1.e-10,
                "Known loss gap")
    verify(r)
    verify(aa(np.repeat(x, 2, axis=0), ["h","h"], [1,2]))
    different = np.array([[[0.,1.],[1.,1.]], [[1.,1.],[3.,1.]]])
    require(aa(different, ["a","b"], [1,1])["feasible"] == "yes" and
            aa(different, ["a","a"], [1,1])["feasible"] == "no", "Shared physical target")
    tied = aa(np.array([[[0.,2.],[2.,0.]]]), ["h"], [1])
    require(tied["feasible"] == "no" and
            max(tied["near_first"]["minimum_rmse_excess_bounds"]) < 1.e-10, "Tie is no strict win")
    observed = analyze(["A","B"], x, [0.], [1.], (0.,3.), near_first=True)
    require(len(observed["joint"]) == 1 and
            observed["joint"][0]["near_first"]["minimum_rmse_excess_bounds"] == [0.,0.],
            "Complete verification")
    with_ids = analyze(["A","B"], np.concatenate([x, np.zeros_like(x)]), [np.nan,np.nan],
                       [.5,.5], [0,3], ["one","two"], near_first=True)
    cost = next(r["near_first"] for r in with_ids["joint"] if r["winners"] == ["A","A"])
    require(cost["witness_rmse_excess"][0] > cost["witness_rmse_excess"][1],
            "Neutral target assignment")
    example = from_csv(HERE.parents[1]/"examples/shared-verification/near-first.csv",
                       [0,3], near_first=True)
    verify(next(r for r in example["joint"] if r["winners"] == ["A","A"]))


def compare_rows(actual, reference, keys):
    require(set(actual) == set(reference), "Changed columns")
    errors = []
    for field, value in reference.items():
        if field in keys or value == "":
            require(str(actual[field]) == str(value), "Changed key or count " + field)
        else:
            diff = abs(float(actual[field])-float(value))
            require(math.isfinite(diff) and diff < 2.e-6, "Inconsistent cost " + field)
            errors.append(diff)
    return max(errors, default=0.)


def summary_check(summary, pairs):
    groups = ["all", *PANELS, "same", "different", "beyond_pairs"]
    require(len(summary) == len(groups)*2, "Bad summary size")
    for i, record in enumerate(summary):
        key = groups[i % len(groups)]
        scope = "primary" if i < len(groups) else "wide_midnight"
        def enters(r):
            if r["scope"] != scope:
                return False
            if key in PANELS:
                return r["panel"] == key
            if key in ("same","different"):
                return (r["nominees"][0] == r["nominees"][1]) == (key == "same")
            return key == "all" or r["beyond_pairs"] == "1"
        pool = list(filter(enters, pairs))
        out = [r for r in pool if r["excluded"] == "1"]
        target = dict(scope=scope, group=key, pairs=len(pool), excluded=len(out))
        exact = list(target)
        for k in ("mse_cost","rmse_lower","rmse_upper"):
            ordered = sorted(float(r[k]) for r in out)
            for label, op in [("min",min), ("median",statistics.median), ("max",max)]:
                target[k+"_"+label] = op(ordered) if ordered else ""
        for text, threshold in [("0p1",.1), ("1",1.), ("5",5.)]:
            tally = {"above":0, "open":0, "within":0}
            for row in out:
                l, h = float(row["rmse_lower"]), float(row["rmse_upper"])
                case = "above" if l > threshold+1.e-7 else "within" if h <= threshold-1.e-7 else "open"
                tally[case] += 1
            for name, value in tally.items():
                column = name+"_"+text
                exact.append(column)
                target[column] = value
        compare_rows(record, target, exact)


def check(cache, folder, out):
    simple()
    plan = hashfile(HERE / "near-first-design.md")
    gate = json.loads((out / "cost-seal.json").read_bytes())
    require(gate["plan"] == plan and gate["program"] == hashfile(HERE/"near_first.py")
            and gate["api"] == hashfile(HERE.parents[1]/"benchmark/possible_winners.py")
            and gate["prior"] == hashfile(folder/"winner-check.json"), "Provenance")
    expected = {"summary.csv","pairs.csv","witnesses-local.npz"}
    require(set(gate["files"]) == expected and
            all(hashfile(out/n) == h for n,h in gate["files"].items()), "Signature check")
    pairs = read(out / "pairs.csv")
    summary = read(out / "summary.csv")
    lookup = {(r["panel"], r["phase"], r["low"], r["nominees"]): r for r in pairs}
    require(len(lookup) == len(pairs), "Duplicate pair")
    tables = read(folder / "joint-winners.csv")
    finite = [r for r in pairs if r["scope"]=="primary"]
    require(len(finite) == 586 and sum(int(r["excluded"]) for r in finite) == 81 and
            sum(int(r["beyond_pairs"]) for r in finite) == 11, "Original findings changed")
    counts = [0,0]
    exact = "scope panel phase low high nominees same excluded beyond_pairs".split()
    errors = []
    with np.load(out/"witnesses-local.npz", allow_pickle=False) as witnesses:
        unused = set(witnesses.files)
        for panel in PANELS:
            rows, y0, _ = rebuild(cache, folder, panel)
            x0 = np.array([[[float(r[k] or r[sub]) for k in ("relaxed","strict","median")]
                            for sub in ("constant","last")] for r in rows])
            ticks = np.array([r["issue_utc"][11:13] for r in rows])
            grp = np.array([r["group"] if panel in ("psp","solo") else "all" for r in rows])
            for g in tables:
                if g["panel"] != panel:
                    continue
                phase, low, high = g["phase"], int(g["low"]), int(g["high"])
                on = ticks == phase if phase != "pooled" else np.ones(len(ticks),bool)
                x, y = x0[on], y0[on]
                w = row_weights(grp[on], np.ones(len(x), bool))
                known = np.isfinite(y)
                ends = [w[:,None,None]*(x-np.where(known,y,t)[:,None,None])**2 for t in (low,high)]
                # Upper bound on the best RMSE of each policy from endpoint errors.
                b = math.sqrt(np.maximum(*ends).sum(axis=0).min(axis=1).max())
                for pair in g["contenders"].split():
                    row = lookup.pop((panel,phase,str(low),pair))
                    idx = [ENTRIES.index(v) for v in pair]
                    constraints = [(f,j,i) for f,i in enumerate(idx) for j in range(3) if i != j]
                    a, d = [np.column_stack([e[:,f,j]-e[:,f,i] for f,j,i in constraints]) for e in ends]
                    margin = interior(a,d)
                    excluded = margin <= 1.e-9
                    require((pair in g["removed"].split()) == excluded, "Inconsistent feasibility")
                    cost = max(0., -margin)
                    key = f"{panel}_{phase}_{low}_{pair}"
                    samples = witnesses[key]
                    unused.remove(key)
                    require(samples.shape == (2, int((~known).sum())) and
                            np.all((samples >= low) & (samples <= high)), "Witness domain")
                    direct = []
                    for trial in samples:
                        full_y = y.copy()
                        full_y[~known] = trial
                        losses = [np.dot(w, (x[:,f] - full_y[:,None])**2) for f in range(2)]
                        gaps = [line[i]-min(line) for line,i in zip(losses,idx)]
                        require(abs(max(gaps)-cost) < 2.e-6, "Witness not optimal for MSE")
                        direct.append(max(math.sqrt(line[i])-math.sqrt(min(line))
                                          for line,i in zip(losses,idx)))
                    reference = dict(scope="primary" if low == 125 else "wide_midnight",
                                     panel=panel, phase=phase, low=low, high=high, nominees=pair,
                                     same=int(idx[0] == idx[1]), excluded=int(excluded),
                                     beyond_pairs=int(pair in g["beyond_pairs"].split()),
                                     mse_cost=cost, mse_cost_upper=cost, best_upper=b,
                                     rmse_lower=math.sqrt(b*b + cost)-b, rmse_upper=min(direct),
                                     first_rmse=direct[0], alternative_rmse=direct[1])
                    errors.append(compare_rows(row, reference, exact))
                    require(0 <= float(row["rmse_lower"]) <= float(row["rmse_upper"])
                            and 0 <= float(row["mse_cost"]) <= float(row["mse_cost_upper"]),
                            "Inverted bound")
                    counts[int(low==0)] += 1
            print("Rebuilt", panel, flush=True)
    require(not lookup and not unused, "Extra pair or witness")
    summary_check(summary, pairs)
    rejected = []
    for label, action in [
        ("cost", lambda: compare_rows(dict(row, rmse_lower="-30.123"), reference, exact)),
        ("count", lambda: summary_check([dict(summary[0], pairs="-1")] + summary[1:], pairs)),
        ("entry", lambda: compare_rows(dict(row, nominees="XX"), reference, exact))]:
        try:
            action()
        except ValueError:
            rejected.append(label)
    require(len(rejected) == 3, "Accepted corruption")
    report = dict(status="passed", plan=plan, primary=counts[0], sensitivity=counts[1],
                  direct_witnesses=2*len(errors), maximum_discrepancy=max(errors),
                  rejected=rejected, seal=hashfile(out/"cost-seal.json"),
                  checker=hashfile(Path(__file__)))
    save(out/"checks.json", report)
    print("Passed", counts, "nominations and", report["direct_witnesses"], "assignments")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--cache", type=Path, required=True, help="Full input cache")
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="Near-first output directory")
    a = ap.parse_args()
    check(a.cache/"transfer", a.run/"transfer", a.out)
