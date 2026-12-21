"""Compare measured reference difficulty and expanded versus strict issuance policies."""
import argparse
import csv
import io
import json
from datetime import date
from hashlib import sha256
from pathlib import Path

import numpy as np

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "benchmark" / "issue_grid"))
from numeric_identity import match

PROTOCOL = "1574c85b67553535f018deddd12098cb6f844462ef13b5bfe7e2560e613313a6"
IDENTITY = {
    "d1/ledger.csv": "015cacc82ebb398ae7e06119b1cebf308ceae421269c21af89688b37a13a2ff6",
    "d2/inputs/grid.csv": "366ad629e3ff70296efa5c6901c44b30fce3ac16ee2fa0a80300236316e8349a",
    "d2/baselines/grid.csv": "1491ac045e96038a28169e59e4ebe8a2877d72e79fac2b5d364b459283c0239f",
    "d3/ledger.csv": "ab843f718ee24a479575ae52804e1c23e38a8fc6d73094aa6751c456818502be",
}
MAY = "2024-05-10T19:00:00Z"


def require(ok, message):
    if not ok:
        raise ValueError(message)


def same(a, b):
    require(np.allclose(a, b, rtol=0., atol=1e-8), f"Reconciliation failed {a} vs {b}")


def read(args, name):
    parent, filename = name.split("/", 1)
    data = (getattr(args, parent) / filename).read_bytes()
    require(match(data, IDENTITY[name]), f"Rebuild original {name}")
    return list(csv.DictReader(io.StringIO(data.decode("utf-8")), strict=True))


def inputs(args):
    wind = read(args, "d1/ledger.csv")
    grid = read(args, "d2/inputs/grid.csv")
    baseline = read(args, "d2/baselines/grid.csv")
    ships = read(args, "d3/ledger.csv")
    for item, forecast in zip(grid, baseline, strict=True):
        require(all(item[k] == forecast[k] for k in ("issue_utc", "missing_cells"))
                and float(item["latest_dst"]) == float(forecast["latest_dst"]), "D2 alignment")
        item.update(forecast)
    yield "D1", "Wind", wind
    yield "D2", "Dst", grid
    for target in ("solo", "psp"):
        yield "D3", target, [r for r in ships if r["mission"] == target and r["in_domain"] == "1"]


def weights(mask, orbits):
    w = np.zeros(len(mask))
    if orbits is None:
        w[mask] = 1. / mask.sum()
    else:
        labels, inverse, counts = np.unique(orbits[mask], return_inverse=True, return_counts=True)
        require(len(labels) == len(np.unique(orbits)), "Original shared orbits lost")
        w[mask] = 1. / (len(labels) * counts[inverse])
    return w


def interval(task, rows, orbits, a_err, b_err):
    """Preserve calendar masks. Nonparticipating errors are NaN."""
    valid_a, valid_b = np.isfinite(a_err), np.isfinite(b_err)
    rng = np.random.default_rng(20261212 if task == "D3" else 314159)
    reps = {"D1": 2000, "D2": 4000, "D3": 10000}[task]
    if orbits is not None:
        ids = np.unique(orbits)
        mse = np.array([[np.nanmean(err[orbits == arc]**2) for err in (a_err,b_err)] for arc in ids])
        require(np.isfinite(mse).all(), "Shared orbit requirement")
        draws = rng.integers(len(ids), size=(reps,len(ids)))
        a, b = np.sqrt(mse[draws].mean(axis=1)).T
        groups = [len(ids),len(ids)]
    else:
        dates = [date.fromisoformat(r["issue_utc"][:10]) for r in rows]
        years = np.array([d.year for d in dates])
        elapsed = np.array([(d-date(d.year,1,1)).days for d in dates])
        table = np.column_stack([np.nan_to_num(a_err)**2, valid_a, np.nan_to_num(b_err)**2, valid_b])
        groups = np.zeros(2, dtype=int)
        sums = np.zeros((reps,4))
        for year in np.unique(years):
            sel = years == year
            vals = table[sel]
            ids = elapsed[sel] // (27 if task == "D1" else 28)
            terms = np.add.reduceat(vals, np.unique(ids, return_index=True)[1], axis=0)
            groups += np.sum(terms[:,[1,3]] > 0, axis=0)
            if task == "D1":
                draws = rng.integers(len(terms),size=(reps,len(terms)))
                sums += terms[draws].sum(axis=1)
            else:
                widths = np.minimum(28*8,len(vals)-np.arange(0,len(vals),28*8))
                starts = rng.integers(len(vals),size=(reps,len(widths)))
                prefix = np.vstack([np.zeros(4),np.cumsum(np.tile(vals,(2,1)),axis=0)])
                sums += (prefix[starts+widths] - prefix[starts]).sum(axis=1)
        x,n,y,m = sums[(sums[:,1]>0) & (sums[:,3]>0)].T
        a,b = np.sqrt(x/n),np.sqrt(y/m)
    ci = [None,None]
    if min(groups)>=2 and len(a)>=.95*reps:
        ci = np.quantile(a-b,[.025,.975]).tolist()
    return dict(lower95=ci[0], upper95=ci[1], draws=reps, valid_draws=len(a),
                groups_a=int(groups[0]), groups_b=int(groups[1]))


