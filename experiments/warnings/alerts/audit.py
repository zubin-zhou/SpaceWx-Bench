"""Independent day labels, empirical ROC, operating counts and paired blocks."""

import csv
import sys
import collections
import itertools
from pathlib import Path
from fractions import Fraction as F
import numpy as np

root, out = map(Path, sys.argv[1:])
root = root.resolve() / "experiments"
sys.path.insert(0, str(root / "fractions"))
from clock_audit import catalog


def rows(path):
    with path.open() as f:
        return list(csv.DictReader(f))


def close(x, y):
    assert abs(float(x) - float(y)) < 6e-9, (x, y)


flares = catalog(root)
kp = collections.defaultdict(list)
for folder in ["decade/data", "kp/data", "kp/data-2026"]:
    for r in rows(root / folder / "observations.csv"):
        kp[r["target_utc"][:10]].append(int(r["kp_thirds"]))
ledger = collections.defaultdict(list)
for r in rows(out / "schedule.csv"):
    dt = r["date"]
    assert len(kp[dt]) == 8
    y, m = (
        (int(max(kp[dt]) >= 15), False)
        if r["service"] == "Kp"
        else (flares[dt][0], flares[dt][2])
    )
    ledger[r["period"], r["service"]].append(
        [int(r["old"]), int(r["new"]), y, int(m), int(dt[:4])]
    )


def point(x, y, p):
    # Descend each unique score, stopping at the first budget violation.
    groups = collections.defaultdict(lambda: [0, 0])
    for a, t in zip(x, y):
        groups[a][t] += 1
    budget = F(p * int((y == 0).sum()), 100)
    h = n = 0
    for s in sorted(groups, reverse=True):
        bad, hit = groups[s]
        if n + bad > budget:
            return h + (budget - n) * hit / bad, h, n
        n += bad
        h += hit
    return F(h), h, n


def block_draws(years, span):
    rng = np.random.default_rng(16122026 + span)
    groups = []
    ids = []
    for year in sorted(set(years)):
        dates = np.flatnonzero(years == year)
        size = (len(dates) + span - 1) // span
        ids.append(len(groups) + rng.integers(size, size=(10000, size)))
        groups.extend(dates[i : i + span] for i in range(0, len(dates), span))
    return groups, np.hstack(ids)


def bootstrap(x, y, years, p, span):
    groups, ids = block_draws(years, span)
    hits = np.zeros(len(ids))
    total = np.array([sum(y[ix]) for ix in groups])[ids].sum(1)
    left = np.array([sum(1 - y[ix]) for ix in groups])[ids].sum(1) * p
    for score in sorted(set(x), reverse=True):
        pos = np.array([sum((x[ix] == score) * y[ix]) for ix in groups])[ids].sum(1)
        neg = np.array([sum((x[ix] == score) * (1 - y[ix])) for ix in groups])[ids].sum(
            1
        )
        hits += np.where(
            left >= 100 * neg, pos, pos * np.maximum(0, left) / np.maximum(1, 100 * neg)
        )
        left -= 100 * neg
    return np.divide(hits, total, out=np.full(len(ids), np.nan), where=total != 0)


roc = rows(out / "roc.csv")
fr = rows(out / "frozen.csv")
assert len(roc) == 36 and len(fr) == 27
draws = {28: [], 56: []}
for r in roc:
    era, name = r["period"], r["service"]
    x, z, y, m, years = np.array(ledger[era, name]).T
    p = int(r["pct"])
    h = []
    for var, a in zip(("old", "new"), [x, z]):
        val, hits, false = point(a, y, p)
        h.append(val)
        close(val, r["hits_" + var])
        close(hits, r["deterministic_hits_" + var])
        close(false, r["deterministic_false_" + var])
    close(sum(m), r["ambiguous"])
    close((h[1] - h[0]) / sum(y), r["diff_tpr"])
    if 0 < sum(m) <= 8:
        for bits in itertools.product([0, 1], repeat=int(sum(m))):
            t = y.copy()
            t[m > 0] = bits
            effect = (point(z, t, p)[0] - point(x, t, p)[0]) / sum(t)
            assert float(r["outer_lo"]) - 1e-8 <= effect <= float(r["outer_hi"]) + 1e-8
    if r["valid28"]:
        for span in draws:
            draws[span].append(
                (r, bootstrap(z, y, years, p, span) - bootstrap(x, y, years, p, span))
            )
for span, values in draws.items():
    table = np.array([a for r, a in values])
    keep = np.isfinite(table).all(0)
    table = table[:, keep]
    obs = np.array([float(r["diff_tpr"]) for r, a in values])
    se = table.std(1, ddof=1)
    q = np.percentile(np.max(abs(table - obs[:, None]) / se[:, None], 0), 95)
    for (r, a), mu, width in zip(values, obs, q * se):
        assert keep.sum() == int(r["valid" + str(span)])
        for k, val in [("lo", mu - width), ("hi", mu + width)]:
            assert abs(float(r[k + str(span)]) - val) < 1e-7
for r in fr:
    train = np.array(ledger["2013-19", r["service"]])
    test = np.array(ledger[r["period"], r["service"]])
    for i, k in enumerate(("old", "new")):
        scores = train[:, i]
        p = int(r["pct"])
        index = (len(scores) * p - 1) // 100
        cut = sorted(scores, reverse=True)[index]
        w = F(
            len(scores) * p - 100 * int((scores > cut).sum()),
            100 * int((scores == cut).sum()),
        )
        for t, kind in enumerate(("false_", "hits_")):
            roll = test[test[:, 2] == t, i]
            close(int(sum(roll > cut)) + w * int(sum(roll == cut)), r[kind + k])
print(
    "Verified 36 ROC points, 27 frozen comparisons, paired bands and all recent six-day label patterns."
)
