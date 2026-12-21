"""Paired intervals for any complete one-stream submission versus five admissible baselines."""

import argparse
import math
import os
from pathlib import Path

for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[k] = "1"
import numpy as np
from threadpoolctl import threadpool_limits

from acquire import HERE, PAIRS, TASKS, MODELS, load_cells, save, sha, need
from inference import dump, periods, scales, generate, ranges
from risk import policy_rows
from submit import parse, metrics

METHODS = ("submission", "D", "W", "equal", "pooled", "state")


def blocks(sums, calendar, reference, submission):
    size = (max(sums) - 1979, 14, len(PAIRS), len(MODELS), len(METHODS))
    loss = np.zeros((*size, 4))
    diff = np.zeros(size, dtype=np.int64)
    n = np.zeros(size[:2], dtype=np.int64)
    for y in calendar:
        if y < 1980:
            continue
        for (b, t), (count, stamp) in calendar[y].items():
            n[y - 1980, b] += count
        for (o, h, m, c, b, t, j), (count, _, d, w, _) in sorted(sums[y].items()):
            key = (y, o, h, m, c)
            idx = (y - 1980, b, PAIRS.index((o, h)), MODELS.index(m))
            _, base, _ = reference[key]
            p = np.asarray([submission[key], 1.0, 0.0, 0.5, base[5], base[6]])
            loss[idx][:, TASKS.index(j)] += p * d + (1 - p) * w
            if j == TASKS[0]:
                diff[idx] += count * (p != p[0])
    return n, loss, diff


def run(folder, file, out):
    sums, calendar = load_cells(folder / "panel")
    stop = max(sums)
    reference = policy_rows(folder / "policy", stop)
    submission = parse(file, stop)
    scores = {
        (r["start"], r["last"], r["old"], r["new"], r["learner"], r["task"]): r
        for r in metrics(sums, file, stop)
    }
    n, loss, diff = blocks(sums, calendar, reference, submission)
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for period, y, z in periods(1980, stop):
        part = slice(y - 1980, z - 1979)
        samples, raw, annual = generate(n[part], loss[part])
        fitted = scales(samples)
        changes = diff[part].sum((0, 1))
        count = int(n[part].sum())
        for k, label in enumerate(METHODS[1:], 1):
            intervals = ranges(*[a[..., 0, :] - a[..., k, :] for a in (fitted, raw, annual)])
            for i, (o, h) in enumerate(PAIRS):
                for j, model in enumerate(MODELS):
                    for t, name in enumerate(TASKS):
                        pos = (i * len(MODELS) + j) * len(TASKS) + t
                        value = fitted[0, i, j, 0, t]
                        if (y, z, o, h, model, name) in scores:
                            ref = scores[y, z, o, h, model, name]
                            need(
                                int(ref["n"]) == count
                                and math.isclose(
                                    value, ref["score"], rel_tol=1.0e-11, abs_tol=1.0e-13
                                ),
                                "Submission score",
                            )
                        rows.append(
                            dict(
                                period=period,
                                old=o,
                                new=h,
                                learner=model,
                                task=name,
                                metric="RMSE" if t < 2 else "Brier",
                                n=count,
                                baseline=label,
                                decisions_different=changes[i, j, k],
                                score=value,
                                reference=fitted[0, i, j, k, t],
                                **intervals[pos],
                            )
                        )
    dump(out, "contrasts", rows)
    save(
        out / "report.json",
        dict(
            decisions=sha(file),
            reference=sha(folder / "policy" / "policy.json"),
            costs=sha(folder / "panel" / "cells.csv"),
            rows=len(rows),
            scores=sha(out / "contrasts.csv"),
        ),
    )
    print(len(rows), "paired comparisons")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("decisions", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--data", type=Path, default=HERE / "data")
    args = p.parse_args()
    with threadpool_limits(limits=1):
        run(args.data, args.decisions, args.out)
