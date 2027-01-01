"""Regenerate D3 calendar membership before input selection. See protocol.md."""
from pathlib import Path
from hashlib import sha256
import argparse
import json
import sys

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PROTOCOL = "445e38d83b5c3627373e1e01b805fc8e70ff3454a79edf3b747d49d6f67d2b17"
CORE = {
    "results/receipts.json": "ca2a713d2a5b7ea0a797c72d8e9498e1bc403a6e777126b50ebcf86461e11602",
    "vector_hashes.json": "2b6d04b1b927c710a7617166be6d3f9ed19b8755408c8c4185c3fc6bf8eced73",
    "build.py": "1d1a1e53a39da5f657720bfcd49c94c3575992c38d32325a1b822e2465348fed",
    "forecast.py": "bdf3e40a0c1c3f4394b9f6b631c14083c99453cffb53093953e5042fefaad8b6",
    "forecast_protocol.md": "91813d0e31c2596cb54b476ccd424ab971b5a3db65c95a903c144fd212281a9b",
}
ROSTER = "23706b494d62ed3fa07732917763151ce2d57493fde9adb4fdae8f890272217d"
# Projection of v1.1.0 daily_pairs.csv (sha256 b2c815c54784152099f59cd6098b59573845ee7bfee2fb565c8873aa08e1ce64)
# Keep mission,orbit,issue,target,last,ar,truth in original order and 10-decimal precision, LF, no header.
PAIRS = "1768963aa297008c18376d7289498e3563ab5014ef54e99bc9f30e09c870c07f"
H = pd.Timedelta(hours=1)


def check(cond, text):
    if not cond:
        raise ValueError(text)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, result):
    path.write_bytes((json.dumps(result, indent=2, allow_nan=False) + "\n").encode())


def validate(core, data):
    check(digest(HERE / "protocol.md") == PROTOCOL, "Protocol changed")
    for name, expected in CORE.items():
        check(digest(core / name) == expected, f"Core changed: {name}")
    vector = json.loads((core / "vector_hashes.json").read_bytes())
    inputs = json.loads((core / "results/receipts.json").read_bytes())["files"]
    hashes = {}
    for role, cfg in inputs.items():
        rec = json.loads((data / f"{role}_receipt.json").read_bytes())
        check(rec["file"] == cfg["file"], f"Unexpected filename for {role}")
        content = (data / cfg["file"]).read_bytes()
        check(sha256(content).hexdigest() == rec["sha256"] and len(content) == rec["bytes"], role)
        if role in vector:
            table = json.loads(content)["result"].split("$$SOE")[1].split("$$EOE")[0]
            identity = sha256(table.encode()).hexdigest()
            check(identity == vector[role], f"Changed JPL vectors for {role}")
        else:
            identity = rec["sha256"]
            check(identity == cfg["sha256"], f"Changed annual file for {role}")
        hashes[role] = identity
    check(len(hashes) == 16, "Expected 14 years and 2 trajectories")
    return hashes


def candidates(build, data, mission):
    """The orbit grid and geometry use no plasma or QC data."""
    epoch, radius, orbits = build.orbit_data(data, mission)
    records = []
    for arc in orbits:
        if arc["role"] == "crosses_cut":
            continue
        start = (arc["start"] + 25 * H).ceil("D")
        for t in pd.date_range(start, arc["end"] - 25 * H, freq="D"):
            check(arc["start"] <= t - 25 * H and t + 25 * H <= arc["end"], "Orbit boundary")
            check((arc["role"] == "test" and t - 25 * H >= build.CUT)
                  or (arc["role"] == "train" and t + 25 * H <= build.CUT), "Split boundary")
            records.append((mission, arc["id"], arc["role"], t, t+24*H, t-2*H))
    z = pd.DataFrame(records, columns="mission orbit split issue target last_bin".split())
    check(z.issue.is_unique, "Duplicate schedule")
    # Explicitly convert both clocks to nanoseconds before interpolation.
    mids = pd.DatetimeIndex(z.last_bin + pd.Timedelta(minutes=30)).as_unit("ns").asi8
    z["radius_au"] = np.interp(mids, epoch.as_unit("ns").asi8, radius, left=np.nan, right=np.nan)
    check(np.isfinite(z.radius_au).all(), "Missing geometry")
    z["in_domain"] = (z.radius_au >= .32) & (z.radius_au < .80)

    obs, _ = build.prepare(data, mission)
    hist = np.column_stack([obs.vr.reindex(z.issue - lag*H).to_numpy() for lag in range(2, 26)])
    z["last"] = hist[:, 0]
    z["n6"] = np.isfinite(hist[:, :6]).sum(axis=1)
    z["n24"] = np.isfinite(hist).sum(axis=1)
    present = z["last"].notna()
    check(np.array_equal(obs.r.reindex(z.last_bin).notna().to_numpy(), present.to_numpy()),
          "Last observation and original geometry availability disagree")
    check(np.allclose(obs.r.reindex(z.last_bin[present]).to_numpy(), z.radius_au[present],
                      rtol=0, atol=1e-12), "Radius drift on represented input hours")
    sparse = (z.n6 < 4) | (z.n24 < 18)
    z["state"] = np.select([~present, ~z.in_domain, sparse],
                           ["latest_missing", "outside", "sparse_history"], default="ready")
    z["reason"] = np.where(z.in_domain, z.state, "outside")
    z["legacy_member"] = z.state == "ready"
    return z, obs.vr


