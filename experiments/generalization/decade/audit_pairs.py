"""Independent arithmetic and resampling checks used for the two long bulletin studies."""

from functools import lru_cache
from collections import Counter
import numpy as np

TOTAL = Counter()


def expect(ok, name):
    if not ok:
        raise ValueError(name)


def check(row, **values):
    for field, expected in values.items():
        value = row[field]
        if expected is None:
            valid = value == ""
        elif isinstance(expected, (int, np.integer)):
            valid = int(value) == int(expected)
        else:
            valid = abs(float(value) - expected) < 2.0e-10 * max(1.0, abs(expected))
        if not valid:
            raise ValueError((field, value, expected, row))
    TOTAL["values"] += len(values)


@lru_cache(maxsize=32)
def blocks(days):
    rng = np.random.default_rng(141201)
    design = []
    code = []
    for y in sorted(set(d.year for d in days)):
        group = [(d - d.replace(month=1, day=1)).days // 28 for d in days if d.year == y]
        order = sorted(set(group))
        n = len(order)
        base = max(code, default=-1) + 1
        code.extend([base + order.index(x) for x in group])
        design.append(rng.multinomial(n, [1 / n] * n, 10000))
    return np.asarray(code), np.hstack(design)


def verify_distribution(row, days, difference, ok, change, unit):
    code, multiplicity = blocks(days)
    ids = np.repeat(code, difference.shape[1])
    valid = ok.ravel()
    positions = ids[valid]
    amount = np.bincount(
        positions, weights=difference.ravel()[valid], minlength=multiplicity.shape[1]
    )
    n = np.bincount(positions, minlength=len(amount))
    active = len(set(ids[change.ravel() & valid]))
    check(row, blocks=len(n), active_blocks=active)
    if positions.size and len(n) > 1:
        remain = n.sum() - n
        z = remain > 0
        if z.any():
            deleted = (amount.sum() - amount)[z] / unit / remain[z]
            check(row, delete_min=deleted.min(), delete_max=deleted.max())
    if active < 2:
        check(row, low=None, high=None)
        return
    sums = multiplicity @ amount
    counts = multiplicity @ n.astype("float64")
    valid = counts > 0
    check(row, nonempty=int(valid.sum()))
    if valid.sum() >= 9500:
        lo, hi = np.percentile(sums[valid] / unit / counts[valid], [2.5, 97.5])
        check(row, low=lo, high=hi)
    else:
        check(row, low=None, high=None)
    TOTAL["resampled"] += 1


def penalty(task, y, p):
    if task == "R3":
        return p * p - 200 * p * y + 10000 * y, 10000
    return np.maximum(y - p, p - y), 3 if task == "Kp" else 8


def verify_pair(row, task, days, y, p, q, ip=None, iq=None):
    valid = (y != -1) & (p != -1) & (q != -1)
    lp, scale = penalty(task, y, p)
    lq, _ = penalty(task, y, q)
    u, v = lp[valid], lq[valid]
    a, b = p[valid], q[valid]
    n = len(a)
    check(
        row,
        n=n,
        changed=(a != b).sum(),
        higher=(a > b).sum(),
        lower=(a < b).sum(),
        better=(u < v).sum(),
        worse=(u > v).sum(),
        numerator=u.sum() - v.sum(),
        divisor=n * scale,
    )
    if ip is not None:
        count = valid.sum(axis=1)
        check(
            row,
            switched=count[ip != iq].sum(),
            a_default=count[ip < 0].sum(),
            b_default=count[iq < 0].sum(),
        )
    if task != "Ap":
        limit = 15 if task == "Kp" else 10
        hit = y[valid] >= (15 if task == "Kp" else 1)
        check(row, positive=hit.sum())
        for side, pred in [("a", a), ("b", b)]:
            mat = np.bincount(2 * hit.astype(int) + (pred >= limit), minlength=4)
            check(row, **{side + "_" + k: mat[j] for j, k in enumerate(["tn", "fp", "fn", "tp"])})
    if n:
        check(
            row,
            a_loss=u.mean() / scale,
            b_loss=v.mean() / scale,
            delta=(u.mean() - v.mean()) / scale,
        )
        if (a != b).any():
            check(row, changed_delta=(u.sum() - v.sum()) / scale / (a != b).sum())
    else:
        check(row, delta=None, a_loss=None, b_loss=None, low=None, high=None)
    verify_distribution(row, days, lp - lq, valid, p != q, scale)
    TOTAL["pairs"] += 1
    return lp - lq, valid


def verify_shift(row, days, alt, reference):
    diff, va, unit = alt
    original, vb, z = reference
    expect(unit == z, "Scale")
    ok = va & vb
    n = ok.sum()
    change = diff - original
    check(
        row,
        n=n,
        affected=np.count_nonzero(change[ok]),
        divisor=n * unit,
        numerator=change[ok].sum(),
    )
    if n:
        a, b = diff[ok].mean() / unit, original[ok].mean() / unit
        check(row, alternative=a, reference=b, delta=a - b)
    else:
        check(row, delta=None, alternative=None, reference=None)
    verify_distribution(row, days, change, ok, change != 0, unit)
    TOTAL["shifts"] += 1
