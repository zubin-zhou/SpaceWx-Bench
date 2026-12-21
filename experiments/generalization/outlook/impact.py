"""Score the locked daily maxima and irreversible action rules, including every cost cell."""

import argparse
from collections import defaultdict
from functools import lru_cache
from itertools import product
from pathlib import Path
import numpy as np

from deadlines import DATES, LEADS, POLICIES, RULES, make
from policies import (
    COSTS,
    DECAYS,
    PERIODS,
    TASKS,
    calendar,
    choices,
    actions,
    counts,
    observations,
    stats,
    regions,
    POINT,
    coefficients,
    residual,
)
from weekly import need, write_csv

SEED = 141272
B = 10000


def fmt(x):
    return format(float(x), ".12g")


@lru_cache(maxsize=3)
def draws(period):
    days = [DATES[i] for i in PERIODS[period]]
    year = np.array([d.year for d in days])
    labels = [100 * d.year + (d.timetuple().tm_yday - 1) // 28 for d in days]
    blocks, ix = np.unique(labels, return_inverse=True)
    m = len(blocks)
    copies = np.random.default_rng(SEED).multinomial(m, np.full(m, 1 / m), size=B)
    return year, ix, copies.astype(float)


def summarize(period, changes, mask, scale):
    year, ix, copies = draws(period)
    val = np.asarray(changes, dtype=np.int64)
    keep = np.asarray(mask, dtype=bool)
    need(val.shape == keep.shape == year.shape, "Interval shape")
    val = np.where(keep, val, 0)
    dx = np.bincount(ix, weights=val)
    dn = np.bincount(ix, weights=keep)
    n = int(keep.sum())
    total = int(val.sum())
    byblock = int(np.count_nonzero(dx))
    delta = fmt(total / (scale * n)) if n else ""
    # Integer products below 2**53 on this calendar.
    sx = copies @ dx
    sn = copies @ dn
    valid = sn > 0
    lo = hi = ""
    if byblock >= 2 and valid.sum() * 20 >= 19 * B:
        q = np.quantile(sx[valid] / (scale * sn[valid]), [0.025, 0.975])
        lo, hi = map(fmt, q)
    out = dict(
        n=n,
        raw_delta=total,
        divisor=scale,
        delta=delta,
        blocks=len(dx),
        active_blocks=byblock,
        valid_draws=int(valid.sum()),
        low=lo,
        high=hi,
    )
    for tag, labels in [("block", ix), ("year", year)]:
        leave = []
        for u in np.unique(labels):
            select = keep & (labels != u)
            if np.any(select):
                leave.append(val[select].sum() / (scale * select.sum()))
        out.update(
            {
                tag + "_min": fmt(min(leave)) if leave else "",
                tag + "_max": fmt(max(leave)) if leave else "",
                tag + "_ties": sum(x == 0 for x in leave),
                tag + "_opposite": sum(x * total < 0 for x in leave),
            }
        )
    return out


def timing(records, period, panels, out):
    index = PERIODS[period]
    for j, h in enumerate(LEADS):
        traces = [records[i][j] for i in index]
        for key in (*RULES, "short"):
            age = [int(r[key + "_age_s"]) for r in traces if r[key + "_file"]]
            chans = ("weekly",) if key != "short" else ("evening", "twice")
            tag = "short" if key == "short" else "weekly"
            out["timing"].append(
                dict(
                    period=period,
                    lead_h=h,
                    source=key,
                    days=len(index),
                    direct=len(age),
                    oldest_s=max(age) if age else "",
                    youngest_s=min(age) if age else "",
                    age_s_sum=sum(age),
                    changed_at_print=sum(int(r[tag + "_print_changes"]) for r in traces)
                    if key != "first"
                    else "",
                    too_soon_at_print=sum(int(r[tag + "_print_too_soon"]) for r in traces)
                    if key != "first"
                    else "",
                    copy_diff=sum(r["latest_file"] != r["first_file"] for r in traces)
                    if key == "first"
                    else "",
                    value_diff=sum(r["latest_thirds"] != r["first_thirds"] for r in traces)
                    if key == "first"
                    else "",
                )
            )
            need(
                len(age) == sum(panels["latest"][i]["combined"][j].source in chans for i in index)
                if key == "short"
                else True,
                "Product priority",
            )


def accuracy(period, keys, pred, y, out):
    for j, lead in enumerate(LEADS):
        current = [r["combined"][j] for r in pred]
        for policy in POLICIES:
            forecasts = [r[policy][j] for r in pred]
            for support in ("service", "direct"):
                paired = support == "direct"
                s = stats(forecasts, y, paired)
                picks = [f for f in forecasts if not paired or f.direct]
                ages = [f.age for f in picks if f.age >= 0]
                bysource = {
                    c: sum(f.source == c for f in picks)
                    for c in ("weekly", "evening", "twice", "constant", "backup")
                }
                need(sum(bysource.values()) == s["n"], "Source coverage")
                out["daily"].append(
                    dict(
                        **keys,
                        lead_h=lead,
                        policy=policy,
                        support=support,
                        **s,
                        **bysource,
                        age_n=len(ages),
                        age_s_sum=sum(ages),
                        age_s_max=max(ages) if ages else "",
                    )
                )
        compare = {name: [p[name][j] for p in pred] for name in POLICIES if name != "combined"}
        if j:
            compare["previous"] = [p["combined"][j - 1] for p in pred]
        for name, ref in compare.items():
            a = np.array([q.value for q in current])
            b = np.array([q.value for q in ref])
            src = np.array(
                [
                    p.file != q.file or p.source != q.source
                    for p, q in zip(current, ref, strict=True)
                ]
            )
            both = np.array([p.direct and q.direct for p, q in zip(current, ref, strict=True)])
            for support in ("service", "paired"):
                keep = both if support == "paired" else np.ones(len(y), bool)
                change = summarize(period, abs(a - y) - abs(b - y), keep, 3)
                out["deltas"].append(
                    dict(
                        **keys,
                        lead_h=lead,
                        reference=name,
                        support=support,
                        source_only=int((keep & src & (a == b)).sum()),
                        source_changes=int((keep & src).sum()),
                        values=int((keep & (a != b)).sum()),
                        alarms=int((keep & ((a >= 15) != (b >= 15))).sum()),
                        hit_delta=int(
                            (keep & (a >= 15) & (y >= 15)).sum()
                            - (keep & (b >= 15) & (y >= 15)).sum()
                        ),
                        false_delta=int(
                            (keep & (a >= 15) & (y < 15)).sum()
                            - (keep & (b >= 15) & (y < 15)).sum()
                        ),
                        **change,
                    )
                )


def all_patterns(keys, pred, y, act, out):
    for bits in product((False, True), repeat=3):
        ids = [j for j, r in enumerate(pred) if tuple(q.positive for q in r["combined"]) == bits]

        def same(q, i, k):
            return bool(q[i].file and q[i].file == q[k].file)

        lines = [pred[i]["combined"] for i in ids]
        out["patterns"].append(
            dict(
                **keys,
                positives="".join(str(int(b)) for b in bits),
                n=len(ids),
                events=int((y[ids] >= 15).sum()),
                same72_48=sum(same(x, 0, 1) for x in lines),
                same48_24=sum(same(x, 1, 2) for x in lines),
                same72_24=sum(same(x, 0, 2) for x in lines),
                changed_distinct=sum(act["repeat"][i] != act["distinct"][i] for i in ids),
                changed_edition=sum(act["distinct"][i] != act["edition"][i] for i in ids),
            )
        )


def effect(keys, act, y, out):
    old = act["first48"]
    new = act["first72"]
    need(np.all((new == 72) | (new == old)), "Changed later action")
    row = dict(**keys, n=len(y), unchanged=int((new == old).sum()))
    for h in (0, 48, 24):
        for case, mask in (("event", y >= 15), ("quiet", y < 15)):
            row[f"from{h}_{case}"] = int(((new == 72) & (old == h) & mask).sum())
    need(
        row["unchanged"] + sum(v for k, v in row.items() if k.startswith("from")) == len(y),
        "Gain counts",
    )
    out["early"].append(row)


def action_losses(period, keys, pred, y, out):
    decisions = [actions(e["combined"], e["short"]) for e in pred]
    act = {p: np.array([r[p] for r in decisions]) for p in decisions[0]}
    all_patterns(keys, pred, y, act, out)
    effect(keys, act, y, out)
    totals = {p: counts(a.tolist(), y.tolist()) for p, a in act.items()}
    area = regions(totals)
    for p, u in totals.items():
        out["actions"].append(
            dict(
                **keys,
                rule=p,
                **u,
                **area[p],
                cost_per_day=fmt(residual(coefficients(u), POINT) / (2 * len(y))),
            )
        )
    for c, d in product(COSTS, DECAYS):
        loss = {}
        for p, due in act.items():
            unit = (
                20 * ((due == 0) & (y >= 15))
                + int(20 * c) * (due > 0)
                + int(10 * d) * ((y >= 15) * ((due == 48).astype(int) + 2 * (due == 24)))
            )
            need(
                int(unit.sum()) == 10 * residual(coefficients(totals[p]), (c, d)),
                "Loss decomposition",
            )
            loss[p] = unit
        for a, b in [
            *((p, "first48") for p in act),
            ("distinct", "repeat"),
            ("edition", "distinct"),
        ]:
            out["losses"].append(
                dict(
                    **keys,
                    c=str(c),
                    d=str(d),
                    rule=a,
                    reference=b,
                    cost_per_day=fmt(loss[a].sum() / (20 * len(y))),
                    **summarize(period, loss[a] - loss[b], np.ones(len(y), bool), 20),
                )
            )


def run(root):
    root.mkdir(exist_ok=False, parents=True)
    file = root / "decisions.csv"
    write_csv(file, make())
    rows = calendar(file)
    panels = {tag: [choices(r, tag) for r in rows] for tag in RULES}
    labels = observations()
    out = defaultdict(list)
    for period, ids in PERIODS.items():
        timing(rows, period, panels, out)
        for rule, source in TASKS:
            pred = [panels[rule][i] for i in ids]
            y = np.array(labels[source])[list(ids)]
            keys = dict(period=period, version=rule, truth=source)
            accuracy(period, keys, pred, y, out)
            action_losses(period, keys, pred, y, out)
    for name, lines in out.items():
        write_csv(root / (name + ".csv"), lines)
        print(name, len(lines))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory", type=Path)
    run(p.parse_args().directory)
