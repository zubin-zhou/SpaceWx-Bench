"""Recount the 79 frozen UTC windows directly in integer TT2000 nanoseconds."""

import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import statistics

import cdflib

HOUR = 3600 * 10**9


def recount(cdf, day):
    raw = cdf.varget("Epoch")
    t0 = int(cdflib.cdfepoch.compute_tt2000(list(map(int, day.split("-"))) + [0] * 6))
    keep = [(i, (int(t) - t0) // (HOUR // 4)) for i, t in enumerate(raw) if t0 <= int(t) < t0 + HOUR]
    if len(keep) != len({int(raw[i]) for i, _ in keep}):
        raise ValueError("Frozen check expects no repeated hourly epoch")
    flags = cdf.varget("general_flag")
    density = cdf.varget("np_fit")
    speed = cdf.varget("vp_fit_RTN")
    counts = [0] * 4
    good = []
    for i, q in keep:
        if int(flags[i]) == 0:
            v = float(speed[i][0])
            n = float(density[i])
            if 125.0 <= v <= 1000.0 and 0.01 <= n <= 9500.0:
                counts[q] += 1
                good.append(v)
    return (
        len(keep),
        sum(int(flags[i]) == 0 for i, _ in keep),
        len(good),
        counts,
        statistics.mean(good) if all(counts) else None,
    )


def check(run, cache, study, report):
    primary = json.loads(report.read_bytes())
    rows = primary["hours"]
    roster = json.loads((study / "sample.json").read_bytes())
    keys = {(r["mission"], r[key], key[:-4]) for r in roster for key in ("target_utc", "control_utc")}
    if len(rows) != 93 or {(v["mission"], v["time"], v["role"]) for v in rows} != keys:
        raise ValueError("Date key mismatch")
    ledger = next(
        k
        for k in [run / "input-grid/d3/ledger.csv", run / "calendar/input-grid/d3/ledger.csv"]
        if k.exists()
    )
    with ledger.open(encoding="utf8") as f:
        truth = {
            e["target_utc"]: float(e["truth_kms"])
            for e in csv.DictReader(f)
            if e["mission"] == "psp" and e["in_domain"] == "1" and e["truth_kms"]
        }
    inputs = json.loads((study / "file-hashes.json").read_bytes())
    files = {name.split("_")[-2]: name for name in inputs}
    errors = []
    groups = {"target": Counter(), "control": Counter()}
    for r in rows:
        role = r["role"]
        day = r["time"][:10]
        if r["mission"] == "solo":
            if r["status"] != ("arm_closed" if role == "control" else "no_daily_object"):
                raise ValueError("Unexpected Solar Orbiter check")
            continue
        name = files.get(day.replace("-", ""))
        if name is None:
            if r["status"] != "no_daily_object" or role != "target":
                raise ValueError("Unexpected missing file")
            continue
        k = cache / name
        if hashlib.sha256(k.read_bytes()).hexdigest() != inputs[name]:
            raise ValueError("SPC file mismatch")
        n, nominal, total, counts, proxy = recount(cdflib.CDF(k), day)
        if (n, n, nominal, total, counts) != (
            r["records"],
            r["unique"],
            r["nominal"],
            r["qualified"],
            r["quarters"],
        ):
            raise ValueError("SPC samples disagree for " + day)
        groups[role].update(
            files=1,
            records=n,
            nominal=nominal,
            qualified=total,
            nonempty=int(n > 0),
            any_qualified=int(total > 0),
            full=int(all(counts)),
        )
        if proxy is not None:
            error = abs(proxy - truth[r["time"]])
            errors.append(error)
            if role != "control" or not math.isclose(
                error, r["abs_error_kms"], abs_tol=1e-10, rel_tol=0
            ):
                raise ValueError("SPC control error changed")
    if tuple(
        groups["target"][k] for k in ("files", "records", "nonempty", "nominal", "qualified")
    ) != (39, 18916, 23, 0, 0):
        raise ValueError("Target count changed")
    if tuple(
        groups["control"][k]
        for k in ("files", "records", "nominal", "qualified", "any_qualified", "full")
    ) != (40, 20575, 3413, 3390, 40, 23):
        raise ValueError("Control count changed")
    if len(errors) != 23 or max(errors) > 0.045 or primary["counts"]["sensitivity_allowed"]:
        raise ValueError("Control screen changed")
    return dict(
        status="passed",
        samples=sum(v["records"] for v in groups.values()),
        groups=groups,
        median_abs_kms=statistics.median(errors),
        max_abs_kms=max(errors),
        audit_sha256=hashlib.sha256(report.read_bytes()).hexdigest(),
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("run", "cache", "study", "report", "out"):
        p.add_argument("--" + arg, type=Path, required=True)
    a = p.parse_args()
    proof = check(a.run, a.cache, a.study, a.report)
    with a.out.open("xb") as f:
        f.write((json.dumps(proof, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())
    print("Integer TT2000 check passed for", proof["samples"], "samples.")


if __name__ == "__main__":
    main()
