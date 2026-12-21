"""Offline C5 sensitivity analysis for missing verification labels (Python standard library)."""
import argparse
import csv
import hashlib
import json
import math
from collections import defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
HOUR = timedelta(hours=1)
CUT = datetime(2023, 1, 1, tzinfo=timezone.utc)
DIRECTIONS = [("psp", "solo", 119, 443, 381, 6), ("solo", "psp", 84, 268, 224, 11)]
LOCKS = {
    "kit/c5/core/build.py": "1d1a1e53a39da5f657720bfcd49c94c3575992c38d32325a1b822e2465348fed",
    "kit/c5/score.py": "9e21320c070da70107379c7cc22c73f150afc32e1b61ae707ad756779a5695bc",
    "kit/c5/core/results/receipts.json": "ca2a713d2a5b7ea0a797c72d8e9498e1bc403a6e777126b50ebcf86461e11602",
    "replay/c5/base/orbits.csv": "66dae4853ffb9a63259d0f3fded5734b67f1464e8c81ee3cc72b8d279384d1a9",
    "replay/c5/base/daily_roster.csv": "23706b494d62ed3fa07732917763151ce2d57493fde9adb4fdae8f890272217d",
    "replay/c5/base/daily_pairs.csv": "b2c815c54784152099f59cd6098b59573845ee7bfee2fb565c8873aa08e1ce64",
    "replay/c5/frozen/chronos2.csv": "4d634a38af65fe435243887875021b6bf3c9d76702f9976790ee3de5b4a94007",
    "replay/c5/frozen/score.json": "c994d751a71c7e32437c4bb4e924b63dcc90ff64db37eb818ec25ae197b16e57",
    "protocol.md": "5c5f2306017504219f7c26f5979b0c7c6e0a48a4818a38b86584e48e084c7f73",
}


def require(test, message):
    if not test:
        raise ValueError(message)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def key(row):
    return row["mission"], row["issue"], row["target"]


def indexed(records):
    result = {key(r): r for r in records}
    require(len(records) == len(result), "Duplicate issue and target")
    return result


def clock(value):
    t = datetime.fromisoformat(value.replace("Z", "+00:00"))
    require(t.utcoffset() == timedelta(0), "Expected UTC")
    return t


def quantile(values, probability):
    position = probability * (len(values) - 1)
    left = int(position)
    return values[left] + (position-left) * (values[math.ceil(position)]-values[left])


def training_range(source, count, roster, orbits, manifest, cache):
    selected = [r for r in roster if r["mission"] == source and r["split"] == "train"
                and r["state"] == "ready" and r["has_target"] == "1"]
    require(len(selected) == count and len(indexed(selected)) == count, "Source training roster changed")
    wanted = set()
    for r in selected:
        orbit = orbits[source, r["orbit"]]
        t, y = clock(r["issue"]), clock(r["target"])
        require(orbit["role"] == "train" and clock(orbit["start"]) <= t-25*HOUR and
                y == t+24*HOUR and y+HOUR <= clock(orbit["end"]) <= CUT, "Training time or orbit mismatch")
        wanted.add(y)
    require(len(wanted) == count, "Repeated training target")
    values, files = {}, {}
    for year in sorted({t.year for t in wanted}):
        spec = manifest["files"][f"{source}_annual_{year}"]
        raw = cache / spec["file"]
        require(raw.name == spec["file"] and digest(raw) == spec["sha256"] and
                raw.stat().st_size == spec["bytes"], f"Wrong frozen source file {raw.name}")
        files[raw.name] = spec["sha256"]
        start = datetime(year, 1, 1, tzinfo=timezone.utc)
        # Fixed-width COHO RTN speed and density columns from the registered builder.
        with raw.open(encoding="ascii") as f:
            for line in f:
                require(int(line[:4]) == year, "COHO year changed")
                t = start + timedelta(days=int(line[4:8])-1, hours=int(line[8:11]))
                if t in wanted:
                    speed, density = float(line[68:76]), float(line[116:124])
                    require(t not in values and 125 <= speed <= 1000 and 0.01 <= density <= 9500,
                            "Frozen eligible source label failed quality checks")
                    values[t] = speed
    require(set(values) == wanted, "Missing registered training label")
    observed = sorted(values.values())
    ordered_clock_values = "".join(f"{t.isoformat()},{values[t]:.10f}\n" for t in sorted(values))
    return {
        "source": source, "n": count, "training_orbits": sorted({r["orbit"] for r in selected}),
        "training_cutoff_utc": CUT.isoformat(), "target_utc_span": [min(wanted).isoformat(), max(wanted).isoformat()],
        "training_time_value_sha256": hashlib.sha256(ordered_clock_values.encode()).hexdigest(),
        "source_bytes_sha256": files,
        "ranges_kms": {"source_minmax": [observed[0], observed[-1]],
                       "source_p01_p99": [quantile(observed, 0.01), quantile(observed, 0.99)],
                       "registered_qc": [125.0, 1000.0]},
    }


