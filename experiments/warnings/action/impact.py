"""The switch decision, deletion checks and the value of linked files."""

from datetime import date, datetime, timedelta
from math import ceil

import numpy as np
from bands import block_plan, labels_for, resample, simultaneous
from bundle import RULES, cancelled, summary
from choose import PCT, issued
from common import DAY, HOURS, money, need, read, save, write
from fit import LEVEL, MODELS, TEN, labels, reports

PAIRS = (
    ("H", "H_plus"),
    ("G", "G_plus"),
    ("x", "f"),
    ("x", "half"),
    ("x", "H_plus"),
    ("x", "G_plus"),
    ("x", "direction"),
)
THRESHOLDS = (0, 1, 2, 5, 10, 20, 40)


def records(groups, truth):
    for d, doc in groups.items():
        loss = {}
        for h, r in doc.items():
            y = truth[r["target"]][0] * LEVEL
            loss[h] = {a: abs(int(r[a]) - y) for a in set(MODELS + ("x", "half", "f", "direction"))}
        first = next(iter(doc.values()))
        pair = bool(int(first["pair"]))

        def gain(h, a, b):
            return loss[h][a] - loss[h][b] if h in doc else 0

        rows = [tuple(gain(h, a, b) for h in HOURS) for a, b in PAIRS]
        vector = [gain(int(j[1:]), j[0], j[0] + "_plus") for j in TEN]
        x = int(first["x"]) // LEVEL if pair else None
        key = d.replace("-", "") + "RSGA-" + first["doc"][:16] if pair else ""
        need(pair or not any(vector) and not any(map(any, rows)), "Unpaired")
        yield dict(
            day=d,
            N=len(doc),
            leads=list(doc),
            pair=pair,
            key=key,
            flux=x,
            doc=first["doc"],
            rows=rows,
            ten=vector,
        )


def verify_cap(data, forecasts):
    current = reports(data, "recent")
    delta = timedelta(seconds=3542)
    total = 0
    least = 10**8
    # The same older reports remain usable at each later decision. Verify
    # every tested lag including fallback, rotation and same-target vintages.
    for r in read(forecasts / "recent_times.csv"):
        if r["target"][:4] < "2024":
            continue
        d = date.fromisoformat(r["decision"])
        t = date.fromisoformat(r["target"])
        clock = datetime.fromisoformat(str(d) + "T23:00:00Z")
        for origin in [d - j * DAY for j in range(1, 8)] + [t - j * DAY for j in (27, 54)]:
            if origin in current:
                start = datetime.fromisoformat(current[origin][0])
                need(not (start <= clock < start + delta), "A lag can miss under this cap")
                if start <= clock:
                    least = min(least, int((clock - start).total_seconds()))
                    total += 1
        if r["pair"] == "1":
            start = datetime.fromisoformat(current[d][0])
            need(start <= clock < start + delta, "Cap too small")
            need(start + delta <= clock + DAY, "Persistent miss")
    return dict(seconds=3542, eligible_lag_reuses=total, smallest_lag_slack_seconds=least)


def panels(data, forecasts):
    truth = labels(data)
    return {s: list(records(tab, truth)) for s, tab in issued(forecasts).items()}


def tag(pair):
    return pair[0] + "-to-" + pair[1]


def rowset(panel, i):
    return [v["rows"][i] for v in panel if v["pair"]]


def front(panel, i=0):
    n = sum(v["N"] for v in panel)
    exposed = rowset(panel, i)
    total = sum(map(sum, exposed))
    info, seq = summary(total, exposed)
    den = n * LEVEL
    return (
        dict(
            keys=n,
            days=len(panel),
            **{
                k: (money(v, den) if k in ("gap", "nominal") or k.endswith("_worst") else v)
                for k, v in info.items()
            },
        ),
        seq,
        den,
    )


def subsets(kind, panel, groups, truth):
    yield "all", "all", panel
    yield "remove", "partial_or_unpaired", [v for v in panel if v["N"] == 3 and v["pair"]]
    # Cross-year coverage. Cases are counted by the target, not the issue day.
    for y in sorted(set(r["target"][:4] for g in groups.values() for r in g.values())):
        for name, keep in [("year", True), ("omit_year", False)]:
            selected = {
                d: {h: r for h, r in g.items() if (r["target"][:4] == y) == keep}
                for d, g in groups.items()
            }
            yield name, y, list(records({d: g for d, g in selected.items() if g}, truth))

    def level(v):
        x = v["flux"]
        return (
            "missing" if x is None else "below100" if x < 100 else "100-149" if x < 150 else "150+"
        )

    for k in ["below100", "100-149", "150+", "missing"]:
        yield "flux", k, [v for v in panel if level(v) == k]
    x = sorted((v["flux"] for v in panel if v["pair"]), reverse=True)
    edge = x[ceil(len(x) / 100) - 1]
    yield "omit_high", str(edge), [v for v in panel if not v["pair"] or v["flux"] < edge]


