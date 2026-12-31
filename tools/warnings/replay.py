"""Keep a single chronological file index shared across services and test windows."""

from datetime import datetime
import numpy as np
from services import STORM, FLARE, check, events, save


class Storm:
    def __init__(self, p, index, budget=127):
        # Only calls that change with the loss of a file need repeated evaluation.
        bits = p.bits[budget]
        valid = np.c_[p.ids >= 0, np.ones(2 * p.n, bool)].reshape(2, p.n, 5)
        varies = ((bits != bits[:, :, :1]) & valid[..., None]).any((0, 2, 3))
        keep = varies | (p.label > 0)
        self.fee = 3 * bits[:, ~keep, 0].any(0).sum(0)
        self.quiet = p.label[keep] == 0
        self.pos = np.flatnonzero(~self.quiet)
        self.bits = bits[:, keep].reshape(-1, 5, 4)
        self.rows = np.arange(len(self.bits))
        self.ids = index(p).reshape(2, p.n, 4)[:, keep].reshape(-1, 4)
        self.group = {}
        for gap in (0, 24):
            starts, onset, age, strong = events(p, gap)
            self.group[gap] = starts, np.array([24, 48])[:, None] - age, strong, p.t[onset]

    def __call__(self, missing, switch=False):
        # The fifth entry is the registered fallback for a call without a report.
        ok = (self.ids >= 0) & ~missing[:, self.ids]
        pos = np.where(ok.any(2), ok.argmax(2), 4)
        active = self.bits[self.rows, pos].reshape(len(missing), 2, -1, 4)
        fee = self.fee + 3 * active[:, :, self.quiet].any(1).sum(1)
        a = active[:, :, self.pos]
        if switch:
            score = []
            for g in (0, 24):
                start, lead, strong, _ = self.group[g]
                anyhit = np.logical_or.reduceat(
                    (a & (lead >= 12)[None, :, :, None]).any(1), start, axis=1
                )
                first = a[:, :, start].any(1)
                delta = [h[:, :, 3].astype(int) - h[:, :, 1] for h in (anyhit, first)]
                for w in (1, 2):
                    score.append(
                        np.stack(
                            [
                                fee[:, 1] - fee[:, 3] + 48 * (d * (1 + (w - 1) * strong)).sum(1)
                                for d in delta
                            ],
                            axis=1,
                        )
                    )
            return np.stack(score, axis=1)
        start, lead, _, _ = self.group[0]
        h = np.maximum.reduceat((a * lead[None, :, :, None]).max(1), start, axis=1)
        return np.where(h >= 12, h, 0).astype("i1"), fee


class Flare:
    def __init__(self, p, index, cut):
        flags = p.prob > cut
        change = ((flags != flags[:, :, :1]) & np.isfinite(p.prob)).any((1, 2, 3))
        keep = change | (p.label > 0)
        self.fee = flags[~keep, :, 0].any(1).sum(0)
        self.ids = index(p)[keep]
        self.bits = flags[keep]
        self.hit = p.label[keep] > 0
        self.t = p.t[p.label > 0]

    def __call__(self, missing):
        # Losses select an option at each of the three successive updates.
        ix = missing[:, self.ids]
        code = ix[:, :, :, 0].astype("u1") + 2 * ix[:, :, :, 1] + 4 * ix[:, :, :, 2]
        alert = self.bits[np.arange(len(self.ids))[None, :, None], np.arange(3), code]
        fee = self.fee + alert[:, ~self.hit].any(2).sum(1)
        on = alert[:, self.hit]
        return np.where(on.any(2), 47.5 - 12 * on.argmax(2), 0), fee


class Replay:
    def __init__(self, storms, flares, quiet):
        self.windows = storms
        self.flares = flares
        self.slots = sorted({s for p in storms + flares for s in p.slots})
        self.hour = hours(self.slots)
        self.size = len(self.slots) + 1

        def index(p):
            # Unused slots point to a final never-missing sentinel.
            p.global_ids = np.searchsorted(self.slots, p.slots)
            return np.r_[p.global_ids, -1][p.ids]

        self.storms = [Storm(p, index) for p in storms]
        self.switch = [Storm(p, index, 90) for p in storms]
        check(quiet.shape, (279, 5), "quiet flare days")
        cut = np.sort(quiet, axis=0)[-14]
        self.fl = [Flare(q, index, cut) for q in flares]
        self.onset = np.concatenate([s.group[0][3] for s in self.storms])
        self.dates = np.concatenate([f.t for f in self.fl])
        self.archive = np.zeros(self.size, bool)
        ix = []
        for p, q in zip(storms, flares):
            self.archive[p.global_ids] = p.missing
            common = np.intersect1d(p.global_ids, np.concatenate([x.global_ids for x in flares]))
            ix.extend(
                [
                    row
                    for row in np.lib.stride_tricks.sliding_window_view(common, 3)
                    if self.hour[row[2]] - self.hour[row[0]] == 24
                ]
            )
        self.triples = np.array(ix)
        check(len(ix), 1187, "three-edition windows")

    def score(self, masks, both=True):
        out = []
        for obj in [self.storms, self.fl] if both else [self.storms]:
            h, f = zip(*(model(masks) for model in obj))
            out.extend((np.concatenate(h, axis=1), sum(f)))
        return tuple(out)

    def batch(self, masks, both=True):
        parts = [self.score(masks[i : i + 128], both) for i in range(0, len(masks), 128)]
        return tuple(np.concatenate(v) for v in zip(*parts))


