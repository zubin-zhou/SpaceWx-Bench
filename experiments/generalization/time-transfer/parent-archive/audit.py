"""Check the frozen D3 verification gaps against the SWEAP/SPC instrument archive."""

import argparse
from collections import Counter
import csv
from datetime import datetime
import hashlib
import json
import math
from pathlib import Path
from statistics import median

import cdflib
import numpy as np
from fetch import checksums, records

DIGEST = "ab843f718ee24a479575ae52804e1c23e38a8fc6d73094aa6751c456818502be"
PREFIX = {"psp": "psp_swp_spc_l3i_", "solo": "solo_l2_swa-pas-grnd-mom_"}
SPEC = {
    "sample.json": "a040f4229c8c040720e28b763eb7e4a58eec32f72668b6472b96f24fc34e2445",
    "inventory.json": "a07f704890da69df5ea31963388bcca9459756f3fb77ebe140054a9cea788d54",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def select(ledger):
    if digest(ledger) != DIGEST:
        raise ValueError("Wrong D3 grid")
    with ledger.open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["in_domain"] == "1"]
    if any(r["ar_kms"] and r["ar_kms"] != r["relaxed_ar_kms"] for r in rows):
        raise ValueError("Unexpected forecast gap")
    missing = [r for r in rows if not r["truth_kms"] and r["relaxed_ar_kms"] and not r["ar_kms"]]
    if (len(rows), len(missing)) != (1340, 52):
        raise ValueError("Grid size changed")
    chosen = []
    lookup = {}

    def stamp(r):
        return datetime.fromisoformat(r["target_utc"].replace("Z", "+00:00"))

    for r in sorted(missing, key=lambda x: (x["mission"], x["target_utc"])):
        dates = [
            v
            for v in rows
            if v["mission"] == r["mission"] and v["truth_kms"] and v["orbit"] == r["orbit"]
        ]
        match = min(dates, key=lambda v: (abs(stamp(v) - stamp(r)), v["target_utc"]))
        chosen.append(
            dict(
                mission=r["mission"],
                orbit=r["orbit"],
                target_utc=r["target_utc"],
                control_utc=match["target_utc"],
            )
        )
        for v in (r, match):
            t = v["target_utc"]
            if not t.endswith("T00:00:00Z"):
                raise ValueError("Wrong hour")
            key = PREFIX[v["mission"]] + t[:10].replace("-", "")
            lookup[key] = v
    return chosen, lookup


def validate(study, ledger):
    selected, lookup = select(ledger)
    available = records(study / "objects.json")
    hashes = checksums(study)
    for k, h in SPEC.items():
        if digest(study / k) != h:
            raise ValueError("Study changed: " + k)
    if selected != json.loads((study / "sample.json").read_bytes()):
        raise ValueError("Different control group")
    objects = json.loads((study / "objects.json").read_bytes())
    listing = json.loads((study / "inventory.json").read_bytes())
    if not (set(lookup) == set(objects) == set(listing)) or len(lookup) != 93:
        raise ValueError("Different date inventory")
    for key, item in objects.items():
        opts = listing[key]["objects"]
        v = lookup[key]
        if (
            item["role"] != ("control_utc" if v["truth_kms"] else "target_utc")
            or item["time"] != v["target_utc"]
            or item["mission"] != v["mission"]
        ):
            raise ValueError("Mismatched date")
        urls = [e["url"] for e in opts]
        if urls != ([item["url"]] if item["status"] == "eligible" else []):
            raise ValueError("Different dated object")
    if {r["url"].split("/")[-1] for r in available} != set(hashes):
        raise ValueError("Different input hashes")
    return objects, lookup, hashes


