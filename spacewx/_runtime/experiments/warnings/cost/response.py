"""Exact alarm response by file budget, with an independent replay of each witness."""

from collections import Counter
from functools import lru_cache
from robust import np, need
from comparison import episodes, Problem, Study, position
from dp_adapter import bounds, negative
from calendar_test import contrast
from compile_scores import bits


def indices(ids):
    return " ".join(map(str, ids))


def total(cal, parts):
    c = Counter()
    gain = 0
    for p in parts:
        need(p.reports == cal.files, "calendar")
        c.update(p.terms)
        gain += p.gain
    return Problem(cal.files, gain, dict(c))


def curve(cal, p, high=False, runs=2, caps=None):
    """At most k, including intact. Returned IDs always belong to this calendar."""
    caps = list(range(cal.cap + 1)) if caps is None else list(caps)
    rows = bounds(negative(p) if high else p, caps, limits=[runs], cuts=cal.cuts)
    result = {}
    for k in caps:
        v, mask = rows[k, runs]
        ids = tuple(sorted(map(int, mask)))
        value = int(-v if high else v)
        need(
            len(ids) <= k
            and sum(i - 1 not in ids or i in cal.cuts for i in ids) <= runs
            and p.value(ids) == value,
            "endpoint",
        )
        result[k] = (value, ids)
    return result


def event_terms(d, cal, alarm, group, first):
    """Find all timely alarm paths for a positive event and compile each service."""
    use = []
    for h, off in [(24, 0), (48, d.t)]:
        use.extend(
            off + i for i in group if (not first or i == group[0]) and h - 3 * (i - group[0]) >= 12
        )
    files = sorted(int(i) for i in set(d.ids[use].flat) if i >= 0)
    need(len(files) <= 12, "event scope")
    masks = bits(len(files))
    values = np.zeros((len(masks), d.m), dtype="int64")
    for i in use:
        rank = np.zeros(len(masks), int)
        for f in reversed(d.ids[i, : d.length[i]]):
            rank = np.where(masks[:, files.index(f)], rank + 1, 0)
        values |= alarm[i, rank]
    for j in range(len(files)):
        z = values.reshape(-1, 2, 1 << j, d.m)
        z[:, 1] -= z[:, 0]
    cs = [{} for _ in d.models]
    for i, m in zip(*np.nonzero(values[1:])):
        key = tuple(f for bit, f in enumerate(files) if (i + 1) >> bit & 1)
        cs[m][key] = -int(values[i + 1, m])
    return {n: Problem(cal.files, int(values[0, j]), cs[j]) for j, n in enumerate(d.models)}


class Events:
    def __init__(self, st, join=0, first=False):
        self.st = st
        self.cal = st.calendar
        self.tag = ("quiet24" if join else "continuous") + ("-first" if first else "-any")
        d = st.d
        self.groups = episodes(d.y[: d.t], join)
        self.names = [str(d.target[g[0]]) for g in self.groups]
        self.peak = np.array([d.kp[g].max() for g in self.groups])
        self.alert = d.p > np.repeat(st.q, d.t, axis=0)[:, None, :]
        self.terms = [event_terms(d, self.cal, self.alert, g, first) for g in self.groups]
        self.obj = {}
        self.bands = dict(
            all=self.peak >= 15,
            low=self.peak < 18,
            middle=(self.peak >= 18) & (self.peak < 21),
            strong=self.peak >= 21,
        )
        for n in d.models:
            f = {
                k: total(self.cal, [self.terms[j][n] for j in np.flatnonzero(take)])
                for k, take in self.bands.items()
            }
            f["credit"] = total(self.cal, [f["all"], f["strong"]])
            f["false"] = st.obj[n]["false"]
            if not join and not first:
                need(f["all"] == st.obj[n]["hits"], "mismatched event expansion")
            self.obj[n] = f
        self.idx = np.concatenate([g[:1] if first else g for g in self.groups])
        self.starts = np.array([g[0] for g in self.groups])
        self.reduce = np.flatnonzero(np.isin(self.idx, self.starts))
        self.delta = 3 * (
            self.idx - np.repeat(self.starts, np.diff(np.r_[self.reduce, len(self.idx)]))
        )
        self.replay = lru_cache(512)(self.direct)

    def direct(self, ids):
        d = self.st.d
        rank = position(d, ids)
        flags = self.alert[np.arange(len(rank)), rank].reshape(2, d.t, d.m)
        hours = 3 * (flags.any(0) & (d.y[: d.t, None] == 0)).sum(0)
        leads = np.where(
            flags[:, self.idx, :],
            np.array([24, 48])[:, None, None] - self.delta[None, :, None],
            -1000,
        ).max(0)
        notice = np.maximum.reduceat(leads, self.reduce, axis=0)
        out = {}
        for m, n in enumerate(d.models):
            hit = notice[:, m] >= 12
            row = {k: int((hit & take).sum()) for k, take in self.bands.items()}
            row.update(
                credit=row["all"] + row["strong"],
                false=int(hours[m]),
                leads={self.names[j]: int(notice[j, m]) for j in np.flatnonzero(hit)},
            )
            out[n] = row
        return out

    def summary(self, n, ids):
        x = self.replay(ids)[n]
        ref = self.replay(())[n]["leads"]
        cur = x["leads"]
        return dict(
            hits=x["all"],
            strong=x["strong"],
            false_h=x["false"],
            lost=len(ref.keys() - cur.keys()),
            added=len(cur.keys() - ref.keys()),
            shorter=sum(cur[t] < ref[t] for t in ref.keys() & cur.keys()),
            lost_notice_h=sum(ref[t] for t in ref.keys() - cur.keys()),
            shorter_h=sum(max(0, ref[t] - cur[t]) for t in ref.keys() & cur.keys()),
        )