def omission(panel):
    days = [v["day"] for v in panel]
    for w in (28, 56):
        # Primary blocks follow calendar reset. Also retain the older merged
        # opening stub convention for each width.
        for mode in ("primary", "merged"):
            key = labels_for(days, w)
            if mode == "merged":
                key = [(a, -1 if a == days[0][:4] else j) for a, j in key]
            for g in sorted(set(key)):
                dropped = [d for d, j in zip(days, key) if j == g]
                yield w, mode, dropped[0], dropped[-1], [v for v, j in zip(panel, key) if j != g]


def service(data, forecasts, all_panels, out):
    groups = issued(forecasts)
    truth = labels(data)
    summaries = []
    curves = []
    omitted = []
    totals = []
    by_day = []
    for kind, panel in all_panels.items():
        for v in panel:
            gain = v["rows"][0]
            by_day.append(
                dict(
                    clock=kind,
                    decision=v["day"],
                    file=v["key"],
                    keys=v["N"],
                    paired=int(v["pair"]),
                    measured=v["flux"],
                    **{
                        "gain" + str(h): money(x, LEVEL, 10) if h in v["leads"] else ""
                        for h, x in zip(HOURS, gain)
                    },
                    pooled_sum=money(sum(gain), LEVEL, 10),
                    cancellation=money(cancelled(gain), LEVEL, 10),
                )
            )
        for name, case, sub in subsets(kind, panel, groups[kind], truth):
            if not sub:
                totals.append(dict(clock=kind, axis=name, value=case, days=0))
                continue
            for i, pair in enumerate(PAIRS):
                if name not in ("all", "year", "omit_year") and i:
                    continue
                info, seq, den = front(sub, i)
                short = dict(clock=kind, change=tag(pair), axis=name, value=case)
                summaries.append(dict(**short, **info))
                if name in ("all", "remove") or i == 0 and name in ("year", "omit_year"):
                    for k in range(info["files"] + 1):
                        curves.append(
                            dict(**short, k=k, **{a: money(seq[a][k], den) for a in RULES})
                        )
        for width, mode, lo, hi, sub in omission(panel):
            info, seq, den = front(sub)
            omitted.append(
                dict(clock=kind, mode=mode, width=width, drop_first=lo, drop_last=hi, **info)
            )
    write(out / "gains.csv", summaries)
    write(out / "daily.csv", by_day)
    write(out / "curves.csv", curves)
    write(out / "leave-block.csv", omitted)
    save(out / "coverage.json", dict(older_reuse=verify_cap(data, forecasts), empty_strata=totals))


def plans(all_panels, width):
    plans = {}
    for kind, panel in all_panels.items():
        days = [v["day"] for v in panel]
        # The two recent clocks use identical bootstrap draws.
        plans[kind] = block_plan(days, width, 72100 + width + 100 * int(kind == "earlier"))
    return plans


def sensitivity(panels, out):
    for width in (28, 56):
        plan = plans(panels, width)
        base, grid = [], []
        for kind, panel in panels.items():
            n = np.array([v["N"] for v in panel], np.int64)
            exposed = np.array([int(v["pair"]) for v in panel], np.int64)
            pop = n.sum() * LEVEL
            den = resample(n, plan[kind]) * LEVEL
            need(min(den) > 0, "Empty draw")

            def add(table, key, a):
                table.append(
                    (dict(clock=kind, **key), int(a.sum()) / pop, resample(a, plan[kind]) / den)
                )

            for i, pair in enumerate(PAIRS):
                v = np.array([r["rows"][i] for r in panel], np.int64)
                gain = v.sum(1)
                gap = np.minimum(np.maximum(v, 0).sum(1), np.maximum(-v, 0).sum(1))
                for name, seq in [("gain", gain), ("gap", gap)]:
                    add(base, dict(change=tag(pair), measure=name), seq)
                if i == 0:
                    for pct in PCT[1:]:
                        for t in THRESHOLDS:
                            margin = (
                                gain
                                - np.maximum(gain - t * LEVEL, 0)
                                - exposed * (pct * t * (LEVEL // 100))
                            )
                            add(grid, dict(pct=pct, threshold=t), margin)
        need(len(base) == 42 and len(grid) == 105, "Families")
        simultaneous(out, "gains-", width, *zip(*base))
        simultaneous(out, "certificate-", width, *zip(*grid))
