"""Fit only on the earlier labeled rows. Inputs for later origins have no outcomes."""

import json, hashlib, math, zipfile
from collections import Counter
from pathlib import Path
from functools import lru_cache
import numpy as np
from ..core import check, read

DATA = Path(__file__).parent / "data"
KP = ("joint", "tuned", "boost", "half", "cal")
RADIO = ("trend", "midpoint", "persistence", "bulletin")


@lru_cache(None)
def pack(key):
    with zipfile.ZipFile(DATA / "kp.zip") as z:
        b = z.read(key + ".json")
    check(
        hashlib.sha256(b).hexdigest() == json.loads((DATA / "pins.json").read_bytes())[key],
        "Wrong " + key + " input",
    )
    return json.loads(b)


def booster(x, y, t):
    # Newton trees, depth two. A threshold sends equality left.
    edges = [np.unique(np.quantile(x[:, 0], np.arange(1, 32) / 32)), np.unique(x[:, 1])[:-1]]
    ids = [np.searchsorted(e, v) for e, v in zip(edges, x.T)]

    def split(ix, test, depth):
        g, h = grad[ix].sum(), hess[ix].sum()
        best = 1.0e-12
        if depth and len(ix) >= 80:
            for j, e in enumerate(edges):

                def c(w=None):
                    return np.cumsum(np.bincount(ids[j][ix], weights=w, minlength=len(e) + 1))[:-1]

                n = c()
                l, r = c(grad[ix]), c(hess[ix])
                gain = l * l / (r + 2) + (g - l) ** 2 / (h - r + 2) - g * g / (h + 2)
                gain[(n < 40) | (len(ix) - n < 40)] = -np.inf
                if len(gain) and gain.max() > best:
                    best = gain.max()
                    var, cut = j, e[gain.argmax()]
        if best <= 1.0e-12:
            step = 0.1 * g / (h + 2)
            z[ix] += step
            result[test] += step
            return
        left = x[ix, var] <= cut
        side = t[test, var] <= cut
        split(ix[left], test[side], depth - 1)
        split(ix[~left], test[~side], depth - 1)

    init = math.log(y.mean() / (1 - y.mean()))
    z = np.full(len(x), init)
    result = np.full(len(t), init)
    for _ in range(48):
        p = 1 / (1 + np.exp(-z))
        grad = y - p
        hess = p * (1 - p)
        split(np.arange(len(x)), np.arange(len(t)), 2)
    return (1 / (1 + np.exp(-result))).tolist()


def logit(p):
    p = min(max(p, 1.0e-6), 1 - 1.0e-6)
    return math.log(p / (1 - p))


def predict(m, p, v=0):
    z = m["intercept"] + m["coef"][0] * logit(p)
    if len(m["coef"]) > 1:
        z += m["coef"][1] * (v / 3)
    return 1 / (1 + math.exp(-z))


@lru_cache(None)
def fit(clock, h):
    data = pack(clock)
    train = [r for r in data["train"] if int(r["lead"]) == h and r["kp_thirds"] != ""]
    check(all(r["target_utc"] < "2025-01-01" for r in train), "Leaked target")
    m = data["models"][str(h)]
    check(len(train) == m["joint"]["n"], "Coverage mismatch")
    y = np.array([int(r["kp_ge_5"]) for r in train])
    x = np.array([(float(r["native"]), int(r["kp_thirds"])) for r in train])
    d = (x[:, 1] >= 15) - x[:, 0]
    w = float(np.clip(np.sum((y - x[:, 0]) * d) / np.sum(d * d), 0, 1))
    points = sorted(
        {(p, int(a[3])) for _, _, lead, p, opts in data["cases"] if h == lead for a in opts}
    )
    return m, w, dict(zip(points, booster(x, y, np.array(points))))


def issue(task, year="2025", clock="header", depth=0, native=False):
    # (issue, target, lead, reports, visible states, one prediction vector per model)
    slots = {}
    cases = []
    if task == "D6":
        rows = read("D6", "test")
        valid = Counter(r["report"] for r in rows if r["report"])
        for r in rows:
            k = r["report"]
            if valid[k] != 3:
                continue
            slots[k] = r["issue_utc"]
            x = float(r["current"])
            f = float(r["forecast"])
            mid = (x + f) / 2
            s = (x - float(r["prior"] or x)) * (f - x)
            trend = f if s > 0 else x if s < 0 else mid
            states = [dict(current=x, forecast=f, prior=v) for v in (r["prior"], "")]
            pred = {
                k: [v, mid if k == "trend" else v, 100.0] for k, v in zip(RADIO, (trend, mid, x, f))
            }
            cases.append(
                (
                    r["issue_utc"],
                    r["target_utc"],
                    int(r["lead_h"]),
                    [k, r["prior_id"]],
                    states,
                    pred,
                )
            )
    else:
        check(task == "KP" and clock in ("header", "wmo", "modified"), "Unknown task or clock")
        frozen = {(r["issue_utc"], r["target_utc"]): float(r["native"])
                  for r in read("KP", "test")} if clock == "header" else {}
        for date, t, h, p, opts in pack(clock)["cases"]:
            if clock == "header":
                p = frozen[date, t]
            if not date.startswith(str(year)):
                continue
            m, w, tree = fit(clock, h)
            cal = predict(m["cal_native"], p)
            pred = {k: [] for k in KP + ("native", "matched")}
            ids = []
            states = []
            for slot, _, _, _, k in opts:
                check(slots.setdefault(k, slot) == slot, "Version mismatch")
            for slot, printed, evidence, raw, k in opts[: depth or None]:
                check(
                    slot
                    and printed
                    and (clock == "header" or evidence)
                    and max(slot, printed, evidence if clock != "header" else "") <= date,
                    "Future option",
                )
                check(
                    slots.setdefault(k, slot) == slot and (not ids or slot < slots[ids[-1]]),
                    "Version order",
                )
                v = int(raw)
                ids.append(k)
                states.append(
                    dict(
                        native=p,
                        slot_utc=slot,
                        printed_utc=printed,
                        evidence_utc=evidence,
                        kp_thirds=v,
                    )
                )
                delta = int(v >= 15) - p
                for name, val in zip(
                    pred,
                    (
                        predict(m["joint"], p, v),
                        p + w * delta,
                        tree[p, v],
                        p + 0.5 * delta,
                        cal,
                        p,
                        predict(m["matched"], p),
                    ),
                ):
                    pred[name].append(val)
            for name in pred:
                pred[name].append(
                    p if name == "native" or native and name in ("tuned", "half") else cal
                )
            cases.append((date, t, h, ids, states, pred))
    check(len(cases) > 0 and len(set(slots.values())) == len(slots), "Calendar")
    return tuple(sorted(slots, key=slots.get)), slots, cases


def verify(task):
    if task == "D6":
        return {r["target_utc"]: float(r["flux"]) for r in read(task, "verify")}
    return {k: int(v >= 15) for k, v in pack("verify").items()}
