"""Read sealed forecast options and replay a single common outage with independent event accounting."""

import csv
from functools import lru_cache
from math import lcm
from types import SimpleNamespace

from common import HERE, MODELS, VALID, load, need, np, sha

SCALE = 10**10


def integer_loss(d, v, y):
    return np.rint(SCALE * (v - y) ** 2).astype(np.int64)


def runs(d, mask):
    return sum(i - 1 not in mask or bool(d.cuts[i]) for i in mask)


def weights(d, keep=None):
    if keep is None:
        keep = np.ones(len(d.lead), bool)
    a, b = (np.count_nonzero(keep & (d.lead == h)) for h in (24, 48))
    need(a + b > 0, "empty")
    mult = lcm(a or 1, b or 1)
    w = np.where(d.lead == 24, mult // (a or 1), mult // (b or 1)) * keep
    den = int(w.sum()) * SCALE // 1000
    need(den * 1000 < 2**62, "loss scale")
    return w.astype(np.int64), den


def utc_values(x, unit):
    need(np.all(np.char.endswith(x, "Z")), "UTC suffix")
    return np.char.rstrip(x, "Z").astype("datetime64[" + unit + "]")


def panel(bank, name):
    file = bank / (name + ".npz")
    need(sha(file) == load(bank / "pins.json")[file.name], "forecast file")
    with np.load(file, allow_pickle=False) as f:
        d = SimpleNamespace(**dict(f))
    d.name = name
    d.models = list(map(str, d.models))
    d.m = len(d.models)
    d.n = len(d.files)
    d.cap = d.n // 20
    d.legacy = name.startswith("legacy")
    d.cuts = np.r_[0, np.diff(utc_values(d.slots, "m").astype("int64")) != 720].astype(np.int64)
    need(
        len(set(d.files)) == len(set(d.slots)) == d.n and sorted(d.slots) == list(d.slots),
        "file schedule",
    )
    need(
        np.all(np.isfinite(d.p) & (d.p >= 0) & (d.p <= 1)) and d.p.shape == (len(d.lead), 5, d.m),
        "probabilities",
    )
    need(
        np.all(
            utc_values(d.target, "h") - utc_values(d.issue, "h") == d.lead.astype("timedelta64[h]")
        ),
        "time to target",
    )
    need(
        np.all((d.ids >= -1) & (d.ids < d.n))
        and np.all((np.diff(d.ids, axis=1) < 0) | (d.ids[:, 1:] == -1)),
        "chain order",
    )
    need(np.all((d.ids < 0) | (d.slots[d.ids] <= d.issue[:, None])), "future slot")
    need(
        np.all(
            np.where(
                np.column_stack([d.ids < 0, np.ones(len(d.ids), bool)])[:, :, None],
                np.abs(d.p - d.p[:, -1:, -1:]) <= 1.0e-14,
                True,
            )
        ),
        "common terminal",
    )
    d.length = (d.ids >= 0).sum(1)
    d.t = np.count_nonzero(d.lead == 24)
    d.w, d.den = weights(d)
    if not d.legacy:
        need(
            d.models == MODELS and np.all(d.lead[: d.t] == 24) and np.all(d.lead[d.t :] == 48),
            "matched grid",
        )
        need(
            np.array_equal(d.target[: d.t], d.target[d.t :])
            and np.all(np.diff(utc_values(d.target[: d.t], "h").astype(int)) == 3),
            "target pairing",
        )
    return d


@lru_cache(None)
def truth():
    import gzip

    data = HERE / "data/targets.csv.gz"
    if not data.is_file():
        return {}
    with gzip.open(data, "rt", encoding="utf8", newline="") as f:
        return {r["target_utc"]: int(r["kp_thirds"]) for r in csv.DictReader(f, strict=True)}


def outcomes(d):
    known = truth()
    if known:
        d.kp = np.array([known[t] for t in d.target])
    else:
        from inputs import evaluation_labels

        d.kp = evaluation_labels(d.target)
    d.y = (d.kp >= 15).astype(int)
    need(np.all((0 <= d.kp) & (d.kp <= 27)), "truth")
    return d


def position(d, mask):
    mask = list(mask)
    need(
        len(set(mask)) == len(mask)
        and all(type(i) in (int, np.int32, np.int64) and 0 <= i < d.n for i in mask),
        "invalid mask",
    )
    lost = np.zeros(d.n + 1, bool)
    lost[mask] = True
    return np.argmin(np.column_stack([lost[d.ids], np.zeros(len(d.ids), bool)]), axis=1)


def scores(d, mask, keep=None):
    v = d.p[np.arange(len(d.ids)), position(d, mask)]
    a = integer_loss(d, v, d.y[:, None])
    w, den = weights(d, keep)
    return (a * w[:, None]).sum(0), den, v


def cutoff(d, rate=5, *, refresh=False):
    # Strict threshold q. Up to floor(n*rate/100) negatives are above q.
    need(d.name in VALID.values() or (refresh and d.name == "fixed-year25"), "validation only")
    out = []
    for h in (24, 48):
        neg = d.p[(d.y == 0) & (d.lead == h), 0]
        k = len(neg) * rate // 100
        need(0 <= k < len(neg), "negative budget")
        q = np.sort(neg, axis=0)[len(neg) - 1 - k]
        need(np.all((neg > q).sum(0) <= k), "alert threshold")
        out.append(q.tolist())
    return np.array(out)


def episodes(y, join=0):
    # Group only genuinely positive bins. Require both event boundaries.
    pos = np.flatnonzero(y)
    if not len(pos):
        return []
    return [
        x
        for x in np.split(pos, np.flatnonzero(np.diff(pos) > join + 1) + 1)
        if x[0] > join and x[-1] < len(y) - 1 - join
    ]


def alert_fields(d, v, q, advance=12, join=0, keep=None, combined=False, *, index=None, min_peak=0):
    """Keep the two lead-specific decisions distinct. Earliest issue for any matching positive bin."""
    need(not d.legacy, "no legacy threshold")
    y = d.y[: d.t].astype(bool)
    active = np.ones(d.t, bool) if keep is None else keep[: d.t]
    good = [
        g
        for g in episodes(y, join)
        if active[g[0] - join - 1 : g[-1] + join + 2].all()
        and (not min_peak or d.kp[g].max() >= min_peak)
    ]
    z = v.reshape(2, d.t, d.m) > np.asarray(q)[:, None, :]
    if hasattr(d, "flags"):
        need(index is not None, "branch-specific thresholds require the selected file positions")
        rows = np.arange(len(d.ids))
        need(np.array_equal(v, d.p[rows, index]), "threshold / probability mismatch")
        z = d.flags[rows, index].reshape(2, d.t, d.m)
    false = z & (~y & active)[None, :, None]
    if combined:
        false = false.any(0, keepdims=True)
    starts = false.copy()
    starts[:, 1:] &= ~false[:, :-1]
    hours = 3 * false.sum(1)
    first = np.full((2, len(good), d.m), -10000, dtype=int)
    for j, g in enumerate(good):
        lead = np.array([24, 48])[:, None, None] - 3 * (g - g[0])[None, :, None]
        first[:, j] = np.max(np.where(z[:, g, :], lead, -10000), axis=1)
    if combined:
        first = first.max(0, keepdims=True)
    hit = first >= advance
    misses = (~hit).sum(1)
    alarms = starts.sum(1)
    return SimpleNamespace(
        hit=hit,
        first=first,
        n=len(good),
        events=good,
        z=z,
        starts=starts,
        false=false,
        miss=misses,
        alarms=alarms,
        hours=hours,
        cost=3 * misses + alarms,
    )


def components(d, mask, q=None):
    b, den, v = scores(d, mask)
    if q is None:
        return b[None, :]
    a = alert_fields(d, v, q)
    return np.stack([b, a.miss.sum(0), a.alarms.sum(0), a.hours.sum(0) // 3])


def services(metrics):
    if len(metrics) == 1:
        return {"brier": metrics[0]}
    b, m, f, h = metrics
    return dict(
        brier=b,
        cost3=3 * m + f,
        cost1=m + f,
        cost10=10 * m + f,
        duration=24 * m + h,
        miss=m,
        false=f,
        bins=h,
    )
