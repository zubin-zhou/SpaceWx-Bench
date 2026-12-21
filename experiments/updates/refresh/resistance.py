"""Compare frozen learners under natural gaps and every earlier availability pattern."""

import argparse
import os
from pathlib import Path

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"
import numpy as np
from threadpoolctl import threadpool_limits

from windows import GROUPS, HERE, sha, check, read, save, array_id
from inference import dump, scales, periods, ranges, generate

# The portable replay requires only NumPy and threadpoolctl.
# Cross-check this local schema against the metadata from the fitting run.
DESIGN = "656b793f0eb65bb92edaf73075a1809f2d4962fe163f3e2856b2ec799712bd1f"
DONORS = tuple(range(1975, 1997))
WIND = (
    "W",
    "flags",
    "intact11",
    "intact37",
    "intact71",
    "dispersed11",
    "dispersed37",
    "dispersed71",
    "intact",
    "dispersed",
)
OPTIONS = ("old", "D", "on_gap", *WIND, *(m + "_on_empty" for m in WIND))

SCENARIOS = ("actual", *DONORS, "1975-1984", "1985-1996", "1975-1996")
CONTRASTS = [
    ("intact", "W"),
    ("intact", "dispersed"),
    ("intact", "D"),
    ("intact", "old"),
    ("W", "D"),
    ("intact", "on_gap"),
    ("flags", "old"),
    ("dispersed", "W"),
    ("intact", "intact_on_empty"),
    ("intact_on_empty", "W_on_empty"),
    ("intact_on_empty", "dispersed_on_empty"),
    ("W_on_empty", "W"),
]


def pooled(x):
    # The donor axis is case-matched, so its loss, and never its sample size, is averaged.
    return np.concatenate(
        (
            x,
            x[:, :, 1:11].mean(2, keepdims=True),
            x[:, :, 11:].mean(2, keepdims=True),
            x[:, :, 1:].mean(2, keepdims=True),
        ),
        axis=2,
    )


def report_period(d, period, coverage, rows, pairs):
    cases = d["n"]
    n = int(cases.sum())
    complete = pooled(d["complete"]).sum((0, 1))
    empty = pooled(d["empty"]).sum((0, 1))
    data = pooled(d["loss"])
    check(np.all(complete + empty <= n + 1.0e-9) and data.shape[2] == len(SCENARIOS), "Covered")
    check(np.allclose(data[:, :, :, 0], data[:, :, 0:1, 0], rtol=1.0e-13), "Old decision changed")
    check(np.allclose(data[:, :, :, 1], data[:, :, 0:1, 1], rtol=1.0e-13), "Dst decision changed")
    for idx, name in enumerate(SCENARIOS):
        coverage.append(
            dict(period=period, mask=name, n=n, complete=complete[idx], empty=empty[idx])
        )
    for start in range(0, len(SCENARIOS), 6):
        stop = min(len(SCENARIOS), start + 6)
        sims, blocks, annual = generate(cases, data[:, :, start:stop])
        score = scales(sims)
        for j in range(stop - start):
            for t, k in enumerate(GROUPS):
                info = dict(period=period, mask=SCENARIOS[start + j], n=n, task=k)
                rows.append({**info, **dict(zip(OPTIONS, score[0, j, :, t]))})
        for first, second in CONTRASTS:
            a, b = OPTIONS.index(first), OPTIONS.index(second)
            contrasts = ranges(*[m[:, :, a] - m[:, :, b] for m in (score, blocks, annual)])
            for j in range(stop - start):
                for t, k in enumerate(GROUPS):
                    info = dict(
                        period=period,
                        mask=SCENARIOS[start + j],
                        n=n,
                        task=k,
                        first=first,
                        second=second,
                    )
                    pairs.append({**info, **contrasts[j * 4 + t]})


def run(src, out):
    cfg = read(src / "resilience.json")
    check(
        cfg["design"] == DESIGN == sha(HERE / "resilience.md")
        and cfg["donors"] == list(DONORS)
        and cfg["methods"] == list(OPTIONS)
        and cfg["start"] == 1997
        and cfg["training"] == sha(src / "training.csv"),
        "Design",
    )
    with np.load(src / "resilience.npz", allow_pickle=False) as f:
        data = {k: f[k] for k in f.files}
    check({k: array_id(v, v.dtype.str) for k, v in data.items()} == cfg["entries"], "Loss contents")
    out.mkdir(parents=True, exist_ok=False)
    tables = {k: [] for k in ("coverage", "scores", "changes")}
    for name, y, z in [("1997-2025", 1997, 2025), *periods(1975, cfg["stop"])]:
        if y < 1997:
            continue
        report_period({k: s[y - 1997 : z - 1996] for k, s in data.items()}, name, *tables.values())
    for k, rows in tables.items():
        dump(out, k, rows)
    size = {k: len(rows) for k, rows in tables.items()}
    save(out / "report.json", dict(input=sha(src / "resilience.json"), rows=size))
    print(size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("src", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.src, a.out)
