"""Match the paper's strict and paired schedules to the primary D3 calendar."""

import csv
import json
import math
import statistics
from collections import Counter, defaultdict

from .core import PINS, SUPPORT, check, sha, write


def audit(folder, submission=None, dest=None):
    dest = dest or folder / "paper"
    reg = SUPPORT / "companions/updates/forecasts/registered"
    check(
        sha(reg / "seal.json") == PINS["seal"]
        and sha(reg / "predictions.csv") == PINS["registered"],
        "Changed registered models",
    )
    fit = {
        (q["task"], q["lead"]): q["fit"]
        for q in json.loads((reg / "seal.json").read_bytes())["folds"]
        if q["task"] in ("solo", "psp")
    }

    def csvrows(path):
        with path.open(encoding="utf8", newline="") as f:
            yield from csv.DictReader(f)

    old = {
        (r["task"], r["target_utc"], int(r["lead"])): r
        for r in csvrows(reg / "predictions.csv")
        if r["task"] in ("solo", "psp")
    }
    rows = list(csvrows(folder / "input-grid/d3/ledger.csv"))
    summaries = []
    for m, n, known, pair in [("solo", 522, 419, 349), ("psp", 818, 349, 193)]:
        task = "psp-to-solo-grid" if m == "solo" else "solo-to-psp-grid"
        sel = [r for r in rows if r["mission"] == m and r["in_domain"] == "1"]
        count = Counter(r["orbit"] for r in sel)
        totals = defaultdict(list)
        bounds = defaultdict(list)
        keys = []
        custom = {}
        if submission:
            for q in csvrows(submission / (task + ".csv")):
                k = q["issue_utc"], q["target_utc"]
                check(k not in custom and math.isfinite(float(q["prediction"])), "Invalid D3 row")
                custom[k] = float(q["prediction"])
        for r in sel:
            i, t, g = r["issue_utc"], r["target_utc"], r["orbit"]
            now = old[m, t, 24]
            earlier = old.get((m, t, 72))
            check(
                now["group"] == g
                and now["issue_utc"] == i
                and (not earlier or earlier["group"] == g),
                "Target mismatch",
            )
            check(
                bool(now["strict"]) == (r["legacy_member"] == "1")
                and bool(now["flex"]) == bool(r["latest_kms"]),
                "Coverage changed",
            )
            a = float(earlier["strict"]) if earlier and earlier["strict"] else 400.0
            v = (
                custom.pop((i, t), None)
                if submission
                else (float(now["strict"]) if now["strict"] else None)
            )
            b = a if v is None else v
            good = bool(r["truth_kms"])
            both = bool(earlier and earlier["flex"] and now["flex"])
            keys.append(
                dict(
                    orbit=g,
                    issue_utc=i,
                    target_utc=t,
                    current_strict=int(bool(now["strict"])),
                    old_strict=int(bool(earlier and earlier["strict"])),
                    verified=int(good),
                    paired=int(good and both),
                    full_weight=1 / (len(count) * count[g]),
                )
            )

            def diff(y):
                return (a - y) ** 2 - (b - y) ** 2

            if good:
                y = float(r["truth_kms"])
                totals[g].append(diff(y))
                bounds[g].append((diff(y), diff(y)))
                if both:
                    p = fit[m, 72]
                    alt = (
                        p["intercept"]
                        + (float(r["latest_kms"]) - p["mean"][0]) * p["slopes"][0] / p["scale"][0]
                    )
                    totals["pair-" + g].append((float(earlier["flex"]) - y) ** 2 - (alt - y) ** 2)
            else:
                bounds[g].append(tuple(sorted((diff(125.0), diff(1000.0)))))
        check(
            not custom
            and (len(sel), sum(x["verified"] for x in keys), sum(x["paired"] for x in keys))
            == (n, known, pair),
            "D3 roster",
        )
        avg = statistics.mean
        value = avg(avg(totals[g]) for g in count if totals[g])
        read = avg(avg(totals["pair-" + g]) for g in count if totals["pair-" + g])
        lo, hi = [avg(avg(x[j] for x in v) for v in bounds.values()) for j in range(2)]
        expected = (5340, 2725, -165, 9231) if m == "solo" else (632, 1203, -2016, 3113)
        if not submission:
            check(
                tuple(map(round, (value, read, lo, hi))) == expected, str((m, value, read, lo, hi))
            )
        summaries.append(
            dict(
                mission=m,
                scheduled=n,
                verified=known,
                paired=pair,
                orbits=len(count),
                update_gain=value,
                published_read_only_gain=read,
                full_lower=lo,
                full_upper=hi,
            )
        )
        write(dest / (m + "-coverage.csv"), keys)
    write(dest / "comparison.csv", summaries)