def model_rows(ev, n, rate, runs, caps):
    obj = ev.obj[n]
    bad = curve(ev.cal, obj["false"], True, runs, caps)
    for k, (v, ids) in curve(ev.cal, obj["all"], False, runs, caps).items():
        top, other = bad[k]
        s = ev.summary(n, ids)
        need(s["hits"] == v and ev.replay(other)[n]["false"] == top, "curve replay")
        yield dict(
            panel=ev.st.d.name,
            model=n,
            rate=rate,
            runs=runs,
            rule=ev.tag,
            cap=k,
            events=len(ev.groups),
            **s,
            max_false_h=top,
            ids=indices(ids),
            false_ids=indices(other),
        )


def paired_rows(ev, left, right, runs, caps):
    for key in ["all", "strong", "false"]:
        obj = contrast(ev.obj[left][key], ev.obj[right][key])
        for high in (False, True):
            for k, (v, ids) in curve(ev.cal, obj, high, runs, caps).items():
                a, b = [ev.replay(ids)[m] for m in (left, right)]
                need(a[key] - b[key] == v, "paired replay")
                yield dict(
                    panel=ev.st.d.name,
                    rule=ev.tag,
                    cap=k,
                    first=left,
                    second=right,
                    objective=key,
                    side="max" if high else "min",
                    delta=v,
                    hits_a=a["all"],
                    hits_b=b["all"],
                    strong_a=a["strong"],
                    strong_b=b["strong"],
                    hours_a=a["false"],
                    hours_b=b["false"],
                    ids=indices(ids),
                )


def severity(ev, names, table, plays):
    """Each service can be the source of a list. Replay all services on every list."""
    for m in names:
        for key in ["low", "middle", "strong", "credit"]:
            p = ev.obj[m][key]
            path = curve(ev.cal, p)
            v = path[ev.cal.cap][0]
            k, ids = next((i, ids) for i, (r, ids) in path.items() if r == v)
            need(ev.replay(ids)[m][key] == v, "severity replay")
            common = dict(panel=ev.st.d.name, rule=ev.tag, source=m, objective=key)
            count = (
                sum(ev.bands[key]) if key != "credit" else len(ev.groups) + sum(ev.bands["strong"])
            )
            table.append(
                dict(
                    **common,
                    denominator=int(count),
                    intact=p.gain,
                    minimum=v,
                    first_cap=k,
                    ids=indices(ids),
                    **ev.summary(m, ids),
                )
            )
            for other in names:
                z = ev.replay(ids)[other]
                ref = ev.replay(())[other]["leads"]
                fmt = lambda h: " ".join(f"{t}/{h[t]}" for t in sorted(h))
                plays.append(
                    dict(
                        **common,
                        model=other,
                        ids=indices(ids),
                        **ev.summary(other, ids),
                        intact=fmt(ref),
                        surviving=fmt(z["leads"]),
                    )
                )
