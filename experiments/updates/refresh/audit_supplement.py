"""Separate verification for feed transfers and shared-choice margins."""

import argparse
from pathlib import Path

from audit_tables import (
    SEED,
    R,
    TASK,
    PAIRS,
    TYPES,
    CHECKS,
    unique,
    need,
    trial,
    read,
    load,
    score,
    summary,
    paired,
    simultaneous,
    check,
    names,
    periods,
    sha,
)
import json
import numpy as np
from threadpoolctl import threadpool_limits


def transfers(a):
    root = a.results / "transfer"
    source = a.data / "transfer"
    conf = load(source / "segments.json")
    with np.load(source / "segments.npz", allow_pickle=False) as f:
        s = {k: f[k] for k in f.files}
    sched = list(read(root, "schedule"))
    labels = conf["methods"]
    feeds = ("O", "OI", "MI", "M")
    need(len(sched) == len(conf["calendar"]) == 9, "Schedule")
    unique(sched, "segment year")
    for r in sched:
        check(r, **conf["calendar"][r["segment"] + "_" + r["year"] + ".npz"])
    tables = {}
    for k, length, identity in [
        ("coverage", 72, "feed"),
        ("scores", 288, "feed task"),
        ("contrasts", 6048, "feed task first second"),
        ("paths", 4032, "learner task first second"),
    ]:
        rows = tables[k] = list(read(root, k))
        need(len(rows) == length, k)
        unique(rows, "segment gate extra_hours " + identity)
    selected = []
    for j, tag in enumerate(("test_a", "test_b", "test_c")):
        data = {k[7:]: v for k, v in s.items() if k.startswith(tag + "_")}
        n = int(data["n"].sum())
        targets = data["events"].sum((0, 1))
        need(n == sum(int(row["scored"]) for row in sched if row["segment"] == tag), "Sample")
        for i, gate in enumerate((45, 1, 60)):
            for e, delay in enumerate((0, 3)):
                subsets = {
                    key: [
                        r
                        for r in rows
                        if (r["segment"], r["gate"], r["extra_hours"])
                        == (tag, str(gate), str(delay))
                    ]
                    for key, rows in tables.items()
                }
                need([len(v) for v in subsets.values()] == [4, 16, 336, 224], "Feed grid")
                for r in subsets["coverage"]:
                    k = feeds.index(r["feed"])
                    check(
                        r,
                        n=n,
                        **{
                            name: int(data[name][:, :, i, e, k].sum())
                            for name in ("observed", "empty", "complete")
                        },
                    )
                drawn, b, y = trial(data["loss"][:, :, i, e], data["n"], seed=SEED + 2 * j)
                obs = score(drawn)
                if i + e == 0:
                    selected.append(
                        obs[: R + 1, 3, labels.index("intact"), 0]
                        - obs[: R + 1, 3, labels.index("W"), 0]
                    )
                for r in subsets["scores"]:
                    f = feeds.index(r["feed"])
                    t = TASK.index(r["task"])
                    check(
                        r,
                        n=n,
                        positive=targets[t - 2] if t >= 2 else "",
                        **dict(zip(labels, obs[0, f, :, t])),
                    )
                for kind in ("contrasts", "paths"):
                    order = labels if kind == "contrasts" else feeds
                    memory = {}
                    for r in subsets[kind]:
                        ind = tuple(order.index(r[k]) for k in ("first", "second"))
                        need(ind[0] != ind[1], "Repeated control")
                        if ind not in memory:

                            def gap(z):
                                x, w = ind
                                return (
                                    z[:, :, x] - z[:, :, w]
                                    if kind == "contrasts"
                                    else z[:, x] - z[:, w]
                                )

                            memory[ind] = summary(gap(obs), gap(b), gap(y))
                        key = (
                            feeds.index(r["feed"])
                            if kind == "contrasts"
                            else labels.index(r["learner"])
                        )
                        paired(r, memory[ind], (key, TASK.index(r["task"])))
                        check(r, n=n)
    joined = np.asarray(selected).T
    cv, sd, lo, hi = simultaneous(joined)
    primary = list(read(root, "joint"))
    need(len(primary) == 3, "Transfer contrasts")
    unique(primary, "segment")
    for r in primary:
        k = ["test_a", "test_b", "test_c"].index(r["segment"])
        check(
            r,
            gate=45,
            extra_hours=0,
            feed="M",
            task="Dst",
            first="intact",
            second="W",
            delta=joined[0, k],
            sd=sd[k],
            critical=cv,
            low=lo[k],
            high=hi[k],
        )
    print("External inputs", CHECKS, flush=True)