def string_time(x):
    return x.dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def csv_bytes(z, header=True):
    return z.to_csv(index=False, header=header, float_format="%.10f", lineterminator="\n").encode()


def rebuild(core, data, out):
    hashes = validate(core, data)
    sys.path.insert(0, str(core))
    import build
    import forecast
    for module in (build, forecast):
        check(Path(module.__file__).resolve() == (core / (module.__name__+".py")).resolve(), "Wrong import")
    predictor, fit, test, measurements, roster = {}, {}, {}, {}, []
    for m in ("psp", "solo"):
        frame, measurements[m] = candidates(build, data, m)
        roster.append(frame)
        train = frame[(frame.split == "train") & frame.legacy_member].copy()
        train["truth"] = measurements[m].reindex(train.target).to_numpy()
        train = train.dropna(subset=["truth"])
        check((train.target + H <= build.CUT).all(), "Train cutoff")
        predictor[m], fit[m] = forecast.estimator(train, ["last"])
        fit[m]["last_training_target_end_utc"] = (train.target.max() + H).isoformat()
        test[m] = frame[frame.split == "test"].copy()

    pairs, ledger = [], []
    for source, m in (("psp", "solo"), ("solo", "psp")):
        z = test[m]
        available = z.in_domain & z["last"].notna()
        z["relaxed_ar_kms"] = np.nan
        z.loc[available, "relaxed_ar_kms"] = predictor[source](z.loc[available, ["last"]])
        z["ar_kms"] = z.relaxed_ar_kms.where(z.legacy_member)
        check(z.ar_kms.notna().equals(z.legacy_member), "Legacy coverage")
        check(z.relaxed_ar_kms.notna().equals(available), "Relaxed coverage")
        # No model inputs or test predictions are constructed from verifying labels.
        z["truth_kms"] = measurements[m].reindex(z.target).to_numpy()
        pairs.append(z[z.legacy_member].copy())
        ledger.append(z)

    original = pd.concat(roster, ignore_index=True)
    original["has_target"] = [int(t in measurements[m].index) for m, t in zip(original.mission, original.target)]
    original = original.rename(columns={"n24":"hours"})
    for col in ("issue", "target", "last_bin"):
        original[col] = original[col].map(lambda t: t.isoformat())
    fields = "mission orbit split issue target last_bin state hours has_target".split()
    roster_hash = sha256(csv_bytes(original[fields])).hexdigest()
    check(len(original) == 4002 and roster_hash == ROSTER, f"Roster mismatch {roster_hash}")
    historical = pd.concat(pairs, ignore_index=True)
    for col in ("issue", "target"):
        historical[col] = historical[col].map(lambda t: t.isoformat())
    columns = "mission orbit issue target last ar_kms truth_kms".split()
    pair_hash = sha256(csv_bytes(historical[columns], header=False)).hexdigest()
    check(len(historical) == 711 and pair_hash == PAIRS, f"Reference mismatch {pair_hash}")
    z = pd.concat(ledger, ignore_index=True)
    z["issue_utc"], z["target_utc"] = string_time(z.issue), string_time(z.target)
    z["latest_kms"] = z["last"]
    fields = ("mission orbit issue_utc target_utc radius_au in_domain legacy_member latest_kms "
              "n6 n24 reason ar_kms relaxed_ar_kms truth_kms").split()
    out.mkdir(exist_ok=False, parents=True)
    files = {}
    def write(name, table):
        path = out / name
        path.write_bytes(csv_bytes(table))
        files[name] = digest(path)
    for m in ("solo", "psp"):
        q = z[(z.mission == m) & z.in_domain]
        keys = ["issue_utc", "target_utc"]
        write(m+"-issues.csv", q[keys].assign(prediction=""))
        inputs = q[keys+["orbit", "radius_au", "latest_kms", "n6", "n24"]].copy()
        lags = np.column_stack([measurements[m].reindex(q.issue-lag*H).to_numpy() for lag in range(2,26)])
        check(np.array_equal(lags[:,0], q.latest_kms.to_numpy(), equal_nan=True)
              and np.array_equal(np.isfinite(lags[:,:6]).sum(axis=1), q.n6.to_numpy())
              and np.array_equal(np.isfinite(lags).sum(axis=1), q.n24.to_numpy()), "Lag serialization")
        for j in range(24):
            inputs[f"vr_t_minus_{j+2}"] = lags[:,j]
        write(m+"-features.csv", inputs)
        for arm in ("ar_kms", "relaxed_ar_kms"):
            write(m+"-"+arm+".csv", q[keys].assign(prediction=q[arm]).dropna())
    for col in ("in_domain", "legacy_member"):
        z[col] = z[col].astype(int)
    write("ledger.csv", z[fields])
    save(out / "reconstruction.json", dict(protocol_sha256=PROTOCOL, core_sha256=CORE,
         observations_and_vector_tables=hashes, roster_sha256=roster_hash, roster_rows=len(original),
         projected_pairs_sha256=pair_hash, pairs=len(historical), source_ar=fit, files=files))
    print(f"Matched {len(original)} legacy roster rows and {len(historical)} AR pairs. Wrote {len(z)} test candidates.")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for option in ("core", "data", "out"):
        cli.add_argument("--"+option, type=Path, required=True)
    args = cli.parse_args()
    rebuild(args.core.resolve(), args.data.resolve(), args.out.resolve())
