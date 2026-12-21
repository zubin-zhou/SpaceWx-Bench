"""Release identities and all possible row states. No test outcomes enter the forecast grid."""

import io, sys, json, hashlib, zipfile, math
from pathlib import Path
from collections import Counter
from functools import lru_cache
from types import SimpleNamespace
import numpy as np
from build import ROOT, slot
from spacewx import load_split
from spacewx.core import read, check
from spacewx.paired.models import pack
from spacewx.development import PROB

HERE = Path(__file__).resolve().parent
TASKS = ("KP", "D4", "D5", "D6")
SEEDS = (17, 43, 101)
YEARS = ("val", "2025", "2026")


def periods(k):
    return ("val", "N24") if k == "D6" else YEARS


def digest(b):
    return hashlib.sha256(b).hexdigest()


@lru_cache(None)
def archive():
    with zipfile.ZipFile(HERE / "ids.zip") as f:
        b = f.read("identities.json")
    check(
        digest(b) == "b542358930f3b6d5d709f7ab321262589b2d8633723fba21b8660fee98f6e9ac",
        "ID manifest",
    )
    return json.loads(b)


@lru_cache(None)
def data(k):
    return load_split(k)


def rows(k, period):
    val = period == "val"
    p = data(k).val if val else data(k).test
    mapping = archive()["files"]
    if k == "D6":
        refs = archive()[k] if val else [(v["report"], v["prior_id"]) for v in read(k, "test")]
        valid = {a for a, n in Counter(a for a, b in refs if a).items() if n == 3}
        dates = {file: d for (file, _), d in zip(refs, p.issue, strict=True) if file in valid}
        for i, (file, prior) in enumerate(refs):
            if file not in valid:
                continue
            x = p.x[i]
            ids = [file] + ([prior] if prior in valid else [])
            states = [x, x]
            if len(ids) == 2:
                check(dates[prior] < dates[file], "History")
                other = x.copy()
                other[2] = np.nan
                states.extend([other, other])
            yield i, [(dates[a], a) for a in ids], states, 100.0, 1
        return
    if k == "KP":
        if val:
            chains = archive()[k]
        else:
            chains = []
            for i, (d, t, h, native, opts) in enumerate(pack("header")["cases"]):
                check(
                    (d, t, h) == (p.issue[i], p.target[i], p.x[i, 2])
                    and float(native) == p.x[i, 0],
                    "KP join",
                )
                check(
                    all(mapping[s] == f and max(s, printed) <= d for s, printed, _, v, f in opts),
                    "KP identity or availability",
                )
                chains.append([(s, int(v)) for s, _, _, v, _ in opts])
        check(len(chains) == len(p), "Chain count")
        for i, opts in enumerate(chains):
            if not val and not p.issue[i].startswith(period):
                continue
            a, raw, lead = p.x[i]
            check((opts and opts[0][1] == raw) or (not opts and np.isnan(raw)), "Latest")
            states = [
                [a, next((v for j, (_, v) in enumerate(opts) if not mask >> j & 1), np.nan), lead]
                for mask in range(1 << len(opts))
            ]
            yield i, [(s, mapping[s]) for s, _ in opts], states, a, len(states) - 1
        return
    fallback = float(data(k).train.weight @ data(k).train.y)
    for i, x in enumerate(p.x):
        if x[-1] != 0 or (not val and not p.target[i].startswith(period)):
            continue
        ids = np.flatnonzero(np.isfinite(x[:4]))
        visible = []
        for j in ids:
            s = slot(p.target[i], int(j))
            check(j <= x[4] and s <= p.issue[i], "Future report")
            visible.append((s, mapping[s]))
        states = []
        for mask in range(1 << len(ids)):
            z = x.copy()
            for j, col in enumerate(ids):
                if mask >> j & 1:
                    z[col] = np.nan
            states.append(z)
        yield i, visible, states, fallback, len(states) - 1


@lru_cache(None)
def grid(k, period):
    p = data(k).val if period == "val" else data(k).test
    records = list(rows(k, period))
    index, links, states, terminal, bits = zip(*records)
    idx = np.array(index)
    x = np.concatenate(states, axis=0)
    starts = np.cumsum([0] + [len(a) for a in states[:-1]])
    check(np.array_equal(x[starts], p.x[idx], equal_nan=True), "Nominal state")
    # Reduce repeated states without using features from different cases in the predictor.
    check(not (x == -1e20).any(), "Sentinel")
    unique, inverse = np.unique(np.nan_to_num(x, nan=-1e20), axis=0, return_inverse=True)
    unique[unique == -1e20] = np.nan
    sig = digest(
        json.dumps(
            [[int(i), [(str(s), f) for s, f in ls]] for i, ls in zip(idx, links)],
            separators=(",", ":"),
        ).encode()
        + x.astype("<f8").tobytes()
    )
    return SimpleNamespace(
        key=k,
        period=period,
        idx=idx,
        links=links,
        x=unique,
        inverse=inverse.reshape(-1),
        starts=starts,
        terminal=np.array(terminal),
        bits=np.array(bits),
        target=p.target[idx],
        group=p.group[idx],
        signature=sig,
    )


def unroll(g, a, mode="shared"):
    y = a[g.inverse].copy()
    if g.key == "D6":
        prior = np.array([len(v) == 2 for v in g.links])
        if mode == "alternative":
            y[g.starts[prior] + 2] = y[g.starts[prior]]
        y[g.starts + 1] = 100
        y[g.starts[prior] + 3] = 100
    elif mode == "shared":
        y[g.starts + g.bits] = g.terminal
    return y


def roster(period):
    slots = {}
    for k in ["D6"] if period == "N24" else TASKS[:3]:
        for visible in grid(k, period).links:
            for s, f in visible:
                check(slots.setdefault(f, s) == s, "Duplicate schedule")
    check(len(set(slots.values())) == len(slots), "File collision")
    return sorted(slots, key=slots.get), slots


def targets(g):
    if g.period == "val":
        return data(g.key).val.y[g.idx]
    label = dict(D6="flux", KP="gfz", D4="gfz", D5="edited")[g.key]
    table = {r["target_utc"]: float(r[label] or "nan") for r in read(g.key, "verify")}
    return np.array([table[t] for t in g.target])
