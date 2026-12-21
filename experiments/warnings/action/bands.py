"""Fixed-prediction paired block sensitivity. Pairs stay in the same draw."""

from datetime import date

import numpy as np
from common import money, need, write

B = 10_000


def labels_for(days, width, mode="primary"):
    if mode == "primary":
        return [
            (d[:4], (int((date.fromisoformat(d) - date(int(d[:4]), 1, 1)).days) // width))
            for d in days
        ]
    if mode == "target_year":
        return [d[:4] for d in days]
    if mode == "decision_year":
        return [d[:4] for d in days]
    return [j // width for j in range(len(days))]


def weights(m, seed):
    return np.random.Generator(np.random.PCG64(seed)).multinomial(m, [1 / m] * m, size=B)


def block_plan(days, width, seed):
    keys = labels_for(days, width)
    unique = sorted(set(keys))
    idx = [keys.index(k) for k in unique]
    need(keys == sorted(keys) and idx[0] == 0, "Block order")
    return idx, weights(len(idx), seed)


def resample(a, plan):
    idx, w = plan
    b = np.add.reduceat(a, idx, axis=0)
    if np.issubdtype(b.dtype, np.integer):
        need(
            int(np.abs(a).max()) * len(a) * len(idx) < 2**63
            or int(np.abs(b).max()) * len(idx) < 2**63,
            "Bounds",
        )
    return w @ b


def simultaneous(out, name, width, keys, observed, draws):
    draw = np.array(draws, float).T
    point = np.asarray(observed, float)
    need(
        draw.shape == (B, len(keys)) and np.isfinite(draw).all() and np.isfinite(point).all(),
        "Finite draws",
    )
    # No artificial interval for constant positions (including exact ties).
    sd = draw.std(axis=0, ddof=1)
    active = np.ptp(draw, axis=0) > 1e-13
    need(active.any() and min(sd[active]) > 0, "Degenerate family")
    z = np.max(np.abs((draw[:, active] - point[active]) / sd[active]), axis=1)
    q = float(np.quantile(z, 0.95, method="higher"))
    rows = []
    for tag, p, s, ok in zip(keys, point, sd, active, strict=True):
        rows.append(
            dict(
                **tag,
                width=width,
                tests=len(keys),
                active=int(active.sum()),
                estimate=money(p),
                sd=money(s) if ok else "",
                critical=money(q),
                lower=money(p - q * s) if ok else "",
                upper=money(p + q * s) if ok else "",
            )
        )
    write(out / (name + str(width) + ".csv"), rows)
    return rows
