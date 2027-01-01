"""Scoring units and direct replay for the three frozen schedules."""

from pathlib import Path
import sys, hashlib
from types import SimpleNamespace
from collections import Counter

HERE = Path(__file__).resolve().parent
# The starter keeps cost next to fair. The full checkout groups it under warnings.
cost = HERE.parent / "cost"
if not (cost / "robust.py").is_file():
    cost = HERE.parent / "warnings" / "cost"
sys.path[:0] = [str(cost), str(HERE.parent / "fair")]
import robust
from comparison import Study, BANK, fit, outcomes, panel, append
from response import Events, total, Problem, contrast, curve, bits
from common import np, need, write, encode, save, sha
from spacewx.paired.models import RADIO, issue
from spacewx.paired.engine import Panel
import entrant, flare


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def unit(scope, values, label, lead=None):
    keys = tuple(map(int, scope))
    a = np.array(values, dtype=np.int64)
    need(len(a) == 1 << len(keys) and tuple(sorted(set(keys))) == keys, "local table")
    return SimpleNamespace(keys=keys, v=a, label=str(label), lead=lead)


def finish(
    task,
    period,
    names,
    files,
    slots,
    cuts,
    units,
    direct,
    threshold=None,
    rule="default",
):
    step = 24 if task == "D6" else 12
    rules = dict(
        files=list(zip(map(str, slots), map(str, files))),
        cap=len(files) // 20,
        max_runs=2,
        step_h=step,
        cuts=sorted(map(int, cuts)),
    )
    return SimpleNamespace(
        task=task,
        period=period,
        names=list(names),
        files=tuple(map(str, files)),
        n=len(files),
        cuts=rules["cuts"],
        cap=rules["cap"],
        rules=rules,
        calendar=digest(rules),
        units=units,
        direct=direct,
        q=threshold,
        rule=rule,
        den=10**7 * len(units) if task == "D6" else 1,
    )


def joint_cut(d, rate=5):
    """Largest common rank whose union of validation negatives is feasible."""
    scores = d.p[:, 0].reshape(2, d.t, d.m)[:, d.y[:d.t] == 0]
    n = scores.shape[1]
    ranked = np.sort(scores, axis=1)[:, ::-1]
    q = []
    for j in range(d.m):
        left, right = 0, n
        while right > left + 1:
            mid = (left + right) // 2
            alarm = scores[:, :, j] > ranked[:, mid:mid+1, j]
            if alarm.any(0).sum() <= n * rate // 100:
                left = mid
            else:
                right = mid
        q.append(ranked[:, left, j])
    return np.asarray(q).T


def kp(files=(), rate=5, join=0, first=False, joint=False):
    data = [panel(BANK, n) for n in entrant.PANELS]
    for name, path in zip(["entry", "other"], files):
        scores, _ = entrant.issue(path)
        for d, t in zip(data, scores, strict=True):
            need(d.name == t.name and np.array_equal(d.ids, t.ids), "KP input mismatch")
            append(d, name, t.p[:, :, -1])
    v = outcomes(data[0])
    q = joint_cut(v, rate) if joint else fit(v, rate, False)
    for raw in data[1:]:
        d = outcomes(raw)
        ev = Events(Study(d, q), join, first)
        units = []
        for group, label in zip(ev.groups, ev.names):
            use = [
                int(i) + off
                for off, h in [(0, 24), (d.t, 48)]
                for i in (group[:1] if first else group)
                if h - 3 * (i - group[0]) >= 12
            ]
            keys = sorted(set(int(k) for k in d.ids[use].flat if k >= 0))
            m = bits(len(keys))
            v = np.zeros((len(m), d.m), bool)
            for i in use:
                rank = np.full(len(m), 4)
                for j in reversed(range(d.length[i])):
                    rank[m[:, keys.index(d.ids[i, j])] == 0] = j
                v |= ev.alert[i, rank]
            units.append(unit(keys, v, label))

        def direct(ids, ev=ev, *, raw=False):
            r = ev.replay(tuple(ids))
            if raw:
                return r
            return {k: (v["all"], v["false"], set(v["leads"])) for k, v in r.items()}

        c = ev.cal
        t = finish(
            "KP",
            "20" + d.name[-2:],
            d.models,
            c.files,
            c.slots,
            c.cuts,
            units,
            direct,
            q.tolist(),
            f"{ev.tag}-{rate}" + ("-joint" if joint else ""),
        )
        t.events = ev
        yield t