def difference(c, a, y):
    return (c-a) * (c+a-2*y)


def classify(low, high):
    if low > 0:
        return "ar_lower_throughout"
    if high < 0:
        return "chronos2_lower_throughout"
    if low == 0 or high == 0:
        return "tie_at_bound"
    return "either_order_possible"


def measure(blocks, ranges):
    g = len(blocks)
    weights, known, rmse_ar, rmse_c = [], [], [], []
    by_range = {name: ([], []) for name in ranges}
    n_all = n_observed = 0
    for block in blocks.values():
        n = len(block)
        observed = [(c,a,y) for c,a,y in block if y is not None]
        require(observed, "Orbit lacks verification for observed-only comparison")
        n_all += n
        n_observed += len(observed)
        # The observed-only score uses verified days per orbit. The full estimand uses all eligible days.
        rmse_ar.append(math.fsum((a-y)**2 for c,a,y in observed)/len(observed))
        rmse_c.append(math.fsum((c-y)**2 for c,a,y in observed)/len(observed))
        weight = 1/(g*n)
        weights.append(weight * (n-len(observed)))
        known.append(weight * math.fsum(difference(c,a,y) for c,a,y in observed))
        for c,a,y in block:
            if y is None:
                for name,(lo,hi) in ranges.items():
                    v1,v2 = difference(c,a,lo), difference(c,a,hi)
                    by_range[name][0].append(weight*min(v1,v2))
                    by_range[name][1].append(weight*max(v1,v2))
    W, K = math.fsum(weights), math.fsum(known)
    require(W > 0 and W < 1, "No partial verification")
    a, c = math.sqrt(math.fsum(rmse_ar)/g), math.sqrt(math.fsum(rmse_c)/g)
    intervals = {}
    for name,(bottom,top) in by_range.items():
        low,high = math.fsum(bottom),math.fsum(top)
        bounds = [K+low,K+high]
        intervals[name] = dict(missing_conditional_delta_mse_kms2=[low/W,high/W],
                               full_delta_mse_kms2=bounds, ordering=classify(*bounds))
    return dict(eligible=n_all, verified=n_observed, missing=n_all-n_observed, orbits=g,
                verified_ar_rmse_kms=a, verified_chronos2_rmse_kms=c, verified_delta_rmse_kms=c-a,
                full_weight_known_contribution_kms2=K, full_weight_missing_fraction=W,
                missing_break_even_delta_mse_kms2=-K/W, scenarios=intervals)