def classify(t, v, n, f, start):
    """Summarize a single half-open UTC hour. Valid times are datetime64[ns]."""
    q = np.timedelta64(15, "m")
    keep = (t >= start) & (t < start + 4 * q)
    t, v, n, f = (a[keep] for a in (t, v, n, f))
    unique, idx, inv = np.unique(t, return_index=True, return_inverse=True)
    if any(not np.array_equal(a, a[idx][inv.ravel()], equal_nan=True) for a in (v, n, f)):
        raise ValueError("Conflicting repeated epoch")
    v, n, f = (a[idx] for a in (v, n, f))
    good = f == 0
    ok = good & np.isfinite(v) & np.isfinite(n) & (v >= 125) & (v <= 1000) & (n >= 0.01) & (n <= 9500)
    quarters = ((unique[ok] - start) // q).astype(int)
    counts = np.bincount(quarters, minlength=4).tolist()
    if len(t) == 0:
        code = "no_record"
    elif not good.any():
        code = "no_nominal"
    elif not ok.any():
        code = "physical"
    elif min(counts) == 0:
        code = "partial"
    else:
        code = "all_quarters"
    return dict(
        status=code,
        records=len(t),
        unique=len(unique),
        nominal=int(good.sum()),
        qualified=int(ok.sum()),
        quarters=counts,
        proxy_kms=math.fsum(v[ok]) / int(ok.sum()) if code == "all_quarters" else None,
    )


def inspect(path, hour):
    a = cdflib.CDF(path)
    if a.varinq("Epoch").Data_Type_Description != "CDF_TIME_TT2000":
        raise ValueError("Wrong Epoch data type")

    def props(k):
        return a.varattsget(k)

    labels = list(a.varget(props("vp_fit_RTN")["LABL_PTR_1"]))
    unit = list(a.varget(props("vp_fit_RTN")["UNIT_PTR"]))
    if (
        labels != ["vp_fit_R", "vp_fit_T", "vp_fit_N"]
        or unit != ["km/s"] * 3
        or props("np_fit").get("UNITS") != "cm^{-3}"
    ):
        raise ValueError("Cannot resolve RTN or density fields")
    names = ["vp_fit_RTN", "np_fit", "general_flag"]
    if any(props(k).get("DEPEND_0") != "Epoch" for k in names):
        raise ValueError("Unmatched Epoch")
    t = a.varget("Epoch")
    if np.any(t == props("Epoch")["FILLVAL"]):
        raise ValueError("Missing epoch")
    time = cdflib.cdfepoch.to_datetime(t).reshape(-1)
    v, n, f = (a.varget(k) for k in names)
    if v.shape != (len(time), 3) or n.shape != f.shape or n.shape != (len(time),):
        raise ValueError("Wrong sample dimensions")
    return classify(
        time, v[:, 0].astype(float), n.astype(float), f, np.datetime64(hour.removesuffix("Z"), "ns")
    )


def summary(entries):
    out = {}
    for group in ("target", "control"):
        values = [e for e in entries if e["mission"] == "psp" and e["role"] == group]
        out[group] = dict(
            total=len(values),
            daily_files=sum(v["status"] != "no_daily_object" for v in values),
            any_qualified=sum(v.get("qualified", 0) > 0 for v in values),
            full_quarters=sum(v["status"] == "all_quarters" for v in values),
            status=dict(sorted(Counter(v["status"] for v in values).items())),
        )
    errors = [r["abs_error_kms"] for r in entries if "abs_error_kms" in r]
    out["control"].update(
        median_abs_kms=median(errors) if errors else None,
        max_abs_kms=max(errors, default=None),
        within_1=sum(x <= 1 for x in errors),
        within_5=sum(x <= 5 for x in errors),
        fraction_within_1=sum(x <= 1 for x in errors) / len(errors) if errors else None,
        fraction_within_5=sum(x <= 5 for x in errors) / len(errors) if errors else None,
    )
    out["solo"] = {"missing_targets": 1, "daily_files": 0, "controls_read": 0}
    out["controls_pass"] = bool(
        len(errors) >= 30
        and median(errors) <= 1
        and 10 * sum(e <= 5 for e in errors) >= 9 * len(errors)
    )
    out["sensitivity_allowed"] = bool(out["target"]["full_quarters"] and out["controls_pass"])
    return out


def audit(study, ledger, cache):
    objects, lookup, hashes = validate(study, ledger)
    entries = []
    for k, r in objects.items():
        v = lookup[k]
        role = r["role"].removesuffix("_utc")
        row = dict(mission=r["mission"], orbit=v["orbit"], time=r["time"], role=role)
        if r["status"] == "no_daily_object":
            row["status"] = r["status"]
        elif r["mission"] == "solo":
            if role != "control":
                raise ValueError("Solar Orbiter screen changed")
            row["status"] = "arm_closed"
        else:
            name = r["url"].split("/")[-1]
            path = cache / name
            if path.is_symlink() or not path.is_file() or digest(path) != hashes[name]:
                raise ValueError("Missing or changed daily file " + name)
            row.update(inspect(path, r["time"]))
            if role == "control" and row["proxy_kms"] is not None:
                row["abs_error_kms"] = abs(row["proxy_kms"] - float(v["truth_kms"]))
        if row.get("proxy_kms") is None or role == "control":
            row.pop("proxy_kms", None)
        entries.append(row)
    return {
        "psp_test": "R compared with S, registered D3 +24 h calendar",
        "counts": summary(entries),
        "hours": entries,
    }


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--study", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    ledger = next(
        (k for q in (a.run, a.run / "calendar") if (k := q / "input-grid/d3/ledger.csv").is_file()),
        None,
    )
    if not ledger:
        p.error("Supply the full replay directory or a D3 replay")
    result = audit(a.study, ledger, a.cache)
    with a.out.open("xb") as f:
        f.write((json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n").encode())
    print(json.dumps(result["counts"], indent=2))


if __name__ == "__main__":
    main()