def envelope(lower, upper):
    # The intersection of all the half intervals p*d_j <= r and
    # (1-p)*(-d_j) <= r is non-empty iff r exceeds every active pair value.
    def pair_value(x, y):
        valid = x[:, None] > 0
        opposite = y[None, :] < 0
        costs = np.divide(
            -x[:, None] * y[None, :],
            x[:, None] - y[None, :],
            out=np.zeros((4, 4)),
            where=valid & opposite,
        )
        return costs.max()

    bottom = pair_value(lower[0], upper[0])
    top = pair_value(upper[0], lower[0])
    lo = lower[1:].max()
    hi = upper[1:].max()
    return dict(
        constant_low=bottom,
        constant_high=top,
        rule_low=lo,
        rule_high=hi,
        margin_low=bottom - hi,
        margin_high=top - lo,
    )


def check_budget(rows, component, sim, uses, span, total):
    methods = ["D", "W", "equal", "pooled", "state"]
    count = 0
    for r in rows:
        if int(r["span"]) != span:
            continue
        i = PAIRS.index((int(r["old"]), int(r["new"])))
        j = TYPES.index(r["learner"])
        q = methods.index(r["policy"])
        where = (r["resample"], r["old"], r["new"], r["learner"], r["policy"], str(span))
        values = sim[:, i, j]
        old = values[:, 0]
        d = values[:, 1]
        w = values[:, 2]
        candidate = values[:, 1 + q]
        detail = np.stack((d - w, candidate - d, candidate - w), axis=1) / old[:, None, :]
        start = 1 if r["resample"] == "block" else 1 + R
        x = detail[start : start + R]
        need(len(x) == R and r["resample"] in ("block", "year"), "Resample")
        sd = np.sqrt(np.sum((x - x.mean(0)) ** 2, axis=0) / (R - 1))
        sd[x.min(0) == x.max(0)] = 0.0
        scale = np.where(sd > 0, sd, np.inf)
        z = detail[0]
        k = np.quantile((abs(x - z) / scale).reshape(len(x), -1).max(1), 0.95)
        low, high = z - k * sd, z + k * sd
        bounds = envelope(low, high)
        point = envelope(z, z)
        r0 = point["constant_low"]
        pos = max(z[0].max(), 0)
        neg = max(-z[0].min(), 0)
        p = (r0 / pos if pos else 1.0) if pos + neg else 0.5
        if pos > 0 and neg == 0:
            p = 0.0
        if len(detail) > 2 * R + 1:
            drop = [envelope(v, v)["margin_low"] for v in detail[2 * R + 1 :]]
            delete_min, delete_max = min(drop), max(drop)
        else:
            delete_min = delete_max = ""
        worst = "|".join(TASK[v] for v in np.flatnonzero(z[1:].max(0) == point["rule_low"]))
        check(
            r,
            n=total,
            p_D=uses[i, j, q],
            p_constant=p,
            constant=r0,
            rule=point["rule_low"],
            margin=point["margin_low"],
            worst=worst,
            critical=k,
            delete_min=delete_min,
            delete_max=delete_max,
            **bounds,
        )
        members = component.pop(where)
        need(len(members) == 12, "Incomplete components")
        for c in members:
            ind = ["D-W", "rule-D", "rule-W"].index(c["component"]), TASK.index(c["task"])
            check(c, n=total, value=z[ind], sd=sd[ind], low=low[ind], high=high[ind])
        count += 1
    need(count == 45 * (1 + int(len(sim) > R + 1)), "Budget count")


def frontier(a):
    base = a.data
    root = a.results / "frontier"
    stop = load(base / "panel" / "summary.json")["stop"]
    spans = names(1980, stop)
    margin = periods(root, "margins", spans)
    raw = periods(root, "components", spans)
    idx = ("year", "old", "new", "learner", "complete")
    probabilities = {
        tuple(r[k] for k in idx): [1.0, 0.0, 0.5, float(r["pooled"]), float(r["state"])]
        for r in read(base / "policy", "choices")
    }
    grid = np.zeros((stop - 1979, 14, 3, 3, 6, 4))
    sizes = np.zeros(grid.shape[:2], dtype=int)
    uses = np.zeros((stop - 1979, 3, 3, 5))
    for r in read(base / "panel", "cells"):
        y = int(r["year"]) - 1980
        if y < 0:
            continue
        o, h, b, n = [int(r[k]) for k in ("old", "new", "block", "n")]
        i = PAIRS.index((o, h))
        j = TYPES.index(r["learner"])
        t = TASK.index(r["task"])
        key = tuple(r[k] for k in idx)
        p = np.array(probabilities[key])
        d, w = map(float, (r["D"], r["W"]))
        grid[y, b, i, j, 0, t] += float(r["base"])
        grid[y, b, i, j, 1:, t] += p * d + (1 - p) * w
        if t == 0:
            uses[y, i, j] += p * n
        if i + j + t == 0:
            sizes[y, b] += n
    for name, (start, end) in spans.items():
        sl = slice(start - 1980, end - 1979)
        fields = "resample old new learner policy span"
        unique(margin[name], fields)
        unique(raw[name], fields + " component task")
        components = {}
        for r in raw[name]:
            key = tuple(r[k] for k in fields.split())
            components.setdefault(key, []).append(r)
        need(len(margin[name]) == len(components), "Budget rows")
        total = int(sizes[sl].sum())
        for width in [28, 56] if name == "1980-2025" else [28]:
            sims = trial(grid[sl], sizes[sl], width)[0]
            check_budget(margin[name], components, sims, uses[sl].sum(0) / total, width, total)
        need(not components, "Unknown entries")
    print("Policy margins", CHECKS, flush=True)


