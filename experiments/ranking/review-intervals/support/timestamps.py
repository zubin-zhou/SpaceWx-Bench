"""Post hoc count of time keys alone. Never read a measurement column."""

import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path

import cdflib
import numpy as np

import audit
from cases import check, sha


def count(epochs, t):
    take, bins = audit.both_clocks(epochs, t)
    stamps, multiplicity = np.unique(epochs[take], return_counts=True)
    observed = np.bincount(bins, minlength=4).tolist()
    return dict(
        status="present" if len(take) else "no_record",
        records=len(take),
        unique=len(stamps),
        duplicates=int(np.sum(multiplicity > 1)),
        quarter_records=observed,
    )


def census(study, cache, workers, offline):
    jobs, meta, files, digests = audit.dates(study)
    if not offline:
        cache.mkdir(exist_ok=True, parents=True)
        with ThreadPoolExecutor(workers) as pool:
            received = dict(pool.map(lambda r: audit.fetch(cache, r, digests), files))
        check(received == digests, "Changed files")
    rows = []
    for key in sorted(jobs):
        v = meta[key]
        epochs = None
        if v["status"] == "eligible":
            k = v["url"].split("/")[-1]
            path = cache / k
            check(
                path.is_file() and not path.is_symlink() and sha(path) == digests[k],
                "Missing CDF " + k,
            )
            cdf = cdflib.CDF(path)
            check(
                cdf.varinq("Epoch").Data_Type_Description == "CDF_TIME_TT2000", "Wrong time variable"
            )
            epochs = cdf.varget("Epoch")
            check(
                epochs.ndim == 1 and not np.any(epochs == cdf.varattsget("Epoch")["FILLVAL"]),
                "Missing time",
            )
        for panel, role, t in jobs[key]:
            entry = count(epochs, t) if epochs is not None else dict(status="no_daily_object")
            rows.append(dict(panel=panel, role=role, time=t, **entry))
    counts = {}
    for role in ("target", "control"):
        group = [r for r in rows if r["role"] == role]

        def phases(entries):
            return {(r["panel"], r["time"][11:13]) for r in entries}

        present = [r for r in group if r["status"] == "present"]
        full = [r for r in present if min(r["quarter_records"]) > 0]
        check(len(group) == 40 and len(phases(group)) == 16, "Different scope")
        counts[role] = dict(
            total=len(group),
            schedules=16,
            schedules_with_any_time=len(phases(present)),
            schedules_all_quarters=len(phases(full)),
            hours_all_quarters=len(full),
            hours_with_duplicates=sum(r["duplicates"] > 0 for r in present),
            records=sum(r["records"] for r in present),
            unique=sum(r["unique"] for r in present),
            status=dict(sorted(Counter(r["status"] for r in group).items())),
        )
    return dict(
        inventory="Time keys only. No quality, validity or recoverability result.",
        design=sha(audit.HERE / "timestamps.md"),
        counts=counts,
        hours=rows,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--study", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=range(1, 5), default=3)
    p.add_argument("--offline", action="store_true")
    a = p.parse_args()
    check(
        sha(audit.HERE / "timestamps.md")
        == "63c7c6513540488392d5f175cc1795e8b5b11062485503378e0d7f56e641b9f1",
        "Plan",
    )
    if a.out.exists():
        p.error("Expected new output")
    result = census(a.study, a.cache, a.workers, a.offline)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with a.out.open("xb") as f:
        f.write((json.dumps(result, indent=2, sort_keys=True) + "\n").encode())
    print(json.dumps(result["counts"], indent=2))


if __name__ == "__main__":
    main()
