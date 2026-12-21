"""Check every same-deadline join and aggregate score from the Kp and forecast calendars."""

import argparse
import csv
from datetime import datetime, timezone, timedelta
from pathlib import Path
import json
from math import isfinite, sqrt
from collections import defaultdict
import numpy as np


def rows(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def tick(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00"))


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def check(args):
    checks = 0

    def same(test, value):
        nonlocal checks
        need(abs(float(test) - value) < 1.0e-8, "Mismatch " + str((test, value)))
        checks += 1

    updates = defaultdict(list)
    for r in rows(args.data / "updates.csv"):
        updates[tick(r["target_utc"])].append(r)
    obs = {
        tick(r["target_utc"]): int(r["kp_thirds"]) / 3 for r in rows(args.data / "observations.csv")
    }
    omni = {}
    for year in [2023, 2024, 2025]:
        source = args.recent / f"omni2_{year}.dat"
        t = datetime(year, 1, 1, tzinfo=timezone.utc)
        for i, s in enumerate(source.read_text(encoding="ascii").splitlines()):
            if not i % 3:
                code = int(s.split()[38])
                omni[t + timedelta(hours=i)] = round(code * 0.3) / 3
    need(len(obs) == 8768 and omni == obs and set(obs) == set(updates), "Observation clocks")
    panel = defaultdict(list)
    for r in rows(args.out / "recent.csv"):
        if r["task"] == "Kp":
            panel[int(r["lead"])].append(r)
    metrics = list(rows(args.tables / "metrics.csv")) + list(rows(args.tables / "annual.csv"))
    alerts = list(rows(args.tables / "alerts.csv"))
    cov = list(rows(args.tables / "coverage.csv"))
    need((len(metrics), len(alerts), len(cov)) == (144, 144, 6), "Missing tables")
    groups = 0
    for lead, roster in panel.items():
        for mode in ["header", "modified"]:
            records = []
            due = 0
            issue_ages = []
            for j, f in enumerate(roster):
                t = tick(f["issue_utc"])
                v = t + timedelta(hours=lead)
                need(
                    t == datetime(2023, 1, 1, tzinfo=timezone.utc) + timedelta(hours=3 * j)
                    and v == tick(f["target_utc"]),
                    "Lead or missing issue",
                )
                active = [r for r in updates[v] if tick(r["scheduled_utc"]) <= t]
                due += int(bool(active))
                bulletin = np.nan
                for r in sorted(active, key=lambda z: z["scheduled_utc"], reverse=True):
                    if not r["issued_utc"] or tick(r["issued_utc"]) > t:
                        continue
                    if mode == "modified" and tick(r["modified_utc"]) > t:
                        continue
                    bulletin = int(r["kp_thirds"]) / 3
                    issue_ages.append((v - tick(r["issued_utc"])).total_seconds() / 3600)
                    break
                known = bool(f["strict"])
                ready = isfinite(bulletin)
                mean, native = float(f["climate"]), float(f["native"])
                records.append(
                    dict(
                        y=obs[v],
                        year=t.year,
                        missing=not known,
                        replaced=ready and not known,
                        native=native,
                        bulletin=bulletin,
                        climate=mean,
                        strict=native if known else mean,
                        insert=native if known else bulletin if ready else mean,
                        first=bulletin if ready else native,
                        mix=(bulletin + native) / 2 if ready else native,
                    )
                )

            def matches(r):
                return int(r["lead"]) == lead and r["mode"] == mode

            (c,) = filter(matches, cov)
            z = {k: np.array([r[k] for r in records]) for k in records[0]}
            same(c["scheduled"], len(records))
            same(c["not_scheduled"], len(records) - due)
            same(c["with_copy"], len(issue_ages))
            same(c["no_copy"], due - len(issue_ages))
            same(c["strict_missing"], z["missing"].sum())
            same(c["substitutions"], z["replaced"].sum())
            if issue_ages:
                same(c["min_lead"], min(issue_ages))
                same(c["max_lead"], max(issue_ages))
                same(c["mean_lead"], np.mean(issue_ages))
            for r in filter(matches, metrics):
                a, b = z[r["a"]], z[r["b"]]
                valid = np.isfinite(a + b)
                if "year" in r:
                    valid &= z["year"] == int(r["year"])
                same(r["n"], valid.sum())
                if valid.any():
                    absolute = []
                    roots = []
                    for k, p in [("a", a), ("b", b)]:
                        dif = (z["y"] - p)[valid]
                        absolute.append(np.mean(abs(dif)))
                        roots.append(sqrt(np.dot(dif, dif) / len(dif)))
                        same(r["mae_" + k], absolute[-1])
                        same(r["rmse_" + k], roots[-1])
                    same(r["mae_delta"], absolute[0] - absolute[1])
                    same(r["rmse_delta"], roots[0] - roots[1])
                    same(r["changed"], np.count_nonzero((a != b) & valid))
                else:
                    need(not r["mae_delta"] and not r["rmse_delta"], "Scored empty pair")
            for r in filter(matches, alerts):
                valid = np.isfinite(z[r["a"]] + z[r["b"]])
                k = int(r["threshold_thirds"]) / 3
                yes = z["y"] >= k
                call = z[r[r["entry"]]] >= k
                same(r["n"], valid.sum())
                same(r["hits"], (valid & yes & call).sum())
                same(r["misses"], (valid & yes & ~call).sum())
                same(r["false_alarms"], (valid & ~yes & call).sum())
                same(r["correct_negatives"], (valid & ~yes & ~call).sum())
            groups += 1
    need(groups == 6, "Grid count")
    return dict(
        status="passed",
        agreement=len(obs),
        deadline_panels=groups,
        numeric_checks=checks,
        scope="All counts, contingency cells and annual and aggregate point scores.",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ["recent", "out", "data", "tables"]:
        p.add_argument("--" + arg, type=Path, required=True)
    p.add_argument("--report", type=Path)
    args = p.parse_args()
    result = json.dumps(check(args), indent=2) + "\n"
    if args.report:
        with args.report.open("x", encoding="utf8", newline="") as f:
            f.write(result)
    print(result, end="")
