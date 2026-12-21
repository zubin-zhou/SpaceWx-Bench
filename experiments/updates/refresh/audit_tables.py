"""Check the released tables against sufficient statistics by independent arithmetic.
Resample from explicit block IDs, accumulate multiplicities, then evaluate contrasts.
The reference programs and their resampling utilities are not imported.
"""

import os

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"

import argparse
import csv
import hashlib
import json
from pathlib import Path
from collections import Counter

import numpy as np
from threadpoolctl import threadpool_limits

TASK = ("Dst", "Kp", "entry", "occupancy")
TYPES = ("tree", "linear", "attention", "seed11", "seed37", "seed71")
PAIRS = ((72, 48), (48, 24), (72, 24))
LEVELS = (72, 48, 24)
SEED = 141323
R = 10000
CHECKS = Counter()


def load(path):
    return json.loads(path.read_bytes())


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def need(ok, why):
    if not ok:
        raise RuntimeError(why)


def read(folder, name):
    with (folder / (name + ".csv")).open(encoding="ascii", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def names(first, last):
    pairs = [(first, 2025), (first, 1984), (1985, 1996), (1997, 2009), (2010, 2022), (2023, 2025)]
    return {
        str(y) if y == z else f"{y}-{z}": (y, z)
        for y, z in [*pairs, *[(y, y) for y in range(first, last + 1)]]
        if y <= z
    }


def periods(rows, key, out):
    got = {}
    for r in read(rows, key):
        got.setdefault(r["period"], []).append(r)
    need(set(got) == set(out), "Years of " + key)
    return got


def check(row, **fields):
    for k, v in fields.items():
        raw = row[k]
        if isinstance(v, str):
            need(raw == v, (raw, v, k))
        elif isinstance(v, (int, np.integer)):
            need(raw == str(v), (raw, v, k))
        else:
            need(
                raw and abs(float(raw) - float(v)) <= max(2.0e-11, abs(float(v)) * 2e-10),
                (k, raw, v),
            )
        CHECKS["fields"] += 1


def select(s, cut, first):
    return {k: v[cut[0] - first : cut[1] + 1 - first] for k, v in s.items()}


def counts(rng, size):
    indices = rng.choice(size, size=(R, size), replace=True)
    out = np.zeros((R, size), dtype=np.int16)
    np.add.at(out, (np.arange(R)[:, None], indices), 1)
    return out


def trial(x, n, w=28, seed=SEED):
    # Make the alternative block sizes directly from the original 28 d sums.
    if w == 56:
        x = np.add.reduceat(x, np.arange(0, 14, 2), axis=1)
        n = np.add.reduceat(n, np.arange(0, 14, 2), axis=1)
    groups = n > 0
    rng = np.random.default_rng(seed)
    take = np.concatenate([counts(rng, int(num)) for num in groups.sum(1)], axis=1)
    z = x[groups]
    h = x.sum(axis=1)

    def sample(f, weight, unit):
        p = np.asarray(f, dtype=float)
        total = p @ unit.reshape(len(unit), -1)
        return (total / (p @ weight)[:, None]).reshape((len(p), *unit.shape[1:]))

    out = [x.sum((0, 1), keepdims=False)[None] / n.sum(), sample(take, n[groups], z)]
    if len(x) > 1:
        m = np.vstack((counts(np.random.default_rng(seed + 1), len(x)), 1 - np.eye(len(x))))
        out.append(sample(m, n.sum(1), h))
    return np.concatenate(out), z, h


def score(x):
    y = x.copy()
    y[..., :2] = np.sqrt(y[..., :2])
    return y


def summary(x, z, h):
    nb = (abs(z) > 1.0e-13).sum(0)
    ny = (abs(h) > 1.0e-13).sum(0)
    lo, hi = np.quantile(x[1 : R + 1], [0.025, 0.975], axis=0)
    ret = dict(delta=x[0], low=lo, high=hi, blocks=nb, annual=ny)
    if len(h) > 1:
        ret["year_low"], ret["year_high"] = np.quantile(
            x[R + 1 : 2 * R + 1], [0.025, 0.975], axis=0
        )
        ret["delete_min"] = x[-len(h) :].min(0)
        ret["delete_max"] = x[-len(h) :].max(0)
    return ret


def paired(row, means, key):
    ans = {k: v[key] for k, v in means.items()}
    if ans["blocks"] < 2:
        ans.update(low="", high="")
    if ans["annual"] < 2:
        ans.update(year_low="", year_high="")
    ans.setdefault("delete_min", "")
    ans.setdefault("delete_max", "")
    check(row, **ans)
    CHECKS["contrasts"] += 1


def simultaneous(d):
    center = d[0]
    x = d[1 : R + 1]
    se = np.sqrt(((x - x.mean(0)) ** 2).sum(0) / (R - 1))
    largest = np.max(np.abs(x - center).reshape(R, -1) / se.flatten(), axis=1)
    cv = np.quantile(largest, 0.95)
    return cv, se, center - cv * se, center + cv * se


def unique(rows, fields):
    k = fields.split()
    keys = {tuple(r[u] for u in k) for r in rows}
    need(len(keys) == len(rows), "Duplicate table keys")
    CHECKS["unique_rows"] += len(rows)


def tabular(a):
    src = a.data
    definition = load(src / "summary.json")
    views = definition["names"]
    with np.load(src / "losses.npz", allow_pickle=False) as f:
        s = {k: f[k] for k in f.files}
    loc = a.results / "metrics"
    periods1 = names(1975, definition["stop"])
    tables = {
        item: periods(loc, item, periods1)
        for item in ["scores", "strata", "patterns", "exclusion", "differences", "allocation"]
    }
    bands = list(read(loc, "joint"))
    unique(bands, "span old new task")
    need(len(bands) == 24, "Joint bands")
    for period, cut in periods1.items():
        data = select(s, cut, 1975)
        sizes = data["n"]
        n = int(sizes.sum())
        events = data["events"].sum((0, 1))
        direct = score(data["squares"].sum((0, 1)) / n)
        ref = data["controls"].sum((0, 1)) / n
        ref[[0, 1, 4, 5, 6]] = np.sqrt(ref[[0, 1, 4, 5, 6]])

        def entries(k, length, ids):
            lns = tables[k][period]
            need(len(lns) == length, (k, len(lns), length))
            unique(lns, ids)
            return lns

        for row in entries("scores", 319, "task learner view"):
            task = TASK.index(row["task"])
            key = row["learner"]
            if key == "constant":
                v = ref[task]
            elif key == "persistence":
                v = ref[4 + LEVELS.index(int(row["view"][1:]))]
            else:
                v = direct[TYPES.index(key), views.index(row["view"]), task]
            check(
                row,
                n=n,
                score=v,
                metric="RMSE" if task < 2 else "Brier",
                positive="" if task < 2 else events[task - 2],
            )
        for row in entries("patterns", 8, "complete72 complete48 complete24"):
            code = int("".join(row["complete" + str(h)] for h in LEVELS), 2)
            check(row, n=data["subset_n"][:, code].sum())
        for row in entries("exclusion", 24, "excluded_hours"):
            check(row, n=data["excluded"][:, int(row["excluded_hours"])].sum())
        for row in entries("strata", 372, "old new learner sample task"):
            status = row["sample"]
            old, new = map(int, (row["old"], row["new"]))
            if status.startswith("old"):
                m = LEVELS.index(old)
                u = LEVELS.index(new)
                how = [
                    q
                    for q in range(8)
                    if f"{q:03b}"[m] == status[3] and f"{q:03b}"[u] == status[-1]
                ]
            else:
                how = [["midnight", "no_exclusion", "exclusion"].index(status) + 8]
            k = int(data["subset_n"][:, how].sum())
            t = TASK.index(row["task"])
            y = data["subset_events"][:, how].sum((0, 1))
            check(row, n=k, positive=y[t - 2] if t >= 2 else "")
            ix = [
                views.index(f"h{old}"),
                views.index(f"h{new}"),
                *[views.index(f"h{old}_{new}{g}") for g in "DWB"],
            ]
            risk = data["subset_sq"][:, how].sum((0, 1))[TYPES.index(row["learner"]), ix]
            values = score(risk / max(1, k))[:, t] if k else [""] * 5
            check(row, **dict(zip(("base", "latest", "D", "W", "B"), values)))
        spans = [28, 56] if period == "1975-2025" else [28]
        comp = entries("differences", 648 * len(spans), "span learner task first second")
        payouts = entries("allocation", 648 * len(spans), "span learner task old new component")
        for span in spans:
            sims, blocks, years = trial(data["squares"], sizes, span)
            perf = score(sims)
            cache = {}
            for row in comp:
                if row["span"] != str(span):
                    continue
                u, v = [views.index(row[k]) for k in ("first", "second")]
                if (u, v) not in cache:
                    cache[u, v] = summary(*[z[:, :, u] - z[:, :, v] for z in (perf, blocks, years)])
                check(row, n=n)
                paired(row, cache[u, v], (TYPES.index(row["learner"]), TASK.index(row["task"])))
            allocations = {}
            selected = []
            for o, h in PAIRS:
                idx = [views.index(f"h{o}"), *[views.index(f"h{o}_{h}{j}") for j in "DWB"]]
                x, b, c, d = np.moveaxis(np.eye(4), 1, 0)
                coefficients = dict(
                    total=x - d,
                    D=(x - b + c - d) / 2,
                    W=(x - c + b - d) / 2,
                    interaction=b + c - x - d,
                    D_first=x - b,
                    W_first=x - c,
                    D_last=c - d,
                    W_last=b - d,
                    D_minus_W=c - b,
                )
                for tag, v in coefficients.items():

                    def combination(tensor):
                        return sum(tensor[:, :, k] * vv for k, vv in zip(idx, v) if vv != 0.0)

                    allocations[o, h, tag] = summary(
                        *[combination(q) for q in (sims, blocks, years)]
                    )
                selected.append(perf[:, 0, idx[1]] - perf[:, 0, idx[2]])
            for row in payouts:
                if row["span"] == str(span):
                    check(row, n=n)
                    paired(
                        row,
                        allocations[int(row["old"]), int(row["new"]), row["component"]],
                        (TYPES.index(row["learner"]), TASK.index(row["task"])),
                    )
            if len(spans) == 2:
                both = np.stack(selected, axis=1)
                cv, sd, low, high = simultaneous(both)
                for row in bands:
                    if row["span"] != str(span):
                        continue
                    idx = PAIRS.index((int(row["old"]), int(row["new"]))), TASK.index(row["task"])
                    check(
                        row,
                        learner="tree",
                        delta=both[0][idx],
                        critical=cv,
                        low=low[idx],
                        high=high[idx],
                        sd=sd[idx],
                        n=n,
                    )
        if period == "1975-2025":
            print("Full calendar and joint bands verified", flush=True)
    print("Scores verified", CHECKS, flush=True)


def actions(a):
    loc = a.results / "policies"
    stop = load(a.data / "summary.json")["stop"]
    spans = names(1980, stop)
    policies = periods(loc, "policies", spans)
    pairs = periods(loc, "comparisons", spans)
    relative = periods(loc, "relative", spans)
    conflict = periods(loc, "conflict", spans)
    fixed = {}
    for r in read(a.policy, "choices"):
        key = tuple(r[k] for k in ("year", "old", "new", "learner", "complete"))
        fixed[key] = {k: float(r[k]) for k in TASK + ("pooled", "state")}
    need(len(fixed) == (stop - 1979) * 18, "Choice keys")
    for r in read(loc, "reference"):
        key = tuple(r[k] for k in ("year", "old", "new", "learner", "complete"))
        check(r, p_D=fixed[key]["state"])
    labels = ["D", "W", "old", "both", "equal", "pooled", "state", "separate"]
    count = np.zeros((stop - 1979, 14), dtype=int)
    value = np.zeros((stop - 1979, 14, 3, 3, 4, 8))
    uses = np.zeros_like(value)
    effect = np.zeros((*value.shape[:-1], 8, 8), dtype=int)
    for r in read(a.data, "cells"):
        y = int(r["year"])
        if y < 1980:
            continue
        fld = tuple(r[k] for k in ("year", "old", "new", "learner", "complete"))
        p = fixed[fld]
        n = int(r["n"])
        old, d, w, j = map(float, (r["base"], r["D"], r["W"], r["B"]))
        q = np.asarray([1.0, 0.0, 0.0, 0.0, 0.5, p["pooled"], p["state"], p[r["task"]]])
        index = (
            y - 1980,
            int(r["block"]),
            PAIRS.index(tuple(map(int, fld[1:3]))),
            TYPES.index(fld[3]),
            TASK.index(r["task"]),
        )
        value[index] += np.array([d, w, old, j, (d + w) / 2, *[w + c * (d - w) for c in q[5:]]])
        uses[index] += n * q
        q[2:4] = [-1, -2]
        effect[index] += (q[:, None] != q[None, :]) * n
        if not any(index[2:]):
            count[index[:2]] += n
    for name, (start, last) in spans.items():
        sl = slice(start - 1980, last - 1979)
        sums, block, year = trial(value[sl], count[sl])
        scores = sums.copy()
        scores[:, :, :, :2] = np.sqrt(scores[:, :, :, :2])
        n = int(count[sl].sum())
        cover = uses[sl].sum((0, 1)) / n
        diff = effect[sl].sum((0, 1))
        need(
            [len(x[name]) for x in (policies, pairs, relative, conflict)] == [288, 396, 36, 9],
            "Rows",
        )
        unique(policies[name], "old new learner task policy")
        unique(pairs[name], "old new learner task first second")
        unique(relative[name], "old new learner task")
        unique(conflict[name], "old new learner")

        def idx(r):
            return (PAIRS.index((int(r["old"]), int(r["new"]))), TYPES.index(r["learner"]))

        for r in policies[name]:
            z = idx(r) + (TASK.index(r["task"]), labels.index(r["policy"]))
            check(r, score=scores[0][z], n=n, p_D="" if z[-1] in (2, 3) else cover[z])
        cache = {}
        for r in pairs[name]:
            k = idx(r) + (TASK.index(r["task"]),)
            j, l2 = labels.index(r["first"]), labels.index(r["second"])
            if (j, l2) not in cache:
                cache[j, l2] = summary(*[m[..., j] - m[..., l2] for m in (scores, block, year)])
            check(r, n=n, affected=diff[k + (j, l2)])
            paired(r, cache[j, l2], k)
        for r in conflict[name]:
            j, k = idx(r)
            risk = sums[:, j, k]
            delta = (risk[:, :, 0] - risk[:, :, 1]) / risk[:, :, 2]
            factor, sd, lower, upper = simultaneous(delta)

            def value_pair(x, z):
                top = max([0.0, *x])
                bot = max([0.0, *-z])
                if top + bot == 0:
                    return 0.0, 0.0, 0.0, 0.5
                return top * bot / (top + bot), top, bot, bot / (top + bot)

            center, u, v, pr = value_pair(delta[0], delta[0])
            check(
                r,
                A=u,
                B=v,
                p=pr,
                regret=center,
                low=value_pair(lower, upper)[0],
                high=value_pair(upper, lower)[0],
            )
            for row in relative[name]:
                if idx(row) != (j, k):
                    continue
                t = TASK.index(row["task"])
                check(row, d=delta[0, t], sd=sd[t], critical=factor, low=lower[t], high=upper[t])
    print("Policies verified", CHECKS, flush=True)


def diagnostics(a):
    loc = a.results / "diagnostics"
    meta = load(a.extra / "diagnostics.json")
    plans = names(1975, meta["last"])
    with np.load(a.extra / "diagnostics.npz", allow_pickle=False) as f:
        s = {k: f[k] for k in f.files}
    view = load(a.data / "summary.json")["names"]
    nested = periods(loc, "nesting", plans)
    strata = periods(loc, "recent", plans)
    proj = periods(loc, "projection", plans)
    for period, z in plans.items():
        data = select(s, z, 1975)
        sizes = data["samples"]
        shapes = data["order"].sum(0)
        n = int(sizes[:, :, 0, 0, :, 0].sum())
        need([len(q[period]) for q in (nested, strata, proj)] == [324, 72, 78], "Event panel")
        unique(nested[period], "old new sample learner comparison")
        unique(strata[period], "old new sample learner recent")
        unique(proj[period], "view learner")
        for row in proj[period]:
            count, u, v = shapes[TYPES.index(row["learner"]), view.index(row["view"])]
            check(
                row,
                n=n,
                violations=int(count),
                fraction=count / n,
                entry=u / n,
                occupancy=v / n,
                combined=(u + v) / n,
            )
        for i, tag in enumerate(("all", "midnight")):
            cases = sizes[:, :, i].sum((0, 1))
            records = sizes[:, :, i, 0, :, 0].sum(-1)
            stats = data["sums"][:, :, i]
            observed = stats.sum((0, 1))
            draws, blocks, years = trial(stats.sum(3), records)
            cache = {}

            def combine(vals, label):
                e, c, b, o, _, _, x, y = [vals[..., j] for j in range(8)]
                return dict(
                    E_E=e,
                    E_O=c,
                    O_E=b,
                    O_O=o,
                    label=(o - b + c - e) / 2,
                    fit=(o - c + b - e) / 2,
                    total=o - e,
                    ordered_E=x,
                    ordered_O=y,
                )[label]

            for row in nested[period]:
                if row["sample"] != tag:
                    continue
                label = row["comparison"]
                if label not in cache:
                    cache[label] = summary(*[combine(v, label) for v in (draws, blocks, years)])
                ind = PAIRS.index((int(row["old"]), int(row["new"]))), TYPES.index(row["learner"])
                check(row, n=int(records.sum()))
                paired(row, cache[label], ind)
            for row in strata[period]:
                if row["sample"] != tag:
                    continue
                ind = PAIRS.index((int(row["old"]), int(row["new"]))), int(row["recent"])
                n0, e, o, c = cases[ind]
                stats0 = observed[ind][TYPES.index(row["learner"])]
                p, q, k, j = stats0[:4]
                check(
                    row,
                    n=n0,
                    entry=e,
                    occupancy=o,
                    surplus=c,
                    label_share=(j - k + q - p) / 2 / records.sum(),
                    entry_gap=p / n0 if n0 else "",
                    occupancy_gap=j / n0 if n0 else "",
                )
    experiments = {k: v for k, v in plans.items() if v[0] >= 1997}
    experiments["1997-2025"] = (1997, 2025)
    masks = periods(loc, "masked", experiments)
    summary0 = periods(loc, "interventions", experiments)
    keys = ["actual", *[str(y) for y in range(1975, 1997)], "average"]
    for period, z in experiments.items():
        data = select(s, z, 1997)
        sizes = data["hidden"]
        counts = sizes[:, :, 0, 0]
        n = counts.sum()
        enough = sizes.sum((0, 1))
        need(len(masks[period]) == 384 and len(summary0[period]) == 24, "Mask panel")
        unique(masks[period], "donor rule task comparison")
        unique(summary0[period], "donor")
        for row in summary0[period]:
            j = keys.index(row["donor"])
            n, miss, hid, case, empty = enough[j] if j < 23 else enough[1:].mean(0)
            check(
                row,
                n=int(n),
                already_missing=miss,
                further_hidden=hid,
                issues_changed=case,
                empty_windows=empty,
            )
        # D is common to all donors. Stack the same array for each rule.
        losses = data["loss"]
        pooled = np.concatenate((losses, losses[:, :, 1:].sum(2, keepdims=True) / 22.0), axis=2)
        values = np.concatenate(
            (pooled, np.broadcast_to(data["D"][:, :, None, None, :], (*losses.shape[:2], 1, 2, 4))),
            axis=2,
        )
        draws, block, year = trial(values, counts)
        perf = score(draws)
        memory = {}
        for row in masks[period]:
            j = keys.index(row["donor"])
            fit = ["direct", "old_if_empty"].index(row["rule"])
            target = TASK.index(row["task"])
            x, z = (24, j) if row["comparison"] == "D_minus_W" else (j, 0)
            if (x, z) not in memory:
                memory[x, z] = summary(*[r[:, x] - r[:, z] for r in (perf, block, year)])
            paired(row, memory[x, z], (fit, target))
            check(
                row,
                n=int(counts.sum()),
                D=perf[0, 24, fit, target],
                W=perf[0, j, fit, target],
                original=perf[0, 0, fit, target],
            )
    print("Diagnostics verified", CHECKS, flush=True)


def resistance(a):
    loc = a.results / "resilience"
    meta = load(a.resilience / "resilience.json")
    with np.load(a.resilience / "resilience.npz", allow_pickle=False) as f:
        s = {k: f[k] for k in f.files}
    plans = {k: z for k, z in names(1975, meta["stop"]).items() if z[0] >= 1997}
    plans["1997-2025"] = (1997, 2025)
    cov = periods(loc, "coverage", plans)
    pts = periods(loc, "scores", plans)
    pairs = periods(loc, "changes", plans)
    masks = ["actual", *map(str, range(1975, 1997)), "1975-1984", "1985-1996", "1975-1996"]
    wind = [
        "W",
        "flags",
        *[k + str(i) for k in ("intact", "dispersed") for i in (11, 37, 71)],
        "intact",
        "dispersed",
    ]
    keys = ["old", "D", "on_gap", *wind, *[k + "_on_empty" for k in wind]]
    need(meta["methods"] == keys and meta["donors"] == list(range(1975, 1997)), "Stress axes")
    # Weight each availability pattern equally before converting mean loss to RMSE.
    mat = np.eye(26, 23)
    mat[-3, 1:11] = 0.1
    mat[-2, 11:] = 1.0 / 12
    mat[-1, 1:] = 1.0 / 22
    contrasts = {
        "intact": ["W", "D", "dispersed", "old", "on_gap", "intact_on_empty"],
        "intact_on_empty": ["W_on_empty", "dispersed_on_empty"],
        "flags": ["old"],
        "dispersed": ["W"],
        "W": ["D"],
        "W_on_empty": ["W"],
    }
    allowed = {(k, v) for k in contrasts for v in contrasts[k]}
    ids = sorted({keys.index(k) for p in allowed for k in p})
    for period, z in plans.items():
        data = select(s, z, 1997)
        counts = data["n"]
        n = int(counts.sum())
        need([len(q[period]) for q in (cov, pts, pairs)] == [26, 104, 1248], "Resistance")
        unique(cov[period], "mask")
        unique(pts[period], "mask task")
        unique(pairs[period], "mask task first second")
        complete = mat @ data["complete"].sum((0, 1))
        missing = mat @ data["empty"].sum((0, 1))
        for row in cov[period]:
            j = masks.index(row["mask"])
            check(row, n=n, complete=complete[j], empty=missing[j])
        raw = data["loss"]
        scores = score(np.einsum("ab,bcd->acd", mat, raw.sum((0, 1))) / n)
        for row in pts[period]:
            values = scores[masks.index(row["mask"]), :, TASK.index(row["task"])]
            check(row, n=n, **dict(zip(keys, values)))
        for j0 in range(0, 26, 5):
            chunk = mat[j0 : j0 + 5]
            losses = np.einsum("ab,ijbcd->ijacd", chunk, raw[:, :, :, ids, :])
            draws, blocks, years = trial(losses, counts)
            perf = score(draws)
            memory = {}
            for row in pairs[period]:
                j = masks.index(row["mask"]) - j0
                if not 0 <= j < len(chunk):
                    continue
                method = (row["first"], row["second"])
                need(method in allowed, "Unplanned pair")
                if method not in memory:
                    v, w = [ids.index(keys.index(k)) for k in method]
                    memory[method] = summary(
                        *[r[:, :, v] - r[:, :, w] for r in (perf, blocks, years)]
                    )
                check(row, n=n)
                paired(row, memory[method], (j, TASK.index(row["task"])))
    print("Coverage stress verified", CHECKS, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("data", "policy", "extra", "resilience", "results", "out"):
        parser.add_argument("--" + k, type=Path, required=k in ("data", "results", "out"))
    a = parser.parse_args()
    tabular(a)
    if a.policy:
        actions(a)
    if a.extra:
        diagnostics(a)
    if a.resilience:
        resistance(a)
    ans = dict(checked=CHECKS, source=sha(a.data / "summary.json"), code=sha(Path(__file__)))
    with a.out.open("x", encoding="ascii", newline="\n") as f:
        f.write(json.dumps(ans, sort_keys=True, indent=2) + "\n")
    print(ans)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
