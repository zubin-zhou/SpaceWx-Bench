"""Audit an upper bound on data support. No proxy speed or model score is calculated."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
import re
import sys
import json

import numpy as np
import cdflib

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parents[1] / "time-transfer/parent-archive"))
from cases import panels, check, proof, sha, data, weights  # noqa: E402
from audit_files import stamp  # noqa: E402
from decision_intervals import review  # noqa: E402
from fetch import fetch, CUTOFF  # noqa: E402

BASE = "https://spdf.gsfc.nasa.gov/pub/data/solar-orbiter/swa/science/l2/pas-grnd-mom/"
PREFIX = "solo_l2_swa-pas-grnd-mom_"
DESIGN = "79552b7eb0aed13ee08767c4701b678e11c80694ba085432c25e2b8c97bc53d3"


def selection(a):
    roster = []
    for x in panels(a):
        if x.phase == "grid":
            continue
        decision = review(["R", "S", "M"], x.p, x.y, weights(x.g), x.limits, x.t)
        for candidate in decision["candidates"]:
            check(
                x.panel in ("solo", "solo_later") and x.phase not in ("00", "pooled"),
                "Different support population",
            )
            t = candidate["target"]
            i = int(np.searchsorted(x.t, t))
            controls = np.flatnonzero((x.g == x.g[i]) & np.isfinite(x.y))
            ctl = min(controls, key=lambda j: (abs(int(x.t[j]) - t), x.t[j]))
            roster.append(
                dict(panel=x.panel, phase=x.phase, target_utc=stamp(t), control_utc=stamp(x.t[ctl]))
            )
    return roster


def dates(study):
    if sha(HERE / "design.md") != DESIGN:
        raise ValueError("Changed study plan")
    wanted = json.loads((HERE / "study-hashes.json").read_bytes())
    for k, h in wanted.items():
        p = study / k
        check(not p.is_symlink() and p.is_file() and sha(p) == h, "Changed study file " + k)
    sample = data(study / "sample.json")
    roster = data(study / "objects.json")
    inventory = data(study / "inventory.json")
    hashes = data(study / "file-hashes.json")
    check(len(sample) == 40 and len(roster) == 53 and len(hashes) == 49, "Wrong support roster")
    jobs = {}
    for r in sample:
        for role in ("target", "control"):
            t = r[role + "_utc"]
            key = PREFIX + t[:10].replace("-", "")
            check(t[11:13] == r["phase"] and t.endswith(":00:00Z"), "Wrong phase")
            jobs.setdefault(key, []).append((r["panel"], role, t))
    check(jobs.keys() == roster.keys() == inventory.keys(), "Unmatched days")
    hours = [t for rows in jobs.values() for _, _, t in rows]
    check(len(hours) == len(set(hours)) == 80, "Duplicate control or candidate")
    found = []
    for k, v in roster.items():
        choices = inventory[k]["objects"]
        check(v["role"] == sorted(role + "_utc_" + t[11:13] for _, role, t in jobs[k]), "Wrong dates")
        if not choices:
            check(v["status"] == "no_daily_object", "Missing date record")
            continue
        name = v["url"].split("/")[-1]
        check(
            v["status"] == "eligible"
            and len(choices) == 1
            and choices[0]["url"] == v["url"]
            and v["url"] == BASE + v["time"][:4] + "/" + k + "_v02.cdf"
            and re.fullmatch(PREFIX + r"\d{8}_v02[.]cdf", name)
            and datetime.fromisoformat(v["modified"]) <= CUTOFF,
            "Version outside the study",
        )
        found.append(v)
    check(
        {v["url"].split("/")[-1] for v in found} == set(hashes)
        and sum(v["bytes"] for v in found) == 267463032,
        "Unexpected CDF set",
    )
    return jobs, roster, found, hashes


def both_clocks(epochs, t):
    start = np.datetime64(t[:-1], "ns")
    utc = cdflib.cdfepoch.to_datetime(epochs).reshape(-1)
    keep = np.flatnonzero((utc >= start) & (utc < start + np.timedelta64(1, "h")))
    quarter = ((utc[keep] - start) // np.timedelta64(15, "m")).astype(int)
    fields = list(map(int, re.findall(r"\d+", t)))
    origin = int(cdflib.cdfepoch.compute_tt2000(fields + [0, 0, 0]))
    step = 900 * 10**9
    integer = [
        (i, (int(stamp) - origin) // step)
        for i, stamp in enumerate(epochs)
        if origin <= int(stamp) < origin + step * 4
    ]
    check(integer == list(zip(keep, quarter)), "Epoch handling changed")
    return keep, quarter


def inspect(epochs, mode, velocity, density, t):
    keep, quarter = both_clocks(epochs, t)
    _, indices, inv = np.unique(epochs[keep], return_index=True, return_inverse=True)
    if len(keep) != len(indices):
        for q in (mode, velocity, density):
            check(
                np.array_equal(q[keep], q[keep[indices]][inv.ravel()], equal_nan=True),
                "Conflicting epoch",
            )
    which = keep[indices]
    q = quarter[indices]
    modes = mode[which]
    v = velocity[which, 0].astype(float)
    n = density[which].astype(float)
    ok = np.isin(modes, [1, 2, 3])
    support = (
        ok & np.isfinite(v) & np.isfinite(n) & (v >= 125) & (v <= 1000) & (n >= 0.01) & (n <= 9500)
    )
    counts = np.bincount(q[support], minlength=4).tolist()
    # Recount independently using Python comparisons and integer bins.
    alt = [0] * 4
    for i, bin_id in zip(which, q):
        if (
            int(mode[i]) in (1, 2, 3)
            and 125 <= float(velocity[i, 0]) <= 1000
            and 0.01 <= float(density[i]) <= 9500
        ):
            alt[int(bin_id)] += 1
    check(counts == alt, "Support counts differ")
    if not len(keep):
        label = "no_record"
    elif not ok.any():
        label = "no_science_mode"
    elif not support.any():
        label = "outside_ranges"
    elif min(counts) == 0:
        label = "partial"
    else:
        label = "all_quarters"
    return dict(
        status=label,
        records=len(keep),
        unique=len(which),
        science=int(ok.sum()),
        in_range=int(support.sum()),
        quarters=counts,
    )


def sample_arrays(path):
    a = cdflib.CDF(path)
    attr = a.varattsget
    check(
        a.varinq("Epoch").Data_Type_Description == "CDF_TIME_TT2000"
        and attr("Epoch")["UNITS"] == "ns",
        "Unresolved time field",
    )
    check(
        attr("V_RTN")["CATDESC"] == "Velocity in RTN frame"
        and attr("V_RTN")["UNITS"] == "km/s"
        and attr("N")["UNITS"] in ("particles cm^-3", "cm^-3"),
        "Wrong RTN or physical units",
    )
    for k in ("V_RTN", "N", "Info"):
        check(attr(k)["DEPEND_0"] == "Epoch", "Unaligned plasma fields")
    # The SPDF master named in the design gives V_RTN order Vr,Vt,Vn.
    e, mode, v, n = [a.varget(k) for k in ("Epoch", "Info", "V_RTN", "N")]
    check(
        e.ndim == 1
        and e.shape == mode.shape == n.shape
        and v.shape == (len(e), 3)
        and not np.any(e == attr("Epoch")["FILLVAL"]),
        "Unresolved fields",
    )
    return e, mode, v, n


def totals(rows):
    by_role = {}
    for role in ("target", "control"):
        cases = [r for r in rows if r["role"] == role]

        def key(r):
            return (r["panel"], r["time"][11:13])

        groups = {key(r) for r in cases}
        check(len(cases) == 40 and len(groups) == 16, "Pairing changed")
        by_role[role] = dict(
            hours=len(cases),
            schedules=len(groups),
            status=dict(sorted(Counter(r["status"] for r in cases).items())),
            **{
                k: sum(r.get(k, 0) for r in cases)
                for k in ("records", "unique", "science", "in_range")
            },
            hours_with_support=sum(r.get("in_range", 0) > 0 for r in cases),
            schedules_with_support=len({key(r) for r in cases if r.get("in_range", 0) > 0}),
            schedules_with_records=len({key(r) for r in cases if r.get("records", 0) > 0}),
            schedules_all_quarters=len({key(r) for r in cases if r["status"] == "all_quarters"}),
        )
    return by_role


def audit(study, folder, workers, offline):
    jobs, meta, files, hashes = dates(study)
    if not offline:
        folder.mkdir(exist_ok=True, parents=True)
        with ThreadPoolExecutor(workers) as pool:
            recovered = dict(pool.map(lambda r: fetch(folder, r, hashes), files))
        check(recovered == hashes, "Digest mismatch")
    rows = []
    for key in sorted(jobs):
        item = meta[key]
        if item["status"] == "eligible":
            name = item["url"].split("/")[-1]
            path = folder / name
            check(
                path.is_file() and not path.is_symlink() and sha(path) == hashes[name],
                "Missing CDF " + name,
            )
            arrays = sample_arrays(path)
        else:
            arrays = None
        for panel, role, t in jobs[key]:
            record = inspect(*arrays, t) if arrays is not None else dict(status="no_daily_object")
            rows.append(dict(panel=panel, time=t, role=role, **record))
    return dict(counts=totals(rows), hours=rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True, help="NASA daily CDF cache")
    p.add_argument("--study", type=Path, required=True, help="Directory of frozen study files")
    p.add_argument("--out", type=Path, required=True, help="New JSON report")
    p.add_argument("--run", type=Path, help="Also rederive the selection from the paper replay")
    p.add_argument("--inputs", type=Path, help="Only with --run, defaults to RUN/inputs")
    p.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    if a.out.exists():
        p.error("Use a new output file")
    if a.inputs and not a.run:
        p.error("--inputs requires --run")
    if a.run:
        from types import SimpleNamespace

        proof(a.run)
        roster = selection(
            SimpleNamespace(run=a.run, panel=a.run / "transfer", cache=a.inputs or a.run / "inputs")
        )
        check(roster == data(a.study / "sample.json"), "Different conditional winner screen")
        print("Reconstructed the 40 candidate hours and controls.")
    result = audit(a.study, a.cache, a.workers, a.offline)
    raw = (json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n").encode()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("xb") as f:
        f.write(raw)
    print(json.dumps(result["counts"], indent=2))


if __name__ == "__main__":
    main()
