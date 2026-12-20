"""Exact shared-file replay for a pair of frozen Table 5 services."""

from collections import defaultdict

import numpy as np
from wx_metrics import detect, require


def outcome(p, flags, lost=()):
    """Select the newest surviving option. The last column always holds the fallback."""
    allowed = (p.ids >= 0) & ~np.isin(p.ids, list(lost))
    col = np.where(allowed.any(1), allowed.argmax(1), p.ids.shape[1])
    return detect(p.t, p.y, flags[np.arange(len(col)), col].reshape(2, -1))


def margins(left, right):
    h = int(right.hit.sum() - left.hit.sum())
    f = int(right.false.sum() - left.false.sum())
    return h, 48 * h - f


def units(p, left, right):
    """Compile the change in each local OR under all relevant file masks."""
    n = len(p.t)
    pos = np.flatnonzero(p.y)
    events = np.split(pos, np.flatnonzero(np.diff(pos) > 1) + 1)
    for event in events:
        if len(event) and event[0] > 0 and event[-1] < n - 1:
            yield True, np.r_[event[:5], n + event[:13]]
    for i in np.flatnonzero(p.y == 0):
        yield False, [i, i + n]


def compile_changes(p, left, right):
    # An option equal to its successor in both services may still shield
    # a later option. Only a constant suffix can be discarded.
    changes = []
    seq = np.stack([left, right], axis=2)
    refs = []
    for row, ids in zip(seq, p.ids):
        m = int((ids >= 0).sum())
        while m and np.array_equal(row[m - 1], row[-1]):
            m -= 1
        refs.append(list(map(int, ids[:m])))
    for hit, group in units(p, left, right):
        if not any(refs[i] for i in group):
            continue
        ids = sorted({j for i in group for j in refs[i]})
        require(len(ids) <= 12, "Unexpected event span")
        patterns = np.arange(1 << len(ids))
        triggered = np.zeros((len(patterns), 2), bool)
        for i in group:
            col = np.full(len(patterns), p.ids.shape[1])
            for k in reversed(range(len(refs[i]))):
                col[patterns & (1 << ids.index(refs[i][k])) == 0] = k
            triggered |= seq[i, col]
        diff = triggered[:, 1].astype(int) - triggered[:, 0].astype(int)
        diff -= diff[0].item()
        if np.any(diff):
            changes.append((hit, ids, diff))
    return changes


def extrema(p, changes, runs, metric):
    """Optimize two signs together. Trace the actual missing files in each case."""
    n = len(p.files)
    cap = n // 20
    terms = defaultdict(list)
    widths = [1] * (n + 1)
    for hit, ids, table in changes:
        if not hit and metric == "H":
            continue
        terms[ids[-1]].append((ids, table * (1 if metric == "H" else 48 if hit else -3)))
        for i in range(ids[0] + 1, ids[-1] + 1):
            widths[i] = max(widths[i], i - ids[0])
    require(max(widths) <= 10, "Unsupported dependency width")
    # With no limit we keep only the file budget and suffix.
    signs = np.array([1, -1])
    future = np.zeros((2, runs + 1, cap + 1, 2), dtype=np.int32)
    policy = []
    for i in reversed(range(n)):
        size = 1 << widths[i]
        value = np.empty((size, runs + 1, cap + 1, 2), dtype=np.int32)
        take = np.zeros_like(value, dtype=bool)
        for mask in range(size):
            a = (2 * mask) % len(future)
            fee = int(bool(runs) and (i in p.gaps or mask % 2 == 0))
            fixed = missing = 0
            for ids, delta in terms[i]:
                key = sum(((mask >> (i - j - 1)) & 1) << b for b, j in enumerate(ids[:-1]))
                fixed += delta[key]
                missing += delta[key + len(delta) // 2]
            value[mask] = future[a] + fixed * signs
            alt = future[a + 1, : runs + 1 - fee, :-1] + missing * signs
            current = value[mask, fee:, 1:]
            take[mask, fee:, 1:] = alt < current
            np.minimum(alt, current, out=current)
        policy.append(take)
        future = value
    for side, sign in enumerate(signs):
        lost = []
        mask, r = 0, runs
        for i, take in enumerate(reversed(policy)):
            mask %= len(take)
            bit = int(take[mask, r, cap - len(lost), side])
            if bit:
                r -= int(bool(runs) and (i in p.gaps or mask % 2 == 0))
                lost.append(i)
            mask = 2 * mask + bit
        yield ("min", "max")[side], int(sign * future[0, runs, cap, side]), lost


def verify_pair(p, left, right, budgets):
    changes = compile_changes(p, left, right)
    intact = margins(outcome(p, left), outcome(p, right))
    for runs in budgets:
        for j, metric in enumerate(["H", "U48"]):
            for side, diff, lost in extrema(p, changes, runs, metric):
                count = sum(i in p.gaps or i - 1 not in lost for i in lost)
                require(
                    (not runs or count <= runs) and len(lost) <= len(p.files) // 20,
                    "Invalid file list",
                )
                a, b = outcome(p, left, lost), outcome(p, right, lost)
                values = margins(a, b)
                require(values[j] == intact[j] + diff, "Endpoint replay mismatch")
                yield {
                    "year": p.year,
                    "runs": runs or "free",
                    "metric": metric,
                    "side": side,
                    "intact": intact[j],
                    "endpoint": values[j],
                    "n_lost": len(lost),
                    "n_runs": count,
                    "delta_H": values[0],
                    "delta_U48": values[1],
                    "left_H": int(a.hit.sum()),
                    "right_H": int(b.hit.sum()),
                    "left_F": int(a.false.sum()),
                    "right_F": int(b.false.sum()),
                    "files": " ".join(p.files[i] for i in lost),
                }
