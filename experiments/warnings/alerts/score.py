"""Descriptive ROC functionals and frozen policies on the original daily calendar."""

import sys
import json
import csv
import hashlib
from pathlib import Path
from fractions import Fraction
import numpy as np

root, folder = map(Path, sys.argv[1:])
sys.path.insert(0, str(root.resolve() / "experiments/fractions"))
from score import verification

lock = json.loads((folder / "freeze.json").read_bytes())
assert (
    lock["schedule"]
    == hashlib.sha256((folder / "schedule.csv").read_bytes()).hexdigest()
)
with (folder / "schedule.csv").open() as f:
    schedule = list(csv.DictReader(f))
_, kp, _, flare = verification(root, None, None)


def counts(scores, y, w):
    levels, idx = np.unique(-scores, return_inverse=True)
    mask = idx[:, None] == np.arange(len(levels))
    return w @ (mask * (~y[:, None])), w @ (mask * y[:, None])


def rates(n, p, pct):
    # Expected fraction of a score tie needed to hit the common FPR.
    left = pct * n.sum(1, keepdims=True) - 100 * (n.cumsum(1) - n)
    frac = np.where(
        n == 0, (left >= 0).astype(float), np.clip(left / np.maximum(1, 100 * n), 0, 1)
    )
    strict = left >= 100 * n
    den = p.sum(1)
    return (
        np.divide((frac * p).sum(1), den, out=np.full(len(den), np.nan), where=den > 0),
        int((p[0] * strict[0]).sum()),
        int((n[0] * strict[0]).sum()),
    )


def envelope(scores, y, m, pct):
    # Lower/upper alarm weights for any assignment of uncertain labels.
    _, idx = np.unique(-scores, return_inverse=True)

    def cut(neg, cap):
        c = np.bincount(idx, weights=neg.astype(float))
        left = cap * pct - 100 * (np.cumsum(c) - c)
        return np.where(
            c == 0, left >= 0, np.clip(left / np.maximum(1, c * 100), 0, 1)
        )[idx]

    fixed = ~m & ~y
    return cut(fixed | m, fixed.sum()), cut(fixed, (fixed | m).sum())


def bounds(a, b, y, m, pct):
    al, ah = envelope(a, y, m, pct)
    bl, bh = envelope(b, y, m, pct)
    pos = y & ~m
    if not pos.any():
        return None, None

    def extreme(v, sign):
        extra = np.r_[0, np.sort(v[m] * sign)].cumsum()
        return sign * np.min(
            (sign * v[pos].sum() + extra) / (pos.sum() + np.arange(len(extra)))
        )

    return extreme(bl - ah, 1), extreme(bh - al, -1)


def weights(dates, span):
    if not span:
        return np.ones((1, len(dates)))
    rng = np.random.default_rng(16122026 + span)
    units = []
    for year in sorted(set(d[:4] for d in dates)):
        ix = np.array([i for i, d in enumerate(dates) if d.startswith(year)])
        k = (len(ix) + span - 1) // span
        ids = rng.integers(0, k, size=(10000, k))
        w = (ids[:, :, None] == np.arange(k)).sum(1)
        units.append(np.repeat(w, span, axis=1)[:, : len(ix)])
    return np.vstack([np.ones(len(dates)), np.hstack(units)])


def policy(a, y, rule):
    level, tie = rule
    alert = (a > level) + float(Fraction(tie)) * (a == level)
    return alert[y].sum(), alert[~y].sum()