def analyze(kit, replay, cache):
    prefixes = {"kit": kit, "replay": replay}
    for name, expected in LOCKS.items():
        if "/" in name:
            prefix, relative = name.split("/",1)
            path = prefixes[prefix] / relative
        else:
            path = HERE/name
        require(digest(path) == expected, f"Frozen fingerprint mismatch: {name}")
    roster = rows(replay/"c5/base/daily_roster.csv")
    orbits = {(r["mission"],r["id"]):r for r in rows(replay/"c5/base/orbits.csv")}
    manifest = json.loads((kit/"c5/core/results/receipts.json").read_bytes())
    pair = indexed(rows(replay/"c5/base/daily_pairs.csv"))
    chronos = indexed(rows(replay/"c5/frozen/chronos2.csv"))
    ready = indexed([r for r in roster if r["split"]=="test" and r["state"]=="ready"])
    require(set(pair)==set(chronos)==set(ready) and len(pair)==711, "Frozen rosters differ")
    reference = json.loads((replay/"c5/frozen/score.json").read_bytes())
    directions = {}
    for source,target,train_n,n,verified,g in DIRECTIONS:
        support = training_range(source,train_n,roster,orbits,manifest,cache)
        blocks = defaultdict(list)
        for ident, row in sorted(pair.items()):
            if ident[0] == target:
                require(row["source"]==source and row["orbit"]==ready[ident]["orbit"], "Transfer or orbit mismatch")
                c, a = float(chronos[ident]["chronos2"]), float(row["ar"])
                y = float(row["truth"]) if row["truth"] else None
                require(math.isfinite(a) and math.isfinite(c), "Nonfinite issued prediction")
                require((y is not None)==(ready[ident]["has_target"]=="1") and
                        (y is None or math.isfinite(y)), "Verification mask changed")
                blocks[row["orbit"]].append((c,a,y))
        sizes = {orbit:dict(eligible=len(b),verified=sum(y is not None for _,_,y in b))
                 for orbit,b in sorted(blocks.items())}
        scores = measure(blocks,support["ranges_kms"])
        require((scores["eligible"],scores["verified"],scores["orbits"])==(n,verified,g), "Changed cohort")
        historical = reference[target]["all"]
        require(historical["days_per_orbit"]=={k:v["verified"] for k,v in sizes.items()}, "Changed verified orbits")
        # This diagnostic evaluates the preset bounds. It never changes either bound or any observed value.
        train_low, train_high = support["ranges_kms"]["source_minmax"]
        scores["observed_targets_outside_source_minmax"] = sum(
            y is not None and not train_low <= y <= train_high for b in blocks.values() for _,_,y in b)
        for model in ["ar","chronos2"]:
            require(abs(scores[f"verified_{model}_rmse_kms"]-historical["methods"][model]["rmse"])<1e-9,
                    "Verified-only score differs from the release")
        leave_one = {}
        for excluded in sorted(blocks):
            keep = {orbit:b for orbit,b in blocks.items() if orbit!=excluded}
            out = measure(keep,support["ranges_kms"])
            leave_one[excluded] = {"verified_delta_rmse_kms":out["verified_delta_rmse_kms"],
                                    "missing_break_even_delta_mse_kms2":out["missing_break_even_delta_mse_kms2"],
                                    "scenarios":{k:{"full_delta_mse_kms2":v["full_delta_mse_kms2"],
                                                     "ordering":v["ordering"]} for k,v in out["scenarios"].items()}}
        directions[target] = dict(source_training=support,orbit_counts=sizes,full=scores,omit_one_orbit=leave_one)
    return {"registration":"Space Weather Forecast Benchmark v1.1.0", "protocol_sha256":LOCKS["protocol.md"],
            "analysis_sha256":digest(HERE/"analyze.py"),"input_fingerprints":LOCKS,
            "sign":"Chronos-2 minus source AR; a positive full-roster MSE difference favors AR.",
            "missing_verification_treatment":"No filled labels. Bounds are sharp conditional contrasts, not measurements.",
            "directions":directions}


def short_rows(result):
    for mission,direction in result["directions"].items():
        score=direction["full"]
        summary={"target":mission,"source":direction["source_training"]["source"]}
        for k in ("eligible","verified","missing","orbits","verified_delta_rmse_kms",
                  "full_weight_missing_fraction","missing_break_even_delta_mse_kms2","observed_targets_outside_source_minmax"):
            summary[k]=score[k]
        for k,v in score["scenarios"].items():
            summary[k+"_lower_kms"],summary[k+"_upper_kms"]=direction["source_training"]["ranges_kms"][k]
            summary[k+"_full_delta_mse_min_kms2"],summary[k+"_full_delta_mse_max_kms2"]=v["full_delta_mse_kms2"]
            summary[k+"_ordering"]=v["ordering"]
        yield summary


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("kit","replay","c5-data","out"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    result=analyze(a.kit,a.replay,a.c5_data)
    table=list(short_rows(result))
    a.out.mkdir(parents=True,exist_ok=False)
    (a.out/"result.json").write_bytes((json.dumps(result,ensure_ascii=False,indent=2,allow_nan=False)+"\n").encode())
    with (a.out/"summary.csv").open("w",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(table[0]),lineterminator="\n")
        w.writeheader()
        w.writerows(table)
    print("Verified both registered cohorts and scores; wrote two sensitivity rows.")


if __name__=="__main__":
    main()
