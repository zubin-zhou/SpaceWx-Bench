"""Matched uncertainty across three disjoint MagNet segments."""

import os

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"
from pathlib import Path
import argparse
import numpy as np
from threadpoolctl import threadpool_limits

from transit import DESIGN, BURSTS, OPTIONS, CONTRASTS, CHANGES, PATHS, GATES, LAGS
from inference import generate, dump, scales, ranges, family, SEED
from windows import HERE, array_id, sha, read, save, check, GROUPS


def summarize(name, ordinal, s, records, primary):
    get = lambda k: s[name + "_" + k]
    counts = get("n")
    n = int(counts.sum())
    events = get("events").sum((0, 1))
    for g, gate in enumerate(GATES):
        for i, lag in enumerate(LAGS):
            keys = dict(segment=name, gate=gate, extra_hours=lag, n=n)
            x = get("loss")[:, :, g, i]
            means, blocks, annual = generate(counts, x, seed=SEED + 2 * ordinal)
            scores = scales(means)
            for p, view in enumerate(PATHS):
                info = dict(keys, feed=view)
                summary = {
                    k: int(get(k)[:, :, g, i, p].sum()) for k in ("observed", "empty", "complete")
                }
                records["coverage"].append(dict(info, **summary))
                for t, task in enumerate(GROUPS):
                    records["scores"].append(
                        dict(
                            info,
                            task=task,
                            positive="" if t < 2 else events[t - 2],
                            **dict(zip(OPTIONS, scores[0, p, :, t])),
                        )
                    )
            for first, second in CONTRASTS:
                m, j = OPTIONS.index(first), OPTIONS.index(second)
                estimates = ranges(*[z[:, :, m] - z[:, :, j] for z in (scores, blocks, annual)])
                for p, view in enumerate(PATHS):
                    for t, task in enumerate(GROUPS):
                        idx = p * 4 + t
                        records["contrasts"].append(
                            dict(
                                keys,
                                feed=view,
                                task=task,
                                first=first,
                                second=second,
                                **estimates[idx],
                            )
                        )
                if (gate, lag, first, second) == (45, 0, "intact", "W"):
                    primary[name] = scores[:, 3, m, 0] - scores[:, 3, j, 0]
            for first, second in CHANGES:
                m, j = PATHS.index(first), PATHS.index(second)
                estimates = ranges(*[z[:, m] - z[:, j] for z in (scores, blocks, annual)])
                for u, model in enumerate(OPTIONS):
                    for t, task in enumerate(GROUPS):
                        records["paths"].append(
                            dict(
                                keys,
                                learner=model,
                                task=task,
                                first=first,
                                second=second,
                                **estimates[u * 4 + t],
                            )
                        )


def run(src, out):
    spec = read(src / "segments.json")
    check(
        spec["plan"] == DESIGN == sha(HERE / "transfer.md") and spec["methods"] == list(OPTIONS),
        "Transfer plan",
    )
    with np.load(src / "segments.npz", allow_pickle=False) as f:
        data = {k: f[k] for k in f.files}
    check(spec["arrays"] == {k: array_id(m, m.dtype.str) for k, m in data.items()}, "Statistics")
    rows = {k: [] for k in ("schedule", "coverage", "scores", "contrasts", "paths", "joint")}
    primary = {}
    for f, entry in sorted(spec["calendar"].items()):
        rows["schedule"].append(dict(segment=f[:6], year=f[7:11], **entry))
    for j, name in enumerate(BURSTS):
        summarize(name, j, data, rows, primary)
    values = np.column_stack([s[:10001] for s in primary.values()])
    critical, sd, low, high = family(values)
    for j, name in enumerate(primary):
        rows["joint"].append(
            dict(
                segment=name,
                gate=45,
                extra_hours=0,
                feed="M",
                first="intact",
                second="W",
                task="Dst",
                delta=values[0, j],
                sd=sd[j],
                critical=critical,
                low=low[j],
                high=high[j],
            )
        )
    out.mkdir(parents=True, exist_ok=False)
    for k, a in rows.items():
        dump(out, k, a)
    size = {k: len(a) for k, a in rows.items()}
    save(out / "report.json", dict(input=sha(src / "segments.json"), rows=size))
    print(size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.src, a.out)
