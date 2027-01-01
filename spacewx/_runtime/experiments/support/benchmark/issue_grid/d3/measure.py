"""Score the prespecified D3 calendar contrasts. Ledger forecasts are used at 10 decimal places."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import pandas as pd


LEDGER = "ab843f718ee24a479575ae52804e1c23e38a8fc6d73094aa6751c456818502be"
PROTOCOL = "445e38d83b5c3627373e1e01b805fc8e70ff3454a79edf3b747d49d6f67d2b17"
SEED = 20261212
REPS = 10000
LOW, HIGH, CONSTANT = 125., 1000., 400.


def check(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def slopes(x, y):
    return np.sqrt(x) - np.sqrt(y)


def contrast(left, right):
    """Two vectors of per-orbit MSE. Each orbit is sampled once for both scores."""
    if not len(left):
        return None
    x, y = np.asarray(left), np.asarray(right)
    n = len(x)
    record = dict(orbits=n, a_rmse=math.sqrt(x.mean()), b_rmse=math.sqrt(y.mean()),
                  delta_rmse=float(slopes(x.mean(), y.mean())), delta_mse=float((x-y).mean()),
                  ci95=None, leave_one_orbit_out=None, a_lower=int((x < y).sum()), b_lower=int((x > y).sum()))
    if n >= 2:
        draws = np.random.default_rng(SEED).integers(n, size=(REPS, n))
        deltas = slopes(x[draws].mean(axis=1), y[draws].mean(axis=1))
        record["ci95"] = np.quantile(deltas, [.025, .975]).tolist()
        omitted = [float(slopes(np.delete(x, j).mean(), np.delete(y, j).mean())) for j in range(n)]
        record["leave_one_orbit_out"] = [min(omitted), max(omitted)]
    return record


def coverage(df):
    known = df.truth_kms.notna()
    base = {"eligible":len(df), "verified":int(known.sum()), "unknown":int((~known).sum()),
            "orbits":int(df.orbit.nunique()), "verified_orbits":int(df.orbit[known].nunique()),
            "mean_verified_kms":float(df.truth_kms.mean()) if known.any() else None}
    errors = {}
    for arm in ("constant", "latest_kms", "ar_kms", "relaxed_ar_kms", "strict_policy", "relaxed_policy"):
        valid = known & df[arm].notna()
        mse = (df[arm][valid] - df.truth_kms[valid])**2
        grouped = mse.groupby(df.orbit[valid]).mean()
        errors[arm] = dict(issued=int(df[arm].notna().sum()), scored=int(valid.sum()),
                           orbits=len(grouped), orbit_rmse=math.sqrt(grouped.mean()) if len(grouped) else None,
                           day_rmse=math.sqrt(mse.mean()) if len(mse) else None)
    return dict(**base, errors=errors)


def difficulty(a, b, arm):
    """Measured selection contrast, with the same instrument, estimator and orbit set on each side."""
    def losses(x):
        known = x[x[arm].notna() & x.truth_kms.notna()]
        sq = (known[arm]-known.truth_kms)**2
        return sq.groupby(known.orbit).agg(["mean", "count"])
    x, y = losses(a), losses(b)
    shared = sorted(set(x.index) & set(y.index))
    left, right = x.loc[shared], y.loc[shared]
    result = contrast(left["mean"], right["mean"])
    if result is None:
        return None
    result.update(a_n=int(left["count"].sum()), b_n=int(right["count"].sum()), orbit_ids=shared)
    if arm == "constant":
        def limits(z):
            sq = (z.constant-z.truth_kms)**2
            return [sq.fillna(loss).groupby(z.orbit).mean() for loss in (0., (HIGH-CONSTANT)**2)]
        al, au = limits(a)
        bl, bu = limits(b)
        common = sorted(set(al.index) & set(bl.index))
        result["all_truth_bounds"] = dict(orbits=len(common), orbit_ids=common,
           a_n=int(a.orbit.isin(common).sum()), b_n=int(b.orbit.isin(common).sum()),
           delta_rmse=[float(slopes(al.loc[common].mean(), bu.loc[common].mean())),
                       float(slopes(au.loc[common].mean(), bl.loc[common].mean()))])
    return result


def policy(df):
    """Conditional identification uses the SAME unknown speed on both sides at an issue."""
    measured = df[df.truth_kms.notna()]
    a = (measured.relaxed_policy - measured.truth_kms)**2
    b = (measured.strict_policy - measured.truth_kms)**2
    outcome = contrast(a.groupby(measured.orbit).mean(), b.groupby(measured.orbit).mean())
    # On identical forecasts the unknown truth has exactly zero influence on the gap.
    def delta(fill):
        y = df.truth_kms.fillna(fill)
        return (df.relaxed_policy - df.strict_policy) * (df.relaxed_policy + df.strict_policy - 2*y)
    ends = pd.concat([delta(LOW), delta(HIGH)], axis=1)
    bounds = [float(arr.groupby(df.orbit).mean().mean()) for arr in
              (ends.min(axis=1), ends.max(axis=1))]
    return dict(eligible=len(df), verified=len(measured), observed=outcome, all_orbits=int(df.orbit.nunique()),
                missing_truth_on_different_forecasts=int((df.truth_kms.isna() &
                                                            df.relaxed_policy.ne(df.strict_policy)).sum()),
                all_truth_delta_mse_bounds=bounds)


def audit(candidates, mission):
    z = candidates[candidates.in_domain == 1].copy()
    z["constant"] = CONSTANT
    z["strict_policy"] = z.ar_kms.fillna(CONSTANT)
    z["relaxed_policy"] = z.relaxed_ar_kms.fillna(CONSTANT)
    retained = z.legacy_member == 1
    sparse = z.reason == "sparse_history"
    missing = z.reason == "latest_missing"
    check(z.ar_kms.notna().equals(retained), "Legacy coverage changed")
    check(z.relaxed_ar_kms.notna().equals(~missing), "Relaxed coverage changed")
    check((z.relaxed_policy[~sparse] == z.strict_policy[~sparse]).all(), "Policy drift")
    check((z.latest_kms.isna() == missing).all(), "Last point unavailable")
    check((~retained == (missing | sparse)).all(), "Incorrect input gap classification")
    q = candidates[candidates.in_domain == 0]
    old = z[retained]
    targets = {"solo":(1051,443,381,6), "psp":(980,268,224,11)}
    check((len(candidates),len(old),int(old.truth_kms.count()),old.orbit.nunique()) == targets[mission],
          "Unexpected legacy issue or label counts")

    strata = {"calendar":z, "legacy":old, "added":z[~retained], "sparse":z[sparse],
              "latest_missing":z[missing], "complete_legacy":old[old.n24 == 24],
              "incomplete_legacy":old[old.n24 < 24]}
    effects = {}
    for one, two, methods in [
        ("added", "legacy", ("constant",)), ("latest_missing", "legacy", ("constant",)),
        ("sparse", "legacy", ("constant", "latest_kms", "relaxed_ar_kms")),
        ("incomplete_legacy", "complete_legacy", ("constant", "latest_kms", "relaxed_ar_kms"))]:
        effects[f"{one}_minus_{two}"] = {arm:difficulty(strata[one], strata[two], arm) for arm in methods}

    primary = policy(z)
    known = z[z.truth_kms.notna()].copy()
    diff = (known.relaxed_policy-known.truth_kms)**2 - (known.strict_policy-known.truth_kms)**2
    check((diff[known.reason != "sparse_history"] == 0).all(), "MSE drift on unchanged forecasts")
    contribution = float(diff.where(known.reason == "sparse_history", 0.).groupby(known.orbit).mean().mean())
    check(abs(primary["observed"]["delta_mse"]-contribution)<1e-8, "Loss decomposition failed")
    primary["sparse_mse_contribution"] = contribution
    by_orbit = {arc:{group:coverage(table[table.orbit == arc]) for group,table in strata.items()}
                for arc in sorted(z.orbit.unique())}
    return dict(candidate_days=len(candidates), outside=len(q),
                outside_previously_latest_missing=int(q.latest_kms.isna().sum()),
                strata={name:coverage(table) for name,table in strata.items()},
                measured_difficulty=effects, relaxed_minus_strict=dict(calendar=primary,sparse=policy(z[sparse])),
                by_orbit=by_orbit)


def run(ledger):
    check(digest(ledger) == LEDGER, "Ledger drift")
    check(digest(Path(__file__).with_name("protocol.md")) == PROTOCOL, "Protocol drift")
    table = pd.read_csv(ledger, float_precision="round_trip")
    check(len(table) == 2031 and not table.duplicated(["mission","issue_utc"]).any(), "Calendar integrity")
    return dict(ledger_sha256=LEDGER, protocol_sha256=PROTOCOL,
                units="RMSE in km/s, MSE in (km/s)^2", draws=REPS, seed=SEED,
                missing_truth_assumption_kms=[LOW,HIGH],
                directions={m:audit(table[table.mission == m], m) for m in ("solo","psp")})


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ledger", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    results = run(args.ledger)
    with args.out.open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(results, stream, indent=2, allow_nan=False)
        stream.write("\n")
    for m, report in results["directions"].items():
        print(m, report["measured_difficulty"]["added_minus_legacy"]["constant"])
        print(m, report["relaxed_minus_strict"]["calendar"])
