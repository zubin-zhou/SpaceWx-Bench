"""Whole-minute sensitivity bands and a post-score join to the D5 peak catalog."""

from argparse import ArgumentParser
from collections import defaultdict, Counter
from datetime import datetime, timedelta
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from panel import (
    np,
    TIME,
    YEARMAP,
    CALENDARS,
    available,
    archived_labels,
    read,
    fmt,
    count,
    sha,
    require,
)
from intervals import Contrasts, experiment, DRAWS
from grid import export, save
from decisions import PLAN, N

PEAKS = "77b30a1dc25979dce4656cf8956fca8c7676a838cedf662a3e1265ae7de5153b"
SEGMENTS = "f2415bf8588ff0ed13ab980e64fc5ca34970ad46261a902dbc24d1a92526e99a"
MASK = YEARMAP >= 2023
ERAS = ("2023-25", "2023", "2024", "2025", "2026")
PAIRS = (("combined", "original"), ("combined", "current"), ("report_service", "current"))
CLOCK = [(datetime(2000, 1, 1, 19, 30) + timedelta(minutes=j)).strftime("%H:%M") for j in range(N)]


def arrays(root):
    require(
        sha(root / "segments.csv") == SEGMENTS and sha(HERE / "window.md") == PLAN,
        "Issued segments",
    )
    series = defaultdict(list)
    for row in read(root / "segments.csv"):
        series[int(row["days"]), row["date"]].append(row)
    matrix = {}
    for d in (1, 2, 3):
        for idx, day in enumerate(TIME[MASK]):
            history = series.pop((d, day))
            require(history[0]["minute"] == "0", "Missing starting state")
            prev = -1
            for r in history:
                pos = int(r["minute"])
                require(
                    pos > prev and pos < N and r["effective"][11:16] == CLOCK[pos], "Segment order"
                )
                prev = pos
                x = {
                    k: int(r[k])
                    for k in ("current", "original", "combined", "report_service", "same_day")
                }
                x.update({k: int(bool(r[k])) for k in ("daily", "weekly", "report")})
                x.update({"via_" + k: int(r["source"] == k) for k in ("daily", "weekly", "obs")})
                for k, val in x.items():
                    if (d, k) not in matrix:
                        matrix[d, k] = np.zeros((count(MASK), N), dtype=np.int32)
                    matrix[d, k][idx, pos:] = val
    require(not series, "Excess segments")
    return matrix


def bands(series, era, width):
    # The same resampled calendar years cover every lead, time and comparison.
    times, weights = experiment(era, width)
    counts = np.diff(np.r_[times, series.shape[0]])
    totals = weights @ counts
    center = series.mean(axis=0)
    sums = np.add.reduceat(series, times, axis=0)
    # Columns with the same vector of block sums have identical deviations.
    patterns = np.unique(sums, axis=1)
    maximum = np.zeros(DRAWS)
    for j in range(0, patterns.shape[1], 64):
        chunk = patterns[:, j : j + 64]
        means = (weights @ chunk) / totals[:, None]
        maximum = np.maximum(maximum, np.max(abs(means - chunk.sum(axis=0) / len(series)), axis=1))
    require(len(center) == N * 9 and np.all(totals > 0), "Curve shape")
    return float(np.percentile(maximum, 95)), len(times), patterns.shape[1]


def decisions(data, paths, y):
    for era in ERAS:
        scope = CALENDARS[era]
        region = scope[MASK]
        goals = y[scope, None]
        require(np.all(available(goals)), "Incomplete DSD coverage")
        series = []
        summaries = []
        for d in (1, 2, 3):
            losses = {
                k: abs(paths[d, k][region] - goals)
                for k in ("combined", "original", "current", "report_service")
            }
            counts = {
                k: paths[d, k][region].sum(axis=0)
                for k in (
                    "daily",
                    "weekly",
                    "report",
                    "same_day",
                    "via_daily",
                    "via_weekly",
                    "via_obs",
                )
            }
            for first, second in PAIRS:
                diff = losses[first] - losses[second]
                series.append(diff)
                template = dict(era=era, days=d, first=first, second=second, targets=len(diff))
                data["averages"].append(
                    dict(
                        **template,
                        minutes=N,
                        delta=fmt(np.mean(diff)),
                        lower=count(diff.sum(axis=0) < 0),
                        equal=count(diff.sum(axis=0) == 0),
                        higher=count(diff.sum(axis=0) > 0),
                    )
                )
                x = losses[first].mean(axis=0)
                z = losses[second].mean(axis=0)
                for j, label in enumerate(CLOCK):
                    row = dict(
                        **template,
                        clock=label,
                        minutes_to_midpoint=d * 1440 + 30 - j,
                        minutes_to_start=d * 1440 - j,
                        **{k: int(v[j]) for k, v in counts.items()},
                        mae_first=fmt(x[j]),
                        mae_second=fmt(z[j]),
                        delta=fmt(x[j] - z[j]),
                    )
                    summaries.append((row, x[j] - z[j]))
        matrix = np.concatenate(series, axis=1)
        for q in (28, 56):
            radius = None
            if q == 28 or era == "2023-25":
                radius, nb, distinct = bands(matrix, era, q)
                data["bands"].append(
                    dict(
                        era=era,
                        block=q,
                        blocks=nb,
                        draws=DRAWS,
                        positions=matrix.shape[1],
                        distinct_block_vectors=distinct,
                        radius=fmt(radius),
                    )
                )
            for row, gap in summaries:
                row["low" + str(q)] = fmt(gap - radius) if radius is not None else ""
                row["high" + str(q)] = fmt(gap + radius) if radius is not None else ""
        data["minute"].extend(row for row, _ in summaries)


