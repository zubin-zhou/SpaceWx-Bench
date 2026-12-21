"""Score the largest excess over four tasks against every constant D/W lottery."""

import argparse
import os
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np
from threadpoolctl import threadpool_limits

from acquire import HERE, need, sha, TASKS, load_cells, PAIRS, MODELS, save
from compare import blocks, METHODS
from inference import DRAWS, generate, periods, dump
from risk import policy_rows
from submit import parse

PLAN = "2f95040a3a3068f29409da241d029ecee08befd8fcf493c9370b2d3614f29918"
LABELS = ("D-W", "rule-D", "rule-W")


def statistics(d, u, v):
    a = max(0.0, *d)
    b = max(0.0, *(-d))
    fixed = a * b / (a + b) if a + b else 0.0
    worse = max(*u, *v)
    return fixed, worse, fixed - worse


def project(lo, hi):
    # Propagate a component-wise box. The signs in the second column reverse.
    def cost(x, y):
        a = max(0.0, *x)
        b = max(0.0, *(-y))
        return a * b / (a + b) if a + b else 0.0

    g0 = cost(lo[0], hi[0])
    g1 = cost(hi[0], lo[0])
    r0 = np.max(lo[1:])
    r1 = np.max(hi[1:])
    return dict(
        constant_low=g0,
        constant_high=g1,
        rule_low=r0,
        rule_high=r1,
        margin_low=g0 - r1,
        margin_high=g1 - r0,
    )


def rectangle(x, original):
    std = x.std(axis=0, ddof=1)
    active = np.ptp(x, axis=0) > 0
    sd = np.where(active, std, 0.0)
    scaled = np.divide(abs(x - original), sd, out=np.zeros_like(x), where=sd > 0.0)
    k = np.quantile(scaled.max(axis=(1, 2)), 0.95)
    return k, sd, original - k * sd, original + k * sd


def detail(z, origin, info, rows, components):
    core = z[0]
    d = core[0]
    opt, rule, margin = statistics(*core)
    a, b = max(0, *d), max(0, *(-d))
    p = b / (a + b) if a + b else 0.5
    argmax = lambda arr: "|".join(k for k, v in zip(TASKS, arr) if v == max(arr))
    who = argmax(core[1:].max(0))
    if len(z) > DRAWS + 1:
        dels = [statistics(*v)[2] for v in z[2 * DRAWS + 1 :]]
        low, high = min(dels), max(dels)
    else:
        low = high = ""
    for kind, start in [("block", 1), ("year", DRAWS + 1)]:
        draw = z[start : start + DRAWS]
        if not len(draw):
            continue
        need(len(draw) == DRAWS, "Wrong resamples")
        k, sd, lo, hi = rectangle(draw, core)
        part = dict(info, resample=kind)
        for j, q in enumerate(LABELS):
            for t, task in enumerate(TASKS):
                components.append(
                    dict(
                        part,
                        component=q,
                        task=task,
                        value=core[j, t],
                        sd=sd[j, t],
                        low=lo[j, t],
                        high=hi[j, t],
                    )
                )
        bands = project(lo, hi)
        need(bands["margin_low"] - 1e-14 <= margin <= bands["margin_high"] + 1e-14, "Projection")
        rows.append(
            dict(
                part,
                p_D=origin,
                p_constant=p,
                constant=opt,
                rule=rule,
                margin=margin,
                worst=who,
                critical=k,
                delete_min=low,
                delete_max=high,
                **bands,
            )
        )


def run(data, file, out):
    need(sha(HERE / "frontier.md") == PLAN, "Diagnostic protocol")
    sums, calendar = load_cells(data / "panel")
    last = max(sums)
    ref = policy_rows(data / "policy", last)
    mine = parse(file, last) if file else {k: v[1][6] for k, v in ref.items()}
    counts, losses, _ = blocks(sums, calendar, ref, mine)
    rows = []
    components = []
    active = list(range(1, len(METHODS))) if not file else [0]
    support = np.zeros(losses.shape[:-1])
    old = np.zeros(losses.shape[:4] + (4,))
    for year in range(1980, last + 1):
        for (o, h, m, c, b, t, j), (n, base, _, _, _) in sorted(sums[year].items()):
            key = (year, o, h, m, c)
            address = (year - 1980, b, PAIRS.index((o, h)), MODELS.index(m))
            old[address][TASKS.index(j)] += base
            if j == TASKS[0]:
                q = ref[key][1]
                support[address] += n * np.array([mine[key], 1.0, 0.0, 0.5, q[5], q[6]])
    values = np.concatenate([losses, old[..., None, :]], axis=4)
    for period, first, stop in periods(1980, last):
        sl = slice(first - 1980, stop - 1979)
        n = int(counts[sl].sum())
        average = support[sl].sum((0, 1)) / n
        for width in [28, 56] if period == "1980-2025" else [28]:
            draws, _, _ = generate(counts[sl], values[sl], width)
            for j, (o, h) in enumerate(PAIRS):
                for m, model in enumerate(MODELS):
                    sample = draws[:, j, m]
                    x = sample[:, -1]
                    need((x > 0.0).all(), "Undefined normalization")
                    d, w = sample[:, 1], sample[:, 2]
                    for z in active:
                        a = sample[:, z]
                        vector = np.stack(((d - w) / x, (a - d) / x, (a - w) / x), axis=1)
                        info = dict(
                            period=period,
                            span=width,
                            old=o,
                            new=h,
                            learner=model,
                            policy=METHODS[z],
                            n=n,
                        )
                        detail(vector, average[j, m, z], info, rows, components)
    out.mkdir(exist_ok=False, parents=True)
    dump(out, "margins", rows)
    dump(out, "components", components)
    size = dict(margins=len(rows), components=len(components))
    save(
        out / "report.json",
        dict(
            input=sha(data / "panel" / "cells.csv"),
            rule=sha(data / "policy" / "policy.json"),
            submission=sha(file) if file else None,
            rows=size,
            plan=PLAN,
        ),
    )
    print(size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--data", type=Path, default=HERE / "data")
    p.add_argument("--submission", type=Path)
    args = p.parse_args()
    with threadpool_limits(limits=1):
        run(args.data, args.submission, args.out)
