"""Build local score tables and independent forecast-level replay on five fixed calendars."""

from protocol import (
    ex,
    read,
    tasks,
    np,
    panels,
    comparison,
    rs,
    scoring,
    objective,
    ar,
    flare,
)
import json, hashlib, functools
from datetime import datetime, timedelta
import evaluate
from collections import defaultdict

unit = tasks.unit
B = 10**10
A = 10**7


def stamp(x):
    return datetime.fromisoformat(str(x).replace("Z", "+00:00"))


def neg_mse(p, y, s):
    return -np.rint(s * (p - y) ** 2).astype("i8")


def masks(keys):
    for z in range(1 << len(keys)):
        yield set(k for j, k in enumerate(keys) if z >> j & 1)


def zone(t, tag, core, units, calc, aux, obs, deadlines):
    t.code = tag
    t.core = core
    t.metrics = units
    t.calc = functools.lru_cache(1500)(calc)
    t.aux = aux
    t.obs = obs
    t.deadlines = deadlines
    assert len(set(t.files)) == t.n == len(deadlines)
    assert all(len(t.calc(())[tag]) == m for tag, (_, m, _) in units.items())
    return t


def kp():
    pk = read("peak.csv")
    hashes = {}
    for fname in ["sources.json", "data-2026/updates.json"]:
        hashes.update(json.loads((ex / "kp" / fname).read_bytes())["files"])
    assert all(hashes[r["file"]] == r["sha256"] for r in pk)
    peaks = {r["file"]: int(r["past24_peak_thirds"]) for r in pk}
    train = read("options/train_options.csv")
    query = read("options/query_options.csv")
    dgd = json.loads((ex / "kp/dgd_sources.json").read_bytes())
    assert (
        hashlib.sha256((ex / "kp/estimated.csv").read_bytes()).hexdigest()
        == dgd["estimated_sha256"]
    )
    hist = {
        stamp(r["target_utc"]): (
            stamp(dgd["files"][r["quarter"]]["modified"]),
            int(r["estimated_thirds"]),
        )
        for r in read(ex / "kp/estimated.csv")
    }

    def pair(r):
        return round(float(r["bulletin_kp"]) * 3), peaks[r["file_id"]]

    # A separate probability reference per lead and exact input level. Ten pseudo-calls at the training prevalence.
    counts = defaultdict(float)
    yes = defaultdict(float)
    for r in train:
        for key in [None, *enumerate(pair(r))]:
            k = int(r["lead_h"]), key
            counts[k] += float(r["sample_weight"])
            yes[k] += float(r["sample_weight"]) * int(r["y"])

    def freq(h, j, x):
        key = h, (j, x)
        base = h, None
        return (yes[key] + 10 * yes[base] / counts[base]) / (counts[key] + 10)

    ds = panels()
    for d, (ix, jx, loc) in zip(ds, evaluate.indices):
        vals = np.array([pair(query[k]) for k in loc])
        for j, name in enumerate(["bulletinFit", "peakFit"]):
            prob = d.p[:, :, 5].copy()
            prob[ix, jx] = [freq(int(h), j, x) for h, x in zip(d.lead[ix], vals[:, j])]
            comparison.append(d, name, prob)
        d.lv = vals
        assert all(
            query[k]["file_id"] == d.files[d.ids[i, j]] for i, j, k in zip(ix, jx, loc)
        )
    q = tasks.joint_cut(ds[0])
    v = ds[0]
    alarms = (v.p[:, 0].reshape(2, v.t, v.m) > q[:, None, :]).any(0)[v.y[: v.t] == 0]
    assert np.all(alarms.sum(0) <= len(alarms) * 5 // 100)
    for orig, d, (ix, jx, loc) in zip(tasks.kp(), ds[1:], evaluate.indices[1:]):
        n = d.t
        m = d.m
        base = d.p[:, 4, 5] > np.repeat(q[:, 5], n)
        prev = [hist[stamp(k) - timedelta(days=27)] for k in d.target]
        use = np.array([x[0] <= stamp(s) for x, s in zip(prev, d.issue)])
        for j, name in enumerate(["bulletin5", "peak5", "rotation5"]):
            a = np.tile(base[:, None], (1, 5))
            if j < 2:
                a[ix, jx] = d.lv[:, j] >= 15
            else:
                a[use, :] = np.array([x[1] >= 15 for x in prev])[use, None]
            comparison.append(d, name, a.astype(float))
        qc = np.column_stack((q, np.full((2, 3), 0.5)))
        orig.events.st.d = d
        orig.names = d.models
        t = rs.alerts(orig, qc, 0, False)
        neg = scoring(t, True)[1]
        bs = []
        for i in range(2 * n):
            keys = sorted(map(int, d.ids[i, : d.length[i]]))
            ranks = [
                next((j for j, k in enumerate(d.ids[i]) if k >= 0 and k not in lost), 4)
                for lost in masks(keys)
            ]
            bs.append(unit(keys, neg_mse(d.p[i, ranks, :m], d.y[i], B), i))
        times = np.array([stamp(i).timestamp() for i in d.issue])
        slots = np.array([stamp(i).timestamp() for i in d.slots])
        ready = np.array([stamp(query[k]["printed_utc"]).timestamp() for k in loc])
        assert (ready <= times[ix]).all()
        groups = t.events.groups
        ei = np.concatenate(groups)
        start = np.cumsum([0] + [len(g) for g in groups[:-1]])
        delta = np.concatenate([3 * (g - g[0]) for g in groups])

        # Capture local variables in a factory to avoid sharing the next window.
        def bind(d, n, m, t, times, slots, ei, start, delta, qc):
            idx = np.arange(2 * n)
            yy = d.y[:, None]

            def calc(mask, lag=None):
                block = np.zeros(t.n + 1, bool)
                block[list(mask)] = 1
                deleted = block[d.ids]
                if lag is not None:
                    deleted &= times[:, None] < slots[d.ids] + lag * 3600
                rank = np.where((d.ids >= 0) & ~deleted, np.arange(4), 4).min(1)
                p = d.p[idx, rank]
                f = p.reshape(2, n, -1) > qc[:, None, :]
                hit = np.logical_or.reduceat(
                    (
                        f[:, ei]
                        & (
                            np.array([24, 48])[:, None, None] - delta[None, :, None]
                            >= 12
                        )
                    ).any(0),
                    start,
                ).sum(0)
                mf = -3 * (f.any(0) & (yy[:n] == 0)).sum(0)
                return dict(
                    H=hit,
                    minusF=mf,
                    U48=48 * hit + mf,
                    Brier=neg_mse(p[:, :m], yy, B).sum(0),
                )

            return calc

        u = {
            "H": (t.units, d.m, 1),
            "minusF": (neg, d.m, 1),
            "U48": (objective(t.units, neg, t, "U"), d.m, 1),
            "Brier": (bs, m, 2 * n * B),
        }
        i, g = ar.calendar(t, t.period[-2:])
        aux = dict(
            eligible27=int(use.sum()),
            calls=2 * n,
            verified=2 * n,
            climate="",
            physical="DGD estimated Kp",
            q=qc,
        )
        yield zone(
            t,
            "T1",
            11,
            u,
            bind(d, n, m, t, times, slots, ei, start, delta, qc),
            aux,
            tuple(sorted(i[x] for x in g)),
            slots,
        )


def flare_days():
    data = flare.source()
    pred = [
        {
            v["id"]: float(v["p"])
            for v in read(ex / ("unified/stability/aligned/" + k + ".csv"))
        }
        for k in flare.NAMES[1:]
    ]
    for r, v in flare.queries(data):
        v[1:] = [z.pop(r["id"]) for z in pred]
    assert all(not z for z in pred)
    q = flare.thresholds(data["panels"]["val"], 4, 5)
    wire = {
        r["scheduled_utc"] for r in read(ex / "kp/wire.csv") if r["state"] == "chosen"
    }
    for t in tasks.days():
        days = data["panels"][t.period]
        t.q = q
        idx = {f: i for i, f in enumerate(t.files)}
        hit = []
        neg = []
        bs = []
        dm = []
        err = []
        sequence = []
        route = []
        clocks = []
        labels = []
        slots = np.array([stamp(k).timestamp() for k, _ in t.rules["files"]])
        for date, day in days.items():
            y = day["y"]
            if y == None:
                continue
            assert len(day["rows"]) == 3
            links = [f for _, f in flare.day_links(day)]
            keys = [idx[f] for f in links]
            pred = np.array(
                [
                    flare.options(day, {t.files[k] for k in mask}, 4)
                    for mask in masks(keys)
                ]
            )
            a = (pred > q).any(1)
            (hit if y else neg).append(unit(keys, a if y else -a.astype(int), date))
            bs.append(unit(keys, neg_mse(pred, y, B).sum(1), date))
            dm.append(unit(keys, neg_mse(pred.mean(1), y, B), date))
            err.append(unit(keys, -(a != bool(y)).astype(int), date))
            labels.append(y)
            for cycle, issue, chain, options in day["rows"]:
                assert len(options) == 2 ** len(chain)
                clocks.append(stamp(issue).timestamp())
                route.append([idx[k] for _, k in chain] + [t.n] * (3 - len(chain)))
                pp = [p for _, p in options]
                pp[-1] = [pp[-1][0]] * 4
                sequence.append(pp + [pp[-1]] * (8 - len(pp)))

        def bind(t, chain, clock, p, y, slots):
            call = np.arange(len(chain))
            time = np.r_[slots, 0][chain]
            assert (time <= clock[:, None]).all()

            def calc(mask, lag=None):
                block = np.zeros(t.n + 1, bool)
                block[list(mask)] = 1
                deleted = block[chain]
                if lag is not None:
                    deleted &= clock[:, None] < time + lag * 3600
                v = p[call, deleted @ np.array([1, 2, 4])].reshape(len(y), 3, 4)
                flag = (v > q).any(1)
                return dict(
                    dayBrier=neg_mse(v.mean(1), y[:, None], B).sum(0),
                    dayErrors=-(flag != y[:, None]).sum(0),
                    H=flag[y == 1].sum(0),
                    minusF=-flag[y == 0].sum(0),
                    Brier=neg_mse(v, y[:, None, None], B).sum((0, 1)),
                )

            return calc

        calc = bind(
            t,
            np.array(route),
            np.array(clocks),
            np.array(sequence),
            np.array(labels),
            slots,
        )
        aux = dict(
            eligible27="",
            calls=3 * len(days),
            verified=len(route),
            climate="",
            physical="R3+ proxy",
            q=q[None],
        )
        obs = tuple(i for i, (s, f) in enumerate(t.rules["files"]) if s not in wire)
        yield zone(
            t,
            "T2",
            4,
            dict(
                H=(hit, 4, 1),
                minusF=(neg, 4, 1),
                Brier=(bs, 4, len(route) * B),
                dayBrier=(dm, 4, len(labels) * B),
                dayErrors=(err, 4, 1),
            ),
            calc,
            aux,
            obs,
            slots,
        )


def radio():
    t = next(tasks.radio())
    pan = tasks.Panel("D6", tasks.issue("D6"))
    docs = {r["doc"]: r for r in read(ex / "generalization/radio/data/documents.csv")}
    available = {
        r["sha256"]: stamp(r["eligible_utc"]).timestamp()
        for r in docs.values()
        if r["kind"] == "RSGA" and r["status"] == "ready"
    }
    times = np.array([available[k] for k in t.files])
    clock = np.array([stamp(x).timestamp() for x, k in t.rules["files"]])
    obs = tuple(map(int, np.flatnonzero(times > clock)))
    day = defaultdict(list)
    for r in read(ex / "generalization/radio/data/values.csv"):
        d = docs[r["doc"]]
        if (
            d["kind"] == "DAYIND"
            and d["status"] == "ready"
            and float(r["flux"] or 0) > 0
        ):
            day[r["date"]].append((d["eligible_utc"], float(r["flux"])))
    tr = [
        float(r["flux"])
        for r in read(ex / "generalization/radio/data/daily.csv")
        if r["primary"] == "1"
        and "2015" <= r["date"] < "2021"
        and r["eligible_utc"] < "2021-02"
        and float(r["flux"] or 0) > 0
    ]
    assert len(tr) == 2192
    clim = float(np.median(tr))
    n27 = 0
    t.names += ["trendClimate", "trend27", "rotation"]
    mae = []
    mse = []
    rr = []
    actual = []
    fore = []
    for date, target, h, (cur, prior), _, pred in pan.rows:
        k = (stamp(target) - timedelta(days=27)).date().isoformat()
        valid = [a for a in day[k] if a[0] <= date]
        last = max(valid, default=("", 0))[0]
        pick = {v for s, v in valid if s == last}
        n27 += len(pick) == 1
        rot = next(iter(pick)) if len(pick) == 1 else clim
        i = pan.index[cur]
        j = pan.index.get(prior)
        a = np.array(
            [pred[n] for n in t.names[:4]]
            + [[*pred["trend"][:2], clim], [*pred["trend"][:2], rot], [rot] * 3]
        ).T
        value = pan.obs[target]
        rr.append((i, t.n if j is None else j))
        actual.append(value)
        fore.append(a)
        keys, states = ([i], [0, 2]) if j is None else ([j, i], [0, 1, 2, 2])
        mae.append(unit(keys, -np.rint(abs(a[states] - value) * A), date))
        mse.append(unit(keys, neg_mse(a[states], value, A), date))
    cur, prev = np.array(rr).T
    target = np.array(actual)[:, None]
    fv = np.array(fore)

    def calc(mask, lag=None):
        block = np.zeros(t.n + 1, bool)
        block[list(mask)] = 1
        loss = block[cur]
        no = block[prev]
        if lag is not None:
            loss &= times[cur] + lag * 3600 > clock[cur]
            no &= np.r_[times, 0][prev] + lag * 3600 > clock[cur]
        v = fv[np.arange(len(cur)), np.where(loss, 2, no)]
        return dict(
            MAE=-np.rint(abs(v - target) * A).astype("i8").sum(0),
            MSE=neg_mse(v, target, A).sum(0),
        )

    aux = dict(
        eligible27=n27,
        calls=len(rr),
        verified=len(rr),
        climate=clim,
        physical="DAYIND F10.7",
        q=[],
    )
    yield zone(
        t,
        "T3",
        4,
        dict(MAE=(mae, 7, len(rr) * A), MSE=(mse, 7, len(rr) * A)),
        calc,
        aux,
        obs,
        clock,
    )


def all_tasks():
    yield from kp()
    yield from flare_days()
    yield from radio()