def hours(slots):
    return (
        np.array(
            [datetime.strptime(str(x), "%Y%m%d%H%M") for x in slots], dtype="datetime64[m]"
        ).astype("i8")
        // 60
    )


def profile(h, f):
    hits = (h > 0).sum(1).reshape(-1, 3, h.shape[-1])
    cost = f.reshape(hits.shape)
    ok = np.ones(hits.shape, bool)
    for i in range(3):
        x, y = hits[:, i : i + 1], cost[:, i : i + 1]
        better = (hits >= x) & (cost <= y) & ((hits > x) | (cost < y))
        ok[:, i] = ~better.any(1)
    return ok, hits, cost


def conflict(a, b):
    return ~(a[:, :, :, None] & b[:, :, None, :]).any(1)


def assign(masks, triples):
    a = np.repeat(masks, 3, axis=0)
    a[np.arange(len(a))[:, None], triples.repeat(3, axis=0)] = ~np.tile(
        np.eye(3, dtype=bool), (len(masks), 1)
    )
    return a


def table10(out, replay):
    ix = replay.triples
    masks = assign(np.zeros((len(ix), replay.size), bool), ix)
    h, f, x, y = replay.batch(masks)
    a, sh, sf = profile(h, f)
    b, fh, ff = profile(x, y)
    bad = conflict(a, b)
    check(bad.any((1, 2)).sum(), 14, "windows with conflict")
    check(
        conflict(sh == sh.max(1, keepdims=True), fh == fh.max(1, keepdims=True))
        .any((1, 2))
        .sum(),
        1,
        "coverage only",
    )
    keys = np.array(replay.slots)[ix]
    rows = []
    for i, j, k in zip(*np.where(bad)):
        rows.append(dict(start=keys[i, 0], storm=STORM[j], flare=FLARE[k]))
    save(out, "conflicts", rows)
    options = []
    for i, key in enumerate(keys):
        for j, edition in enumerate(key):
            for names, ok, hits, fee in [(STORM, a, sh, sf), (FLARE, b, fh, ff)]:
                for m, label in enumerate(names):
                    options.append(
                        dict(
                            start=key[0],
                            keep=edition,
                            model=label,
                            hits=hits[i, j, m],
                            cost=fee[i, j, m],
                            nondominated=int(ok[i, j, m]),
                        )
                    )
    save(out, "options", options)
    i = list(keys[:, 0]).index("202511060030")
    z = slice(3 * i, 3 * i + 3)
    s = list(replay.onset.astype("U10")).index("2025-11-08")
    q = list(replay.dates.astype("U10")).index("2025-11-09")
    A = np.column_stack((h[z, s, 0], h[z, s, 2], x[z, q, 1]))
    check(A, [[45, 45, 0], [21, 0, 0], [21, 0, 23.5]], "Table 10A")
    save(
        out,
        "table10a",
        [dict(keep=k, bulletin_h=v[0], history_h=v[1], ridge_h=v[2]) for k, v in zip(keys[i], A)],
    )
    i = list(keys[:, 0]).index("202511070030")
    z = slice(3 * i, 3 * i + 3)
    check(h[z, :, 0], np.repeat(h[3 * i : 3 * i + 1, :, 0], 3, 0), "storm identities")
    check(sh[i, :, 0], [29] * 3, "storm coverage")
    B = np.stack([sf[i, :, 0], fh[i, :, 1], ff[i, :, 1], fh[i, :, 4], ff[i, :, 4]], axis=1)
    check(B, [[1071, 2, 11, 2, 12], [1071, 2, 10, 2, 12], [1074, 2, 10, 3, 12]], "Table 10B")
    check(
        x[z, list(replay.dates.astype("U10")).index("2025-11-10"), 4] > 0,
        [False, False, True],
        "extra flare day",
    )
    save(
        out,
        "table10b",
        [
            dict(
                keep=k,
                storm_false_h=v[0],
                ridge_hits=v[1],
                ridge_false_days=v[2],
                fusion_hits=v[3],
                fusion_false_days=v[4],
            )
            for k, v in zip(keys[i], B)
        ],
    )
    print(
        "Table 10   3,561 retained editions, 14 conflict windows, +1 flare day / +3 storm false hours",
        flush=True,
    )
