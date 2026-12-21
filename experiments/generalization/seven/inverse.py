"""Bounds from a surviving daily forecast. A sensitivity analysis, never a replacement forecast."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import numpy as np

from coherence import analyze, AP
from links import read
from timeline import DAYS, EVENING, TWICE, TIMES, choose, forecasts, outcomes, seconds
from pair import csv_rows, require


def decisions():
    """All routing before verification. Keep every forecast day, including late and missing."""
    source = forecasts()
    summaries = {
        (r["source"], r["nominal"]): r
        for r in read("../dispatch/data/noaa.csv")
        if r["state"] == "ok" and r["source"] in ("RSGA", "daypre")
    }
    available = {}
    for k in EVENING:
        cap = TIMES[k] + 30 * 60
        available[k] = choose(source["kp"], source["header"], cap, [j for j in TWICE if j < k], 6)
    roster = []
    for e in read("evening.csv"):
        key = e["target_date"]
        d = (type(DAYS[0]).fromisoformat(key) - DAYS[0]).days
        lag = int(e["days"])
        k = 3 * (3 - lag)
        slot = e["nominal_utc"][:10]
        ready = source["header"][d, k] <= TIMES[k] + 1800
        found = source["kp"][d, k, 0] >= 0
        require(found == (e["state"] == "ok"), key)
        refs = {}
        for m in ("daypre", "RSGA"):
            r = summaries.get((m, slot))
            if r:
                timely = seconds(r["issued_utc"], DAYS[d]) <= TIMES[k] + 1800
                refs[m] = (int(r["day" + str(lag)]), bool(timely))
        roster.append(
            dict(
                target=key,
                day=d,
                period="2023-25" if key < "2026" else "2026",
                issue=slot,
                lag=lag,
                found=bool(found),
                timely=bool(ready),
                evening=source["kp"][d, k],
                base=available[k][0][d],
                base_slot=int(available[k][1][d]),
                refs=refs,
            )
        )
    require(len(roster) == 4107, "Calendar coverage")
    return roster


def cases(roster):
    """Compare concealed and truly missing paths without modifying availability."""
    y, _ = outcomes()
    lines = []
    keys = {}
    for q in roster:
        truth = y[q["day"]]
        base = int(abs(truth - q["base"]).sum())
        true = int(abs(truth - q["evening"]).sum()) if q["found"] else None
        q["current_gap"] = true - base if q["timely"] else 0
        for src, (a, ready) in q["refs"].items():
            if src == "RSGA" and not q["found"]:
                continue
            index = (q["day"], a)
            keys[index] = None
            desc = dict(
                period=q["period"],
                issue=q["issue"],
                target=q["target"],
                lag=q["lag"],
                study=("missing" if not q["found"] else src),
                daily=a,
                proxy_by_2230=int(ready),
                evening_by_2230=int(q["timely"]),
                base_slot=q["base_slot"],
                base=base,
            )
            if true is not None:
                desc.update(
                    observed=true,
                    alarm_count=int((q["evening"] >= 15).sum()),
                    coherent=int((AP[q["evening"]].sum() + 4) // 8 == a),
                )
            lines.append((index, q, desc))
    require(
        Counter(x[2]["study"] for x in lines) == dict(daypre=2568, RSGA=3216, missing=108),
        "Linked counts",
    )
    bounds = analyze([(a, y[d]) for d, a in keys])
    lookup = dict(zip(keys, bounds, strict=True))
    out = []
    for index, q, item in lines:
        v = lookup[index]
        if item["study"] == "missing" and item["proxy_by_2230"]:
            q["change"] = (
                v["lo"] - item["base"],
                v["hi"] - item["base"],
                -item["base"],
                v["unconstrained_hi"] - item["base"],
            )
        if item["study"] != "missing":
            loss = item["observed"]
            alarms = item["alarm_count"]
            fits = v["lo"] <= loss <= v["hi"]
            ok = v["alarm_lo"] <= alarms <= v["alarm_hi"]
            require(not item["coherent"] or (fits and ok), "Constrained path outside bounds")
            item.update(
                loss_inside=int(fits),
                alarms_inside=int(ok),
                false_order=int(
                    (v["hi"] < item["base"] <= loss) or (v["lo"] > item["base"] >= loss)
                ),
            )
        out.append({**item, **v})
    return out


def summary(rows):
    n = len(rows)
    agg = lambda u: sum(r[u] for r in rows)
    g = lambda key: (agg(key) - agg("base")) / (24 * n)
    v = dict(
        n=n,
        files=len({r["issue"] for r in rows}),
        min_paths=min(r["paths"] for r in rows),
        median_paths=median(r["paths"] for r in rows),
        max_paths=max(r["paths"] for r in rows),
        unique=sum(r["paths"] == 1 for r in rows),
        alarm_yes=sum(r["alarm_lo"] >= 1 for r in rows),
        alarm_no=sum(r["alarm_hi"] == 0 for r in rows),
        fixed_alarms=sum(r["alarm_lo"] == r["alarm_hi"] for r in rows),
        unconstrained_lo=-agg("base") / (24 * n),
        unconstrained_hi=g("unconstrained_hi"),
        box_lo=g("box_lo"),
        box_hi=g("box_hi"),
        lo=g("lo"),
        hi=g("hi"),
        box_ordered=sum(r["box_lo"] > r["base"] or r["box_hi"] < r["base"] for r in rows),
        better=sum(r["hi"] < r["base"] for r in rows),
        worse=sum(r["lo"] > r["base"] for r in rows),
    )
    margins = [max(r["base"] - r["hi"], r["lo"] - r["base"]) for r in rows]
    v["ordered_targets"] = len({r["target"] for r, d in zip(rows, margins, strict=True) if d > 0})
    v["ordered_files"] = len({r["issue"] for r, d in zip(rows, margins, strict=True) if d > 0})
    for bound in (1, 3, 8):
        v[f"beyond_{bound}"] = sum(d > bound for d in margins)
    for key in ("coherent", "loss_inside", "alarms_inside", "false_order"):
        if key in rows[0]:
            v[key] = agg(key)
    if "observed" in rows[0]:
        v["delta"] = g("observed")
        v["false_tie"] = sum(r["false_order"] and r["observed"] == r["base"] for r in rows)
        v["false_reversed"] = v["false_order"] - v["false_tie"]
    return v


def by_group(rows, group):
    for name in ("2023-25", "2026", "combined"):
        for lag in (3, 2, 1, "all"):
            selected = [
                q
                for q in rows
                if (lag == "all" or lag == q["lag"]) and (name == "combined" or q["period"] == name)
            ]
            base = dict(period=name, lag=lag)
            if group:
                support = Counter((q["issue"], q["target"]) for q in selected)
                for src in ("daypre", "RSGA", "missing", "paired_daypre", "paired_RSGA"):
                    r = [
                        q
                        for q in selected
                        if q["study"] == src.removeprefix("paired_")
                        and (not src.startswith("paired_") or support[q["issue"], q["target"]] == 2)
                    ]
                    yield dict(**base, study=src, **(summary(r) if r else dict(n=0, files=0)))
            else:
                yield from sensitivity(selected, base)


def sensitivity(selected, meta):
    # Each file has one availability status, and possibly three daily constraints.
    ref = sum(q["current_gap"] for q in selected)
    total = len(selected) * 24
    changes = defaultdict(lambda: np.zeros(4, dtype="int64"))
    for q in selected:
        if "change" in q:
            changes[q["issue"]] += q["change"]
    n = len(changes)
    p = dict(
        **meta,
        days=len(selected),
        files=n,
        gaps=sum("change" in q for q in selected),
        original=ref / total,
    )
    a = np.array(list(changes.values()), dtype="int64").reshape(-1, 4)
    require(
        (a[:, 0] <= a[:, 1]).all() and (a[:, 2] <= a[:, 0]).all() and (a[:, 3] >= a[:, 1]).all(),
        "Nested bounds",
    )
    for allow_miss in (0, 1):
        low = a[:, 0] if not allow_miss else np.minimum(a[:, 0], 0)
        high = a[:, 1] if not allow_miss else np.maximum(a[:, 1], 0)
        # Each of the k exceptional files can have any legal vector per target.
        improve = np.r_[0, np.cumsum(np.sort(low - a[:, 2])[::-1])]
        worsen = np.r_[0, np.cumsum(np.sort(a[:, 3] - high)[::-1])]
        for k in range(n + 1):
            lo = ref + int(low.sum() - improve[k])
            hi = ref + int(high.sum() + worsen[k])
            yield dict(
                **p,
                allow_nonarrival=allow_miss,
                unrestricted_files=k,
                lower=lo / total,
                upper=hi / total,
                lower_sum=lo,
                upper_sum=hi,
                scale=total,
            )


def run(out):
    r = decisions()
    rows = cases(r)
    out.mkdir(parents=True, exist_ok=False)
    csv_rows(out / "paths.csv", rows)
    csv_rows(out / "panels.csv", list(by_group(rows, True)))
    csv_rows(out / "service.csv", list(by_group(r, False)))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    run(p.parse_args().out)
