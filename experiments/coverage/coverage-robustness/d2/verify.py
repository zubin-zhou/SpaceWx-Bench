"""Reconcile D2 policy scores and intervals without importing the reconstruction."""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path

import numpy as np


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def multiplicities(years):
    """Directly draw the calendar slot IDs, then count each slot in each replicate."""
    rng = np.random.default_rng(314159)
    for year in ("2023", "2024", "2025"):
        which = np.flatnonzero(years == year)
        size = len(which)
        starts = rng.integers(size, size=(4000, (size+223)//224))
        weights = np.zeros((4000, size), dtype=np.float64)
        for k, start in enumerate(starts):
            ids = ((start[:, None] + np.arange(224)) % size).ravel()[:size]
            weights[k] = np.bincount(ids, minlength=size)
        yield which, weights


def verify(run, folder):
    grid = run/"dst-grid"
    receipt = json.loads((folder/"receipt.json").read_bytes())
    for sub, key in ((folder,"outputs"), (grid,"inputs")):
        for n, h in receipt[key].items():
            if sha256((sub/n).read_bytes()).hexdigest() != h:
                raise ValueError(f"Changed file {n}")
    observations = read(grid/"inputs/grid.csv")
    trees = {r["issue_utc"]:r for r in read(grid/"baselines/grid.csv")}
    submitted = {(r["issue_utc"],r["target_utc"]):float(r["prediction"]) for r in read(folder/"ridge.csv")}
    if len(observations)!=8760 or len(trees)!=8760 or len(submitted)!=8760:
        raise ValueError("Missing issue")
    native, strict, ridge, last, truth, years, may = map(np.array, zip(*[
        (float(trees[o["issue_utc"]]["native_tree"]),float(trees[o["issue_utc"]]["strict_tree"] or "nan"),
         submitted[o["issue_utc"],o["target_utc"]],float(o["latest_dst"]),float(o["truth_nt"]),o["issue_utc"][:4],
         o["episode_id"]=="2024-05-10T19:00:00Z") for o in observations]))
    complete = np.isfinite(strict)
    all_rows = np.ones(len(native), bool)
    masks = dict(calendar=all_rows, incomplete=~complete, without_may=~may)
    masks.update({yr:years==yr for yr in np.unique(years)})
    methods = {"native":native, "strict":strict, "ridge":ridge}
    terms = {}
    for scope, keep in masks.items():
        for share, usable in [("", keep), ("paired_",keep & complete)]:
            if not usable.any():
                continue
            terms[scope,share,"n"] = usable
            for name, forecast in {"native":native, "ridge":ridge,
                    "strict_persistence":np.where(complete,strict,last),
                    "strict_ridge":np.where(complete,strict,ridge)}.items():
                terms[scope,share,name] = np.where(usable,(forecast-truth)**2,0.)
    x = np.column_stack(list(terms.values()))
    # The first row is the original roster. All other rows are bootstrap draws.
    draws = np.zeros((4001, x.shape[1]))
    draws[0] = x.sum(axis=0)
    for ix, w in multiplicities(years):
        draws[1:] += w @ x[ix]
    data = dict(zip(terms, draws.T))
    errors = []

    def match(actual, *expected):
        diff = np.abs(np.array(actual, float)-np.array(expected, float))
        if not np.all(diff < 1e-8):
            raise ValueError((actual,expected))
        errors.extend(diff.ravel())

    def gap(row, which, first, second):
        scope = row["scope"]
        n = data[scope,which,"n"]
        ra, rb = [np.sqrt(data[scope,which,t]/n) for t in (first,second)]
        d = ra-rb
        match([row[which+k] for k in ("n","a","b","delta","lo","hi")],
              n[0],ra[0],rb[0],d[0],*np.percentile(d[1:],[2.5,97.5]))

    pairs, states, changes = [read(folder/n) for n in ("pairs.csv","states.csv","changes.csv")]
    if (len(pairs),len(states),len(changes)) != (24,96,6):
        raise ValueError("Wrong table size")
    for row in pairs:
        a,b = row["pair"].split("_")
        tag = lambda t: t+"_"+row["fallback"] if t=="strict" else t
        gap(row,"",tag(a),tag(b))
        if row["scope"]=="incomplete" and "strict" in (a,b):
            match([row["paired_n"]],0)
        elif "strict" in (a,b):
            gap(row,"paired_",tag(a),tag(b))
        else:
            for field in ("n","a","b","delta","lo","hi"):
                match([row["paired_"+field]], row[field])
    for row in states:
        a,b = [methods[k] for k in row["pair"].split("_")]
        sel = masks[row["scope"]]
        keep = sel & (np.isfinite(a)==(row["state"] in ("a_only","both"))) & (
                      np.isfinite(b)==(row["state"] in ("b_only","both")))
        fallback = last if row["fallback"]=="persistence" else ridge
        ma,mb = [np.square(np.where(np.isfinite(f),f,fallback)[keep]-truth[keep]).sum() for f in (a,b)]
        match([row["n"],row["weight"],row["weighted_mse_delta"]],keep.sum(),keep.sum()/sel.sum(),(ma-mb)/sel.sum())
    for row in changes:
        scope = row["scope"]
        get = lambda tag: np.sqrt(data[scope,"",tag]/data[scope,"","n"])
        a,b,r = get("native"),get("strict_persistence"),get("strict_ridge")
        match([row[k] for k in ("delta_persistence","delta_ridge","change","lo","hi")],
              a[0]-b[0],a[0]-r[0],b[0]-r[0],*np.percentile((b-r)[1:],[2.5,97.5]))
    return {"status":"passed","scope":"Direct block counts and policy losses on reconstructed D2 forecasts",
            "inputs":receipt["outputs"],"checks":len(errors),"atol":1e-8,
            "max_abs_error":float(max(errors))}


if __name__=="__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--run",type=Path,required=True)
    args.add_argument("--out",type=Path,required=True)
    a = args.parse_args()
    result = verify(a.run,a.out)
    with (a.out/"verification.json").open("x",encoding="utf8",newline="\n") as f:
        f.write(json.dumps(result,indent=2,allow_nan=False)+"\n")
    print(result["checks"],result["max_abs_error"])