def write(name, rows):
    with (folder / name).open("x", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(rows[0])
        for r in rows[1:]:
            w.writerow(
                [
                    ""
                    if x is None or isinstance(x, float) and not np.isfinite(x)
                    else f"{x:.9f}"
                    if isinstance(x, float)
                    else x
                    for x in r
                ]
            )


fixed = ["service period pct n positives hits_old false_old hits_new false_new".split()]
roc = [
    "service period pct n pos available new_issue ambiguous hits_old hits_new expected_false diff_tpr deterministic_hits_old deterministic_false_old deterministic_hits_new deterministic_false_new clean_diff outer_lo outer_hi lo28 hi28 valid28 lo56 hi56 valid56".split()
]
bands = {28: {}, 56: {}}
for period in ["2013-19", "2020-22", "2023-25", "2026-Q3"]:
    for name in ["Kp", "DSF_TDF", "PRE_TDF"]:
        rec = [r for r in schedule if r["service"] == name and r["period"] == period]
        dates = [r["date"] for r in rec]
        a, b, avail, new = [
            np.array([int(r[k]) for r in rec])
            for k in ("old", "new", "available", "changed_issue")
        ]
        y = np.array(
            [max(kp[d]) >= 15 if name == "Kp" else flare[d]["flux"] for d in dates],
            bool,
        )
        m = np.array([False if name == "Kp" else flare[d]["wide"] for d in dates], bool)
        assert y.any() and (~y).any()
        if period == "2023-25":
            if name == "Kp":
                assert [
                    y.sum(),
                    *((x >= 120)[y].sum() for x in (a, b)),
                    *((x >= 120)[~y].sum() for x in (a, b)),
                ] == [139, 8, 39, 7, 77]
            else:
                assert m.sum() == 34
        spans = [28, 56] if period in ("2023-25", "2026-Q3") else [0]
        ix = {}
        for span in spans:
            w = weights(dates, span)
            stats = [counts(x, y, w) for x in (a, b)]
            for pct in (1, 5, 10):
                (old, h0, f0), (fresh, h1, f1) = [rates(*s, pct) for s in stats]
                diff = fresh - old
                if span == spans[0]:
                    clean = (
                        [
                            rates(*counts(x[~m], y[~m], np.ones((1, (~m).sum()))), pct)[
                                0
                            ][0]
                            for x in (a, b)
                        ]
                        if (~m).any()
                        else [np.nan] * 2
                    )
                    idx = len(roc)
                    ix[pct] = idx
                    limits = bounds(a, b, y, m, pct)
                    if limits[0] is not None:
                        assert limits[0] - 1e-9 <= diff[0] <= limits[1] + 1e-9
                    roc.append(
                        [
                            name,
                            period,
                            pct,
                            len(y),
                            y.sum(),
                            avail.sum(),
                            new.sum(),
                            m.sum(),
                            old[0] * y.sum(),
                            fresh[0] * y.sum(),
                            pct * (~y).sum() / 100,
                            diff[0],
                            h0,
                            f0,
                            h1,
                            f1,
                            clean[1] - clean[0],
                            *limits,
                            *([None] * 6),
                        ]
                    )
                    if period != "2013-19":
                        fr = [
                            policy(x, y, lock["thresholds"][f"{name}/{pct}/{j}"])
                            for j, x in enumerate((a, b), 3)
                        ]
                        fixed.append(
                            [name, period, pct, len(y), y.sum(), *fr[0], *fr[1]]
                        )
                if span:
                    bands[span][ix[pct]] = diff
for span, cols in bands.items():
    use = list(cols)
    x = np.column_stack(list(cols.values()))
    valid = np.isfinite(x[1:]).all(1)
    sd = x[1:][valid].std(0, ddof=1)
    ok = sd > 1e-12
    critical = np.quantile(
        np.max(np.abs((x[1:][valid][:, ok] - x[0, ok]) / sd[ok]), 1), 0.95
    )
    for i, k in enumerate(use):
        offset = 19 if span == 28 else 22
        if ok[i] and valid.sum() >= 9500:
            roc[k][offset : offset + 2] = [
                x[0, i] - critical * sd[i],
                x[0, i] + critical * sd[i],
            ]
        roc[k][offset + 2] = valid.sum()
    print(span, valid.sum(), ok.sum(), critical)
write("roc.csv", roc)
write("frozen.csv", fixed)
