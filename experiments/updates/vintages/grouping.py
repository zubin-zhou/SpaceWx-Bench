"""Relax one arrival time per bulletin to one per bulletin and target day.

Requires the forecast-only seal and the three precision tables from precision.py.
The verifier in check_precision.py uses integer replays and independent sources.
"""

import argparse
from collections import Counter, defaultdict
from itertools import groupby
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from precision import preflight, b, losses, export, source

DESIGN = "b2c401101b8dd0e33eafc8c3677c3add71ae7ec29297162996571d28b9efdb90"


def sign(low, high):
    return 1 if low > 0 else -1 if high < 0 else 0


def dimensions(folder, plans):
    out = []
    cache = {}
    for r in b.rows((folder / "bounds.csv").read_bytes()):
        key = {k: r[k] for k in ("archive", "task", "period", "old", "new", "mode")}
        task = r["task"]
        panel = (r["archive"], task, r["period"])
        if panel not in cache:
            y = losses(task, r["period"])
            cache[panel] = [
                (a[:10], v, s)
                for (a, _, _), v, s in zip(
                    b.schedule(task, r["period"]), y, plans[panel], strict=True
                )
            ]
        compare = ((int(r["new"]), 1),)
        if r["mode"] == "total":
            compare += ((int(r["old"]), -1),)
        shifts = Counter()
        for date, y, values in cache[panel]:
            for k, direction in compare:
                tied, q = values[k]
                if tied:
                    p = 1 if task == "D4" else 2
                    shifts[tied, date] += direction * (abs(q[-2] - y) ** p - abs(q[-1] - y) ** p)
        base = int(r["early_sum"])
        lower = base + sum(min(x, 0) for x in shifts.values())
        upper = base + sum(max(x, 0) for x in shifts.values())
        cells = (int(r["cells_lower_sum"]), int(r["cells_upper_sum"]))
        files = (int(r["lower_sum"]), int(r["upper_sum"]))
        b.need(cells[0] <= lower <= files[0] <= files[1] <= upper <= cells[1], "Invalid relaxation")
        if task == "D5":
            b.need(cells == (lower, upper), "Flare day duplicated")
        out.append(
            dict(
                **key,
                denominator=r["denominator"],
                groups=len(shifts),
                day_lower_sum=lower,
                day_upper_sum=upper,
                cell_sign=sign(*cells),
                day_sign=sign(lower, upper),
                file_sign=sign(*files),
            )
        )
    b.need(len(out) == 96, "Incomplete relaxation")
    return out


def transitions(folder):
    grouped = defaultdict(list)
    seconds = {
        r["scheduled_utc"]: int(max(r["stamp_utc"], r["issued_utc"])[17:19])
        for r in source()
        if r["archive"] == "ncei" and r["status"] == "retained"
    }
    for r in b.rows((folder / "files.csv").read_bytes()):
        if r["archive"] == "ncei":
            grouped[r["task"], r["period"], seconds[r["slot"]]].append(r)

    def case(row):
        return tuple(row[k] for k in ("task", "period", "old", "new", "mode"))

    out = []
    for (task, period, i, j, mode), items in groupby(
        b.rows((folder / "seconds.csv").read_bytes()), key=case
    ):
        prev = next(items)
        for s, r in enumerate(items, 1):
            col = f"{mode}_{i}{j}"
            gains = [-int(x[col]) for x in grouped[task, period, s] if x[col]]
            before, after = int(prev["recovered_sum"]), int(r["recovered_sum"])
            b.need(
                int(r["second"]) == s
                and after - before == sum(gains)
                and int(prev["delayed"]) - int(r["delayed"]) == len(gains),
                "Clock step",
            )
            out.append(
                dict(
                    task=task,
                    period=period,
                    old=i,
                    new=j,
                    mode=mode,
                    second=s,
                    arrivals=len(gains),
                    active=sum(x != 0 for x in gains),
                    sum_delta=sum(gains),
                    minimum_file=min(gains, default=None),
                    maximum_file=max(gains, default=None),
                    strict_reversal=int(before * after < 0),
                )
            )
            prev = r
    b.need(len(out) == 48 * 59, "Incomplete second differences")
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--reference", type=Path)
    a = p.parse_args()
    b.locked(HERE / "grouping.md", DESIGN)
    plans, seal = preflight()
    b.need(seal == (a.folder / "before-labels.json").read_bytes(), "Forecast scope")
    export(a.folder / "grouping.csv", dimensions(a.folder, plans), a.reference)
    export(a.folder / "transitions.csv", transitions(a.folder), a.reference)
