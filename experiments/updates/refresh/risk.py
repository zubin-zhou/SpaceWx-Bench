"""All annual policies, utility comparisons and a shared-decision sensitivity analysis."""

import argparse
import csv
import os
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
from threadpoolctl import threadpool_limits

from acquire import (
    DETAIL,
    PLAN,
    HERE,
    TASKS,
    PAIRS,
    MODELS,
    load_cells,
    keys,
    read,
    save,
    sha,
    need,
)
from submit import parse, COLUMNS
from inference import dump, periods, generate, ranges, family, scales

POLICIES = ["old", "D", "W", "both", "equal", "pooled", "state", "separate"]
COMPARISONS = [("state", b) for b in ("pooled", "D", "W", "equal", "old", "both", "separate")] + [
    ("pooled", "D"),
    ("pooled", "W"),
    ("D", "W"),
    ("separate", "pooled"),
]


def policy_rows(folder, end):
    version = read(folder / "policy.json")
    need(
        version["rule"] == sha(HERE / "acquire.py")
        and version["protocol"] == PLAN
        and version["last"] == end,
        "Unexpected policy",
    )
    need(
        version["choices"] == sha(folder / "choices.csv")
        and version["inputs"] == sha(folder / "views.json"),
        "Unsealed model",
    )
    choices = {}
    with (folder / "choices.csv").open(encoding="ascii", newline="") as f:
        rows = csv.reader(f, strict=True)
        need(next(rows) == DETAIL, "Choice columns")
        for year, old, new, m, c, release, support, mode, pool, state, *other in rows:
            key = (int(year), int(old), int(new), m, int(c))
            need(key not in choices and len(other) == 7, "Duplicate policy")
            p = [0.0, 1.0, 0.0, 0.0, 0.5, float(pool), float(state)]
            q = [float(v) for v in other[:4]]
            need(all(0 <= v <= 1 for v in p + q), "Probability")
            choices[key] = (release, p, q)
    need(
        len(choices) == version["decisions"]
        and set(choices) == {k for y in range(1980, end + 1) for k in keys(y)},
        "Support",
    )
    return choices


def cube(sums, calendar, choices):
    # Year, calendar block, pair, learner, policy, task.
    n_years = max(sums) - 1979
    size = (n_years, 14, len(PAIRS), len(MODELS), len(POLICIES), len(TASKS))
    losses = np.zeros(size)
    counts = np.zeros((n_years, 14), dtype="<i8")
    exposure = np.zeros(size)
    affected = np.zeros(size[:4] + (len(COMPARISONS), 4), dtype="<i8")
    for y in range(1980, max(sums) + 1):
        i = y - 1980
        for (b, t), (n, _) in calendar[y].items():
            counts[i, b] += n
        for (o, h, m, c, b, early, j), (n, before, D, W, B) in sorted(sums[y].items()):
            p = PAIRS.index((o, h))
            mod = MODELS.index(m)
            task = TASKS.index(j)
            _, probs, per_task = choices[(y, o, h, m, c)]
            q = np.array([*probs, per_task[task]])
            row = q * D + (1 - q) * W
            row[0] = before
            row[3] = B
            losses[i, b, p, mod, :, task] += row
            exposure[i, b, p, mod, :, task] += n * q
            for k, (a, z) in enumerate(COMPARISONS):
                if (
                    a in ("old", "both")
                    or z in ("old", "both")
                    or q[POLICIES.index(a)] != q[POLICIES.index(z)]
                ):
                    affected[i, b, p, mod, k, task] += n
    return counts, losses, exposure, affected


def product(a, b):
    return a * b / (a + b) if a + b > 0 else 0.0


def constraints(period, block, results):
    need(np.all(block[:, :, :, 0, :] > 0), "Zero normalizer")
    gaps = (block[:, :, :, 1] - block[:, :, :, 2]) / block[:, :, :, 0]
    for i, (old, new) in enumerate(PAIRS):
        for j, model in enumerate(MODELS):
            x = gaps[:, i, j]
            factor, sd, lo, hi = family(x)
            d = x[0]
            row = dict(period=period, old=old, new=new, learner=model)
            for t, target in enumerate(TASKS):
                results["relative"].append(
                    dict(
                        **row, task=target, d=d[t], sd=sd[t], critical=factor, low=lo[t], high=hi[t]
                    )
                )
            a, b = max(0.0, max(d)), max(0.0, max(-d))
            lower = product(max(0.0, max(lo)), max(0.0, max(-hi)))
            upper = product(max(0.0, max(hi)), max(0.0, max(-lo)))
            results["conflict"].append(
                dict(
                    **row,
                    A=a,
                    B=b,
                    p=b / (a + b) if a + b else 0.5,
                    regret=product(a, b),
                    low=lower,
                    high=upper,
                )
            )


def period_report(period, cnt, raw, use, diff, out):
    draws, blocks, years = generate(cnt, raw)
    scores = scales(draws)
    n = int(cnt.sum())
    amount = use.sum((0, 1)) / n
    decisions = diff.sum((0, 1))
    for j, (o, h) in enumerate(PAIRS):
        for m, model in enumerate(MODELS):
            for t, task in enumerate(TASKS):
                row = dict(period=period, old=o, new=h, learner=model, task=task, n=n)
                for r, label in enumerate(POLICIES):
                    answer = scores[0, j, m, r, t]
                    share = amount[j, m, r, t] if label not in ("old", "both") else ""
                    out["policies"].append(dict(**row, policy=label, score=answer, p_D=share))
    for k, (first, second) in enumerate(COMPARISONS):
        a, b = map(POLICIES.index, (first, second))
        values = [x[:, :, :, a] - x[:, :, :, b] for x in (scores, blocks, years)]
        rows = ranges(*values)
        for j, (o, h) in enumerate(PAIRS):
            for m, model in enumerate(MODELS):
                for t, task in enumerate(TASKS):
                    out["comparisons"].append(
                        dict(
                            period=period,
                            old=o,
                            new=h,
                            learner=model,
                            task=task,
                            n=n,
                            first=first,
                            second=second,
                            affected=decisions[j, m, k, t],
                            **rows[(j * len(MODELS) + m) * len(TASKS) + t],
                        )
                    )
    constraints(period, draws, out)


def run(data, pol, out):
    sums, calendar = load_cells(data)
    choices = policy_rows(pol, max(sums))
    blocks = cube(sums, calendar, choices)
    out.mkdir(exist_ok=False, parents=True)
    # Export an admissible entry without the unconstrained selectors.
    form = out / "reference.csv"
    with form.open("x", encoding="ascii", newline="") as f:
        wr = csv.writer(f, lineterminator="\n")
        wr.writerow(COLUMNS)
        for k, (release, r, _) in choices.items():
            wr.writerow([*k, release, format(r[6], ".20f")])
    checked = parse(form, max(sums))
    need(all(abs(choices[k][1][6] - v) < 5e-16 for k, v in checked.items()), "Export")
    result = {key: [] for key in ["policies", "comparisons", "conflict", "relative"]}
    for name, first, last in periods(1980, max(sums)):
        part = [a[first - 1980 : last - 1979] for a in blocks]
        period_report(name, *part, result)
    for k, v in result.items():
        dump(out, k, v)
    size = {k: len(v) for k, v in result.items()}
    save(
        out / "report.json",
        dict(inputs=sha(data / "cells.csv"), choice=sha(pol / "policy.json"), rows=size),
    )
    print(size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("data", "policy", "out"):
        p.add_argument(k, type=Path)
    cmd = p.parse_args()
    with threadpool_limits(limits=1):
        run(cmd.data, cmd.policy, cmd.out)