def mark(peak_file):
    require(sha(peak_file) == PEAKS, "Different D5 verification")
    records = {"M1": Counter(), "X1": Counter()}
    for r in read(peak_file):
        utc = r["peak_utc"]
        require("2023-01-01" <= utc < "2026-10-01", "Outside D5 coverage")
        if "19:30:00" <= utc[11:19] < "20:30:00":
            for k, limit in (("M1", 1e-5), ("X1", 1e-4)):
                if float(r["xrsb_w_m2"]) >= limit:
                    records[k][utc[:10]] += 1
    return records


def groups(data, path, peak_file, y):
    records = mark(peak_file)
    bykey = defaultdict(list)
    for row in read(path / "segments.csv"):
        bykey[int(row["days"]), row["date"]].append(row)
    for era in ERAS:
        c = Contrasts(era, y)
        for k, tally in records.items():
            data["coincidence"].append(
                dict(
                    era=era,
                    limit=k,
                    scheduled=count(c.active),
                    events=sum(tally[t] for t in TIME[c.active]),
                    days=sum(t in tally for t in TIME[c.active]),
                )
            )
        for lead in (72, 69, 48, 45, 24, 21):
            minute = 30 if lead % 24 == 0 else 210
            d = (lead + 23) // 24
            q = [
                next(r for r in reversed(bykey[d, t]) if int(r["minute"]) <= minute)
                for t in TIME[MASK]
            ]

            def series(k):
                s = np.full(len(TIME), np.nan)
                s[MASK] = [int(r[k]) for r in q]
                return s

            fc = {k: series(k) for k in ("combined", "original", "current", "report_service")}
            for k, tally in records.items():
                checks = {}
                for name, fld in (
                    ("target", "date"),
                    ("original", "obs_date"),
                    ("current", "updated_date"),
                ):
                    level = np.full(len(TIME), -1)
                    level[MASK] = [-1 if r[fld] < "2023-01-01" else int(r[fld] in tally) for r in q]
                    checks[name] = level
                arr = np.stack(list(checks.values()))
                checks["union"] = np.where(np.min(arr, axis=0) < 0, -1, np.max(arr, axis=0))
                for why, states in checks.items():
                    for status, code in (("present", 1), ("absent", 0), ("unknown", -1)):
                        idx = states == code
                        for a, b in PAIRS:
                            c.add(
                                "peak_" + k,
                                lead,
                                why + "_" + status,
                                a,
                                b,
                                fc[a],
                                fc[b],
                                idx & MASK,
                            )
        data["strata"].extend(c.finish())


def run(a):
    out = a.out
    out.mkdir(parents=True, exist_ok=False)
    paths = arrays(a.decisions)
    obs = archived_labels()
    truth = np.asarray([float(obs[d + "T20:00:00Z"]["flux"] or np.nan) for d in TIME])
    data = defaultdict(list)
    decisions(data, paths, truth)
    groups(data, a.decisions, a.peaks, truth)
    summaries = {}
    for title, rows in data.items():
        file = out / (title + ".csv")
        export(file, rows)
        summaries[title] = dict(rows=len(rows), sha256=sha(file))
    save(out / "profiles.json", dict(plan=PLAN, segments=SEGMENTS, peaks=PEAKS, tables=summaries))
    print(sum(map(len, data.values())), sha(out / "profiles.json"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--decisions", type=Path, required=True)
    p.add_argument("--peaks", type=Path, default=HERE.parent / "flare/data/peaks.csv")
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args())
