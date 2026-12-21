"""Exact Kp path constraints for a hypothetical aggregate forecast.

For a published daily forecast A that is assumed to obey half-up rounding,
enumerate reachable sums by dynamic programming. No target values are used
to define this set. A target is required only for bounding the loss.
"""

from functools import lru_cache
from argparse import ArgumentParser
import json
import numpy as np

AP = np.array(
    [
        0,
        2,
        3,
        4,
        5,
        6,
        7,
        9,
        12,
        15,
        18,
        22,
        27,
        32,
        39,
        48,
        56,
        67,
        80,
        94,
        111,
        132,
        154,
        179,
        207,
        236,
        300,
        400,
    ]
)
K = np.arange(28)
ALARMS = (K >= 15).astype(int)


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def allowed(a):
    need(type(a) is int and 0 <= a <= 400, "Ap must be an integer in [0,400]")
    return max(0, 8 * a - 4), min(3200, 8 * a + 3)


@lru_cache(maxsize=8)
def counts(length):
    # 28**8 fits in a signed 64-bit integer.
    need(type(length) is int and 0 <= length <= 8, "Length")
    v = np.array([1], dtype="int64")
    for step in range(length):
        z = np.zeros(len(v) + 400, dtype="int64")
        for h in AP:
            z[h : h + len(v)] += v
        v = z
    need(v.sum() == 28**length, "State count")
    v.setflags(write=False)
    return v


def extrema(cost, lo, hi):
    """Integer additive costs [batch, bins, 28], with a lower and upper sum per item.

    Returns minimum, maximum and one path attaining each optimum. Values in
    the returned paths are Kp thirds. Batches must be fully feasible.
    """
    cost = np.asarray(cost)
    need(cost.ndim == 3 and cost.dtype.kind in "iu" and cost.shape[2] == 28, "Integer cost grid")
    n, length, _ = cost.shape
    need(0 < n and 0 < length <= 8 and cost.min() >= -1000 and cost.max() <= 1000, "Cost range")
    lo, hi = np.asarray(lo), np.asarray(hi)
    need(lo.dtype.kind in "iu" and hi.dtype.kind in "iu" and lo.shape == hi.shape == (n,), "Bounds")
    need(np.all((lo >= 0) & (lo <= hi) & (hi <= 400 * length)), "Sum range")
    lo, hi = lo.astype(int), hi.astype(int)
    cap = int(hi.max()) + 1
    # A lower-envelope pass for both signs. Unreachable costs exceed 8,000
    # even after all eight steps, and the sentinel cannot overflow int16.
    terms = cost.astype(np.int16)
    terms = np.concatenate([terms, -terms])
    prev = np.zeros((2 * n, 1), dtype=np.int16)
    trace = []
    for j in range(length):
        size = min(400 * (j + 1) + 1, cap)
        cur = np.full((2 * n, size), 24000, dtype=np.int16)
        parent = np.full(cur.shape, 255, dtype=np.uint8)
        for k, s in enumerate(AP):
            if s >= size:
                break
            width = min(prev.shape[1], size - s)
            candidate = prev[:, :width] + terms[:, j, k, None]
            old = cur[:, s : s + width]
            win = candidate < old
            np.copyto(old, candidate, where=win)
            np.copyto(parent[:, s : s + width], np.uint8(k), where=win)
        prev = cur
        trace.append(parent)
    pos = np.arange(cap)
    valid = (lo[:, None] <= pos) & (pos <= hi[:, None])
    costs = np.where(np.tile(valid, (2, 1)), prev, np.int16(24000))
    idx = np.arange(2 * n)
    res = costs.argmin(axis=1)
    opt = costs[idx, res]
    need(np.all(opt <= 8000), "Infeasible daily constraint")
    witness = np.empty((2 * n, length), dtype=int)
    total = res.copy()
    for j in reversed(range(length)):
        witness[:, j] = trace[j][idx, res]
        res = res - AP[witness[:, j]]
    need(not res.any() and np.array_equal(total, AP[witness].sum(1)), "Sum witness")
    need(
        np.array_equal(opt, terms[idx[:, None], np.arange(length), witness].sum(1)), "Cost witness"
    )
    return opt[:n], -opt[n:], witness[:n], witness[n:]


def path(x):
    return " ".join(map(str, x))


@lru_cache(maxsize=401)
def geometry(a):
    lo, hi = allowed(a)
    c = int(counts(8)[lo : hi + 1].sum())
    if not c:
        raise ValueError(f"No Kp path is consistent with Ap {a}")
    seven = np.pad(counts(7), (400, 400))
    projected = np.array([seven[400 + lo - s : 401 + hi - s].any() for s in AP])
    alarm = extrema(np.broadcast_to(ALARMS, (1, 8, 28)), [lo], [hi])
    return dict(
        paths=c,
        levels=int(projected.sum()),
        alarm_lo=int(alarm[0][0]),
        alarm_hi=int(alarm[1][0]),
        low_alarm_path=path(alarm[2][0]),
        high_alarm_path=path(alarm[3][0]),
    ), projected


def analyze(pairs):
    """One result per (integer Ap forecast, eight observed Kp thirds) pair."""
    order = sorted(range(len(pairs)), key=lambda i: pairs[i][0])
    out = [None] * len(order)
    for start in range(0, len(order), 128):
        ids = order[start : start + 128]
        daily = [pairs[i][0] for i in ids]
        y = np.asarray([pairs[i][1] for i in ids])
        need(
            y.shape == (len(ids), 8) and y.dtype.kind in "iu" and y.min() >= 0 and y.max() <= 27,
            "Target must be eight integer Kp thirds",
        )
        limits = [allowed(a) for a in daily]
        interval = np.asarray(limits, dtype=int)
        cost = np.abs(y.astype(int)[:, :, None] - K)
        low, high, first, last = extrema(cost, interval[:, 0], interval[:, 1])
        for j, i in enumerate(ids):
            desc, projection = geometry(daily[j])
            box = cost[j][:, projection]
            out[i] = dict(
                **desc,
                unconstrained_hi=int(cost[j].max(1).sum()),
                box_lo=int(box.min(1).sum()),
                box_hi=int(box.max(1).sum()),
                lo=int(low[j]),
                hi=int(high[j]),
                low_path=path(first[j]),
                high_path=path(last[j]),
            )
    return out


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--ap", type=int, required=True, help="Daily Ap forecast")
    p.add_argument(
        "--truth",
        type=int,
        nargs=8,
        required=True,
        metavar="K",
        help="Eight verifying Kp thirds (0 through 27)",
    )
    a = p.parse_args()
    result = analyze([(a.ap, a.truth)])[0]
    print(
        json.dumps(
            dict(
                ap=a.ap,
                target_thirds=a.truth,
                mae=[result["lo"] / 24, result["hi"] / 24],
                units="Integer Kp thirds. Divide loss sums by 24 for MAE.",
                **result,
            ),
            indent=2,
        )
    )