def summarize(task, target, rows):
    unit = "km/s" if task=="D3" else "nT"
    base = dict(task=task, target=target, unit=unit)
    n = len(rows)

    def col(key):
        return np.array([float(r[key]) if r[key] else np.nan for r in rows])

    y = col("truth_kms" if task=="D3" else "truth_nt")
    observed = np.isfinite(y)
    orbits = None
    all_rows = np.ones(n,dtype=bool)
    scopes = {"calendar":all_rows}
    if task == "D1":
        retained = col("complete")==1
        expanded, strict = col("filled_nt"), col("strict_nt")
        references = {"training_mean":col("mean_nt")}
        fallbacks = {"persistence":col("persistence_nt"), "field_ridge":col("strong_nt")}
    elif task == "D2":
        retained = col("missing_cells")==0
        expanded, strict = col("native_tree"), col("strict_tree")
        references = {"persistence":col("latest_dst"), "zero_exploratory":np.zeros(n)}
        fallbacks = {"persistence":col("latest_dst")}
        scopes["without_may_episode"] = np.array([r["episode_id"]!=MAY for r in rows])
        for year in ("2023","2024","2025"):
            scopes[year] = np.array([r["issue_utc"][:4]==year for r in rows])
    else:
        orbits = np.array([r["orbit"] for r in rows])
        retained = col("legacy_member")==1
        expanded, strict = col("relaxed_ar_kms"), col("ar_kms")
        references = fallbacks = {"fixed_400":np.full(n,400.)}

    issued = np.isfinite(expanded)
    require(np.array_equal(np.isfinite(strict),retained), "Strict issuance differs from the gate")
    require(np.array_equal(expanded[retained],strict[retained]), "Old forecasts must agree")
    newly = issued & ~retained
    selection, policy = [], []

    for scope, eligible in scopes.items():
        measured = eligible & observed
        old = measured & retained
        added = measured & ~retained
        counts = dict(scheduled=int(eligible.sum()), measured=int(measured.sum()),
                      retained=int((eligible & retained).sum()), retained_measured=int(old.sum()),
                      retained_unknown=int((eligible & retained & ~observed).sum()),
                      excluded=int((eligible & ~retained).sum()), excluded_measured=int(added.sum()),
                      excluded_unknown=int((eligible & ~retained & ~observed).sum()))

        def rmse(pred, mask):
            return float(np.sqrt(weights(mask,orbits)[mask] @ ((pred[mask]-y[mask])**2)))

        for label, pred in references.items():
            require(np.isfinite(pred).all(), "Unavailable difficulty reference")
            a, b = rmse(pred,added),rmse(pred,old)
            ci = interval(task,rows,orbits,np.where(added,pred-y,np.nan),np.where(old,pred-y,np.nan))
            selection.append(dict(**base,scope=scope,reference=label,**counts,
                                  excluded_rmse=a,retained_rmse=b,all_measured_rmse=rmse(pred,measured),
                                  excluded_minus_retained=a-b,**ci))

        for label, fallback in fallbacks.items():
            require(np.isfinite(fallback).all(), "Unavailable fallback")
            a,b = np.where(issued,expanded,fallback),np.where(retained,strict,fallback)
            x,z = rmse(a,measured),rmse(b,measured)
            common_a,common_b = rmse(expanded,old),rmse(strict,old)
            ci = interval(task,rows,orbits,np.where(measured,a-y,np.nan),np.where(measured,b-y,np.nan))
            # Keep original measured-orbit denominators even inside the newly served subset.
            w = weights(measured,orbits)
            mask = measured & newly
            mass = float(w[mask].sum())
            contribution = float(w[mask] @ ((a[mask]-y[mask])**2 - (b[mask]-y[mask])**2))
            same(contribution,x*x-z*z)
            same(common_a,common_b)
            if task == "D3":
                def bound(v):
                    return (a-b)*(a+b-2*np.where(observed,y,v))
                lo, hi = bound(125.),bound(1000.)
                whole = weights(eligible,orbits)
                bounds = [float(whole @ op(lo,hi)) for op in (np.minimum,np.maximum)]
            else:
                bounds = [None,None]
            policy.append(dict(**base,scope=scope,fallback=label,**counts,
                common_issued=int((eligible&retained).sum()),common_measured=int(old.sum()),common_rmse=common_a,
                common_delta=common_a-common_b,new_issues=int((eligible&newly).sum()),new_measured=int(mask.sum()),
                still_unissued=int((eligible&~issued).sum()),different_unverified=int((eligible&~observed&(a!=b)).sum()),
                expanded_rmse=x,strict_rmse=z,expanded_minus_strict=x-z,**ci,
                new_measured_weight=mass,new_conditional_mse_gap=contribution/mass,
                weighted_mse_contribution=contribution,measured_mse_gap=x*x-z*z,
                calendar_lower_mse=bounds[0],calendar_upper_mse=bounds[1]))
    return selection,policy


def write_csv(path, rows):
    with path.open("x",encoding="utf-8",newline="") as stream:
        writer = csv.DictWriter(stream,list(rows[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for option in ("d1","d2","d3","out"):
        p.add_argument("--"+option,type=Path,required=True)
    args = p.parse_args()
    require(sha256(Path(__file__).with_name("protocol.md").read_bytes()).hexdigest()==PROTOCOL,
            "Protocol changed")
    raw_hashes = {k:sha256((getattr(args,k.split("/",1)[0])/k.split("/",1)[1]).read_bytes()).hexdigest()
                  for k in IDENTITY}
    report = dict(protocol_sha256=PROTOCOL, input_sha256=raw_hashes, selection=[], policy=[])
    for task, target, rows in inputs(args):
        a,b = summarize(task,target,rows)
        report["selection"].extend(a)
        report["policy"].extend(b)
    args.out.mkdir(parents=True,exist_ok=False)
    for name in ("selection","policy"):
        write_csv(args.out/(name+".csv"),report[name])
    (args.out/"report.json").write_bytes((json.dumps(report,indent=2,allow_nan=False)+"\n").encode())
    print("Wrote selection.csv, policy.csv and report.json")


if __name__=="__main__":
    main()