def families(a):
    src = a.data / "families"
    report = a.results / "families"
    cfg = load(src / "families.json")
    with np.load(src / "families.npz", allow_pickle=False) as f:
        s = {k: f[k] for k in f.files}
    labels = cfg["methods"]
    methods = cfg["models"]
    need(methods == list(TYPES[:3]) and len(labels) == 16, "Learner order")
    all_tables = {}
    for item, limit, k in [
        ("scores", 864, ""),
        ("joint", 18, ""),
        ("variance", 2592, "scheme"),
        ("changes", 17280, "first second"),
    ]:
        rows = list(read(report, item))
        need(len(rows) == limit, "Spread " + item)
        unique(rows, "segment gate extra_hours feed learner task " + k)
        all_tables[item] = rows
    forecasts = {}
    for j, tag in enumerate(("test_a", "test_b", "test_c")):
        counts = s[tag + "_n"]
        n = int(counts.sum())
        for g, gate in enumerate((45, 1, 60)):
            for h, lag in enumerate((0, 3)):
                cost = s[tag + "_loss"][:, :, g, h]
                draws, b, y = trial(cost, counts, seed=SEED + 2 * j)
                perf = score(draws)
                tables = {
                    k: [
                        r
                        for r in rows
                        if (r["segment"], r["gate"], r["extra_hours"]) == (tag, str(gate), str(lag))
                    ]
                    for k, rows in all_tables.items()
                }
                need(
                    len(tables["changes"]) == 960
                    and len(tables["variance"]) == 144
                    and len(tables["scores"]) == 48,
                    "Segment rows",
                )

                def lookup(r):
                    return (
                        ("O", "OI", "MI", "M").index(r["feed"]),
                        methods.index(r["learner"]),
                        TASK.index(r["task"]),
                    )

                for r in tables["scores"]:
                    u, v, t = lookup(r)
                    check(r, n=n, **dict(zip(labels, perf[0, u, v, :, t])))
                for r in tables["variance"]:
                    u, v, t = lookup(r)
                    index = [labels.index(r["scheme"] + str(seed)) for seed in (11, 37, 71)]
                    avg = draws[0, u, v, index, t].sum() / 3.0
                    fitted = draws[0, u, v, labels.index(r["scheme"]), t]
                    expected = 0.0 if v < 2 and r["scheme"] == "plain" else max(0.0, avg - fitted)
                    check(r, n=n, mean_loss=avg, ensemble_loss=fitted, variance=expected)
                memory = {}
                for r in tables["changes"]:
                    pair = tuple(labels.index(r[q]) for q in ("first", "second"))
                    if pair not in memory:
                        x, w = pair
                        memory[pair] = summary(*[v[..., x, :] - v[..., w, :] for v in (perf, b, y)])
                    check(r, n=n)
                    paired(r, memory[pair], lookup(r))
                for r in tables["joint"]:
                    u, v, t = lookup(r)
                    need(
                        u in (0, 3)
                        and t == g == h == 0
                        and r["first"] == "intact"
                        and r["second"] == "plain",
                        "Joint identity",
                    )
                    check(r, n=n)
                    forecasts[tag, u, v] = perf[: R + 1, u, v, 10, t] - perf[: R + 1, u, v, 9, t]
                del draws, perf
    need(len(forecasts) == 18, "Size")
    joint = np.asarray(list(forecasts.values())).T
    cv, sd, lo, hi = simultaneous(joint)
    for r in all_tables["joint"]:
        k = list(forecasts).index(
            (r["segment"], 0 if r["feed"] == "O" else 3, methods.index(r["learner"]))
        )
        check(r, delta=joint[0, k], sd=sd[k], critical=cv, low=lo[k], high=hi[k])
    print("Learner stress", CHECKS, flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("data", "results", "out"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    transfers(a)
    frontier(a)
    families(a)
    with a.out.open("x", encoding="ascii", newline="\n") as f:
        f.write(
            json.dumps(dict(code=sha(Path(__file__)), checked=CHECKS), sort_keys=True, indent=2)
            + "\n"
        )


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
