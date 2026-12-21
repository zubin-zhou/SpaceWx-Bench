"""Cross-learner scores, ensemble variance and paired sensitivity bands."""

import os

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"
from pathlib import Path
import argparse
import numpy as np
from threadpoolctl import threadpool_limits

from ensemble import LABELS, METHODS
from train_paired import PLAN
from transit import PATHS, LAGS, GATES, BURSTS
from windows import HERE, GROUPS, SEEDS, check, array_id, sha, read, save
from inference import generate, scales, ranges, family, dump, DRAWS, SEED

CONTRASTS = (
    [("intact", k) for k in ("plain", "dispersed", "on_gap", "on_empty", "old", "D")]
    + [("plain", k) for k in ("old", "D", "on_gap", "on_empty")]
    + [("dispersed", "plain")]
    + [
        (a + str(j), b + str(j))
        for a, b in (("intact", "plain"), ("intact", "dispersed"), ("dispersed", "plain"))
        for j in SEEDS
    ]
)


def summarize(s, tag, ordinal, rows, selected):
    sizes = s[tag + "_n"]
    n = int(sizes.sum())
    for g, gate in enumerate(GATES):
        for i, lag in enumerate(LAGS):
            data = s[tag + "_loss"][:, :, g, i]
            draws, b, y = generate(sizes, data, seed=SEED + 2 * ordinal)
            scores = scales(draws)
            anchor = dict(segment=tag, gate=gate, extra_hours=lag, n=n)
            for f, feed in enumerate(PATHS):
                for j, model in enumerate(LABELS):
                    base = dict(anchor, feed=feed, learner=model)
                    for task, t in enumerate(GROUPS):
                        rows["scores"].append(
                            dict(base, task=t, **dict(zip(METHODS, scores[0, f, j, :, task])))
                        )
                        losses = draws[0, f, j, :, task]
                        for k, scheme in enumerate(METHODS[9:12]):
                            member = losses[3 * k : 3 * k + 3].mean()
                            used = losses[9 + k]
                            diff = member - used
                            check(diff >= -1.0e-11, "Dispersion")
                            if j < 2 and k == 0:
                                check(abs(diff) < 1.0e-11, "Deterministic")
                                diff = 0.0
                            rows["variance"].append(
                                dict(
                                    base,
                                    task=t,
                                    scheme=scheme,
                                    mean_loss=member,
                                    ensemble_loss=used,
                                    variance=max(0.0, diff),
                                )
                            )
                    if g == i == 0 and feed in ("O", "M"):
                        selected.append(
                            (
                                base,
                                scores[: 1 + DRAWS, f, j, 10, 0] - scores[: 1 + DRAWS, f, j, 9, 0],
                            )
                        )
            for first, second in CONTRASTS:
                u, v = METHODS.index(first), METHODS.index(second)
                result = ranges(*[z[..., u, :] - z[..., v, :] for z in (scores, b, y)])
                for f, feed in enumerate(PATHS):
                    for j, model in enumerate(LABELS):
                        for idx, t in enumerate(GROUPS):
                            row = result[(f * 3 + j) * 4 + idx]
                            rows["changes"].append(
                                dict(
                                    anchor,
                                    feed=feed,
                                    learner=model,
                                    task=t,
                                    first=first,
                                    second=second,
                                    **row,
                                )
                            )
            del scores, draws


def run(src, out):
    meta = read(src / "families.json")
    check(
        meta["plan"] == PLAN == sha(HERE / "learners.md")
        and meta["models"] == LABELS
        and meta["methods"] == METHODS,
        "Design",
    )
    with np.load(src / "families.npz", allow_pickle=False) as f:
        s = {k: f[k] for k in f.files}
    check({k: array_id(m, m.dtype.str) for k, m in s.items()} == meta["arrays"], "Stats")
    rows = {k: [] for k in ("scores", "variance", "changes", "joint")}
    chosen = []
    for j, tag in enumerate(BURSTS):
        summarize(s, tag, j, rows, chosen)
    check(len(chosen) == 18, "Joint family")
    cv, sd, low, high = family(np.stack([x for _, x in chosen], axis=1))
    for i, (base, v) in enumerate(chosen):
        rows["joint"].append(
            dict(
                base,
                task="Dst",
                first="intact",
                second="plain",
                delta=v[0],
                sd=sd[i],
                critical=cv,
                low=low[i],
                high=high[i],
            )
        )
    out.mkdir(parents=True, exist_ok=False)
    for k, t in rows.items():
        dump(out, k, t)
    size = {k: len(t) for k, t in rows.items()}
    save(out / "report.json", dict(inputs=sha(src / "families.json"), rows=size))
    print(size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.src, a.out)