def days(files=(), matched=False):
    data = flare.source()
    if matched:
        aligned = HERE.parent / "unified/stability/aligned"
        for name in flare.NAMES[1:]:
            flare.attach(data, aligned / (name + ".csv"))
        for _, probs in flare.queries(data):
            probs[1:] = probs[4:]
            need(len(probs) == 4, "T2 reference layout")
    names = flare.NAMES.copy()
    for name, path in zip(["entry", "other"], files):
        flare.attach(data, path)
        names.append(name)
    q = flare.thresholds(data["panels"]["val"], len(names), 5)
    for y in ("2025", "2026"):
        rows = data["panels"][y]
        st = flare.Daily(y, rows, names, q)
        c = st.calendar
        units = []
        for date, day in rows.items():
            if day["y"] != 1:
                continue
            keys = [c.files.index(k) for s, k in flare.day_links(day)]
            v = [
                (
                    flare.options(
                        day,
                        {c.files[k] for i, k in enumerate(keys) if mask >> i & 1},
                        len(names),
                    )
                    > q
                ).any(0)
                for mask in range(1 << len(keys))
            ]
            units.append(unit(keys, v, date))

        def direct(ids, st=st, *, raw=False):
            r = st.replay(list(ids))
            if raw:
                return r
            return {
                k: (v["hits"], v["false"], set(v["event_leads"])) for k, v in r.items()
            }

        yield finish(
            "D5", y, names, c.files, c.slots, c.cuts, units, direct, q.tolist()
        )


def radio_queries(data):
    for date, target, h, keys, states, pred in data[2]:
        for j, state in enumerate(states):
            tag = ["full", "no_prior"][j]
            key = digest(["radio-v1", date, target, h, keys, tag])[:24]
            yield dict(
                id=key,
                split="test",
                issue_utc=date,
                target_utc=target,
                lead_h=h,
                version=tag,
                **state,
            )


def radio(files=()):
    import csv

    data = issue("D6")
    names = list(RADIO)
    for name, path in zip(["entry", "other"], files):
        with path.open(encoding="utf-8-sig", newline="") as stream:
            it = csv.reader(stream, strict=True)
            need(next(it, None) == ["id", "p"], "expected id,p")
            p = {}
            for row in it:
                need(
                    len(row) == 2 and row[0] not in p, "duplicate or malformed radio ID"
                )
                v = float(row[1])
                need(0 <= v <= 10000, "expected finite sfu between 0 and 10000")
                p[row[0]] = v
        queries = list(radio_queries(data))
        need(set(p) == {r["id"] for r in queries}, "missing or unknown radio IDs")
        for j, row in enumerate(data[2]):
            row[-1][name] = [p[queries[2 * j + k]["id"]] for k in range(2)] + [100.0]
        names.append(name)
    pan = Panel("D6", data)
    units = []
    for date, target, h, (cur, prior), _, pred in pan.rows:
        i = pan.index[cur]
        j = pan.index.get(prior)
        need(j is None or j < i, "prior order")
        vals = [
            [-round(abs(pred[n][k] - pan.obs[target]) * 10**7) for n in names]
            for k in range(3)
        ]
        units.append(
            unit(
                [i] if j is None else [j, i],
                [vals[0], vals[2]] if j is None else [*vals, vals[2]],
                date + "/" + str(h),
                h,
            )
        )

    def direct(ids):
        lost = {pan.names[i] for i in ids}
        costs = Counter()
        changed = {n: set() for n in names}
        for date, target, h, (k, j), _, pred in pan.rows:
            ix = 2 if k in lost else int(j in lost)
            for n in names:
                costs[n] += round(abs(pred[n][ix] - pan.obs[target]) * 10**7)
                if pred[n][ix] != pred[n][0]:
                    changed[n].add(date + "/" + str(h))
        return {n: (-costs[n], None, changed[n]) for n in names}

    yield finish(
        "D6",
        "test",
        names,
        pan.names,
        [pan.slots[k] for k in pan.names],
        pan.cuts,
        units,
        direct,
    )


load = {"KP": kp, "D5": days, "D6": radio}
