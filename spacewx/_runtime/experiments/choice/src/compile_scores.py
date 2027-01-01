"""Local functions on file masks. Each term contributes only if all its files are absent."""

from collections import defaultdict
from functools import lru_cache
from types import SimpleNamespace

from common import need, np
from metrics import episodes, integer_loss, weights


@lru_cache(64)
def bits(n):
    return (np.arange(2**n)[:, None] >> np.arange(n)) & 1


def terms(d, q=None, keep=None, advance=12, join=0, combined=False, min_peak=0):
    k = 1 if q is None else 4
    ledger = defaultdict(lambda: np.zeros((k, d.m), dtype=np.int64))
    w, den = weights(d, keep)
    loss = integer_loss(d, d.p, d.y[:, None, None]) * w[:, None, None]
    ids = [tuple(map(int, r[:n])) for r, n in zip(d.ids, d.length)]
    ledger[()][0] = loss[:, 0].sum(0)
    for i, r in enumerate(ids):
        for j in range(len(r)):
            # telescope along the fallback chain
            ledger[r[: j + 1][::-1]][0] += loss[i, j + 1] - loss[i, j]
    if q is None:
        return dict(ledger), den
    need(not d.legacy, "event panel")
    active = np.ones(d.t, bool) if keep is None else keep[: d.t]
    need(keep is None or np.array_equal(active, keep[d.t :]), "paired deletion")
    alert = d.flags if hasattr(d, "flags") else d.p > np.repeat(q, d.t, axis=0)[:, None, :]

    def add(metric, rows, rule):
        variables = sorted(set().union(*(ids[i] for i in rows)))
        n = len(variables)
        need(n <= 12, "local width")
        states = bits(n)
        flags = []
        for i in rows:
            v = alert[i]
            rank = np.zeros(len(states), dtype=int)
            # first survivor or terminal
            for j in range(len(ids[i]) - 1, -1, -1):
                rank = np.where(states[:, variables.index(ids[i][j])], rank + 1, 0)
            flags.append(v[rank])
        c = rule(flags).astype("int64")
        # Boolean Mobius transform
        for b in range(n):
            u = c.reshape(-1, 2, 1 << b, d.m)
            u[:, 1] -= u[:, 0]
        for j in np.flatnonzero(np.any(c != 0, axis=1)):
            ledger[tuple(v for r, v in enumerate(variables) if j >> r & 1)][metric] += c[j]

    # A miss is the absence of *any* timely hit within the event.
    groups = [[(0, 24), (d.t, 48)]] if combined else [[(0, 24)], [(d.t, 48)]]
    for group in groups:
        y = d.y[: d.t].astype(bool)
        for g in episodes(y, join):
            if min_peak and d.kp[g].max() < min_peak:
                continue
            if not active[g[0] - join - 1 : g[-1] + join + 2].all():
                continue
            idx = [
                start + i for start, lead in group for i in g if lead - 3 * (i - g[0]) >= advance
            ]
            if idx:
                add(1, idx, lambda a: ~np.logical_or.reduce(a))
            else:
                ledger[()][1] += 1
        for j in np.flatnonzero((~y) & active):
            now = [j + start for start, _ in group]
            if not np.any(alert[now]):
                continue
            add(3, now, lambda a: np.logical_or.reduce(a))
            prev = [i - 1 for i in now]
            if j and active[j - 1] and not y[j - 1] and np.any(alert[prev]):
                add(
                    2,
                    now + prev,
                    lambda a: (
                        np.logical_or.reduce(a[: len(now)]) & ~np.logical_or.reduce(a[len(now) :])
                    ),
                )
            else:
                add(2, now, lambda a: np.logical_or.reduce(a))
    return dict(ledger), den


def increments(ledger, n):
    # At the rightmost lost file, index the preceding W deletion bits, newest first.
    width = max([0] + [t[-1] - t[0] for t, v in ledger.items() if t and np.any(v)])
    need(width <= 12, "suffix limit")
    table = np.zeros((n, 1 << width, *ledger[()].shape), np.int64)
    for t, v in ledger.items():
        if not t or not np.any(v):
            continue
        mask = sum(1 << (t[-1] - i - 1) for i in t[:-1])
        table[t[-1], mask] += v
    for i in range(width):
        z = table.reshape(n, -1, 2, 1 << i, *ledger[()].shape)
        z[:, :, 1] += z[:, :, 0]
    bound = np.abs(ledger[()]) + np.max(np.abs(table), axis=1).sum(0)
    need(np.max(bound) < 2**60, "integer range")
    return table


def replay(ledger, mask):
    lost = set(mask)
    return sum(v for k, v in ledger.items() if lost.issuperset(k))


def compiled(d, q=None, keep=None, advance=12, join=0, combined=False, min_peak=0):
    a, den = terms(d, q, keep, advance, join, combined, min_peak)
    mat = increments(a, d.n)
    return SimpleNamespace(base=a[()], inc=mat, terms=a, den=den, cuts=d.cuts)


def store(c, d, path, columns=None):
    pick = list(range(d.m)) if columns is None else columns
    with path.open("xb") as f:
        head = np.array([d.n, d.cap, c.inc.shape[1], len(pick), len(c.base), c.den])
        for z in (head, c.cuts, c.base[:, pick], c.inc[:, :, :, pick]):
            np.asarray(z, dtype="<i8").tofile(f)
