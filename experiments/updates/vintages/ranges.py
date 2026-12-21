"""All constant-backup sensitivity, using integer losses before division.

This follows the exploratory ranges.md protocol. It does not fit a backup.
It recomputes the chronological selector and verifies the earlier seal
before joining historical verification data.
"""

import argparse
from collections import Counter, defaultdict
from datetime import timedelta
from fractions import Fraction
from math import sqrt
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import control
from plan import PERIODS, TASKS, write, db, aliases
from study import COMPARISONS, SEALED, b
from extract import HERE, need, read, digest

DESIGN = "5ee844ae1c0ec3fe3212b6de04bbfb10cd16d2a5b0572b2faf5929c10224ed8d"


def service_range(task, constant, histogram, n):
    """Return min, max and positive set of the dual-minus-single mean loss.

    constant is the integer loss difference without the cost of the backup
    on the newly served targets. The same expression covers latest - first.
    """
    m = sum(histogram.values())
    kp = task == "D4"
    scale, upper = (3, 27) if kp else (100, 100)
    unit = n * (3 if kp else 10000)

    def gap(x):
        k = 1 if kp else 2
        return constant - sum(freq * abs(x - y) ** k for y, freq in histogram.items())

    f0, f1 = gap(0), gap(upper)
    bottom = min(f0, f1)
    lower = right = None
    if not m:
        peak = constant
        if peak > 0:
            lower, right = 0, upper
    elif kp:
        g = [gap(x) for x in range(28)]
        peak = max(g)
        if peak > 0:
            i = min(i for i, v in enumerate(g) if v > 0)
            j = max(i for i, v in enumerate(g) if v > 0)
            lower = 0 if i == 0 else i - Fraction(g[i], g[i] - g[i - 1])
            right = 27 if j == 27 else j + Fraction(g[j], g[j] - g[j + 1])
    else:
        t = sum(y * freq for y, freq in histogram.items())
        disc = t * t + m * f0
        peak = Fraction(disc, m)
        if disc > 0:
            lower = max(0, (t - sqrt(disc)) / m)
            right = min(upper, (t + sqrt(disc)) / m)
    need((peak > 0) == (lower is not None), "Positive set")
    need(peak >= max(f0, f1), "Concavity")
    return dict(
        min_gap=bottom / unit,
        max_gap=float(peak / unit),
        worse_left=None if lower is None else float(lower / scale),
        worse_right=None if right is None else float(right / scale),
        include_left=int(f0 > 0),
        include_right=int(f1 > 0),
        default=gap(6 if kp else 5) / unit,
        alt_low=gap(3 if kp else 0) / unit,
        alt_high=gap(9 if kp else 10) / unit,
    )


def gate(second, slots, due, by_slot):
    pool = [r for s in slots for r in by_slot[s] if (r["archive"] == "ncei") == (second == "ncei")]
    need(not any(max(r["issued_utc"], r["stamp_utc"]) <= due for r in pool), "Missed eligible file")
    if not pool:
        return "absent"
    if any(r["issued_utc"] <= due for r in pool):
        return "archive_late"
    return "issued_late"


def summarize(a, second, due, index, grid, targets, policy, task, j, omit):
    kp = task == "D4"
    divisor, backup, threshold, event = (3, 6, 15, 15) if kp else (10000, 5, 10, 100)
    hist = Counter()
    counts = Counter()
    sums = Counter()
    n = 0
    for (i, u, x), (k, v, z), (t, slots, _), (y, _) in zip(a, second, grid, targets, strict=True):
        if t[:4] == omit:
            continue
        n += 1
        y = round(y * (3 if kp else 100))
        left_loss = abs(x - y) ** (1 if kp else 2)
        r = abs(z - y) ** (1 if kp else 2)
        need(u >= v, "Violates coverage nesting")
        if v < 0 <= u:
            hist[y] += 1
            counts[gate(policy, slots[: j + 1], due[slots[j]], index)] += 1
            counts["events"] += int(y >= event)
            counts["hits"] += int(x >= threshold and y >= event)
            counts["false_alarms"] += int(x >= threshold and y < event)
            sums["incoming"] += left_loss
            need(z == backup, "Previous backup")
            key = "extra"
        elif u != v:
            key = "switched_slot"
        elif i != k:
            key = "switched_copy"
        else:
            need(left_loss == r and x == z, "Same forecast")
            key = "other"
        counts[key] += 1
        sums[key] += left_loss - r
        sums["total"] += left_loss - r
    m = sum(hist.values())
    need(
        m == counts["extra"] == counts["absent"] + counts["issued_late"] + counts["archive_late"],
        "Coverage partition",
    )
    keys = ("extra", "switched_slot", "switched_copy", "other")
    need(sum(counts[k] for k in keys) == n, "Population")
    need(sum(sums[k] for k in keys) == sums["total"], "Partition")
    envelope = service_range(
        task, sums["switched_slot"] + sums["switched_copy"] + sums["incoming"], hist, n
    )
    need(envelope["default"] == sums["total"] / (n * divisor), "Loss accounting")
    return dict(
        scheduled=n,
        **{
            k: counts[k]
            for k in keys
            + ("absent", "issued_late", "archive_late", "events", "hits", "false_alarms")
        },
        incoming_loss=sums["incoming"] / divisor,
        **{k + "_contribution": sums[k] / (n * divisor) for k in keys},
        **envelope,
    )


def run(study, out):
    need(
        digest(HERE / "ranges.md") == DESIGN and digest(study / "before-labels.json") == SEALED,
        "Design or decision hashes",
    )
    selected = control.replay(study)[0]
    lookup = defaultdict(list)
    for r in aliases().values():
        if r["scheduled_utc"]:
            lookup[r["scheduled_utc"]].append(r)
    original = {
        (r["task"], r["period"], int(r["minutes"]), int(r["cycle"]), r["a"], r["b"]): float(
            r["delta"]
        )
        for r in read(study / "contrasts.csv")
        if r["support"] == "complete"
    }
    result = []
    for task in TASKS:
        for period in PERIODS:
            grid = list(b.schedule(task, period))
            targets = b.labels(task, period, grid)[0]
            for minutes in db.DELAYS:
                for j in range(4):
                    due = {
                        s[j]: b.stamp(b.utc(s[j]) + timedelta(minutes=minutes)) for _, s, _ in grid
                    }
                    for a, c in COMPARISONS:
                        left, right = (selected[task, period, minutes, j, k] for k in (a, c))
                        for year in (
                            ["none", "2023", "2024", "2025"] if period == "2023-25" else ["none"]
                        ):
                            d = summarize(left, right, due, lookup, grid, targets, c, task, j, year)
                            if year == "none":
                                need(
                                    abs(
                                        d["default"]
                                        - original.pop((task, period, minutes, j, a, c))
                                    )
                                    < 1e-13,
                                    "Default mismatch",
                                )
                            result.append(
                                dict(
                                    task=task,
                                    period=period,
                                    minutes=minutes,
                                    cycle=j,
                                    a=a,
                                    b=c,
                                    omit=year,
                                    **d,
                                )
                            )
    need(not original and len(result) == 480, "Exhaustive contrasts")
    write(out, result)
    print(len(result), digest(out))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("study", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    run(a.study, a.out)
