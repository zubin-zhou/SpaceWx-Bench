"""Information lost by retaining only unlinked lead-specific paired losses."""

from collections import defaultdict
from datetime import date
from itertools import product

from bundle import first, sweep
from common import HOURS, money, need, read, write
from fit import LEVEL, MODELS, labels, reports, sample
from impact import PAIRS, tag

SCOPES = ("all", "year", "month", "28", "56")


def label(d, scope):
    if scope == "all":
        return 0
    if scope == "month":
        return d[:7]
    if scope == "year":
        return d[:4]
    return d[:4], (date.fromisoformat(d).timetuple().tm_yday - 1) // int(scope)


def couple(values):
    # Sorting paired observations by their loss difference leaves both
    # paired losses in the same order within a lead. Only differences matter.
    return list(zip(*(sorted(col, reverse=True) for col in zip(*values, strict=True)), strict=True))


def roster(panels, out):
    rows = []
    audit = []
    for k, panel in panels.items():
        full = [g for g in panel if g["N"] == 3 and g["pair"]]
        for i, pair in enumerate(PAIRS):
            gains = [t["rows"][i] for t in full]
            n = len(full)
            total = sum(map(sum, gains))
            observed = sweep(total, gains)
            real = observed["file"]
            apart = observed["per_lead"]
            for scope in SCOPES:
                groups = defaultdict(list)
                for r in full:
                    groups[label(r["day"], scope)].append(r["rows"][i])
                ranked = []
                for vals in groups.values():
                    a = couple(vals)
                    need(
                        all(sorted(x) == sorted(y) for x, y in zip(zip(*vals), zip(*a))),
                        "Marginal distributions",
                    )
                    ranked += a
                low = sweep(total, ranked)["file"]
                need(all(u <= v <= w for u, v, w in zip(apart, low, real)), "Anonymous range")
                if scope == "month":
                    for budget, (given, anonymous, separate) in enumerate(zip(real, low, apart)):
                        audit.append(
                            dict(
                                clock=k,
                                change=tag(pair),
                                k=budget,
                                files=n,
                                linked=money(given, 3 * n * LEVEL),
                                anonymous=money(anonymous, 3 * n * LEVEL),
                                per_lead=money(separate, 3 * n * LEVEL),
                                discrepancy=int(anonymous <= 0 < given),
                            )
                        )
                if scope == "all":
                    first_saturation = min(sum(x > 0 for x in col) for col in zip(*gains))
                    need(
                        low[: first_saturation + 1] == apart[: first_saturation + 1],
                        "Common positive ranks",
                    )
                rows.append(
                    dict(
                        clock=k,
                        change=tag(pair),
                        group=scope,
                        groups=len(groups),
                        files=n,
                        nominal=money(total, 3 * n * LEVEL),
                        given_erase=first(real),
                        anonymous_erase=first(low),
                        per_lead=first(apart),
                        given_reverse=first(real, True),
                        anonymous_reverse=first(low, True),
                        sign_conflicts=sum(v <= 0 < w for v, w in zip(low, real)),
                        max_difference=money(max(w - v for v, w in zip(low, real)), 3 * n * LEVEL),
                        gap_full=money(real[-1] - low[-1], 3 * n * LEVEL),
                        remaining=money(low[-1] - apart[-1], 3 * n * LEVEL),
                    )
                )
    write(out / "links.csv", rows)
    write(out / "month.csv", audit)


def clock_effect(data, forecasts, out):
    q = {}
    book = []
    truth = labels(data)
    for k in ("recent", "printed"):
        reports_by_day = reports(data, k)
        for r in read(forecasts / (k + "_times.csv")):
            key = r["target"], int(r["lead"])
            _, x = sample(reports_by_day, date.fromisoformat(key[0]), key[1])
            if k == "recent":
                q[key] = (r, x)
            else:
                y, features = q[key]
                change = "pair" if r["doc"] != y["doc"] else "vector" if features != x else "same"
                q[key] = change
                if change != "same":
                    book.append(
                        dict(
                            target=key[0],
                            lead=key[1],
                            decision=r["decision"],
                            change=change,
                            original=y["doc"],
                            alternative=r["doc"],
                        )
                    )
    write(out / "changed-inputs.csv", book)
    d = defaultdict(dict)
    for a in read(forecasts / "issued.csv"):
        if a["clock"] in ("recent", "printed"):
            key = a["target"], int(a["lead"])
            d[key][a["clock"]] = a
    rows = []
    for h, m, period in product(
        HOURS, ("x", "f", "direction") + MODELS, ("2024", "2025", "2026", "all")
    ):
        cells = {"pair": 0, "vector": 0, "same": 0}
        size = []
        loss = []
        for key, v in d.items():
            if key[1] != h or not (period == "all" or key[0].startswith(period)):
                continue
            old, new = int(v["recent"][m]), int(v["printed"][m])
            if abs(old - new) > 1:
                cells[q[key]] += 1
            size.append(abs(old - new))
            y = truth[key[0]][0] * LEVEL
            loss.append(abs(new - y) - abs(old - y))
        rows.append(
            dict(
                lead=h,
                method=m,
                period=period,
                keys=len(size),
                different_pair=cells["pair"],
                different_vector=cells["vector"],
                same_vector=cells["same"],
                max_displacement=money(max(size), LEVEL),
                mean_displacement=money(sum(size), LEVEL * len(size)),
                change_mae=money(sum(loss), LEVEL * len(size)),
            )
        )
    write(out / "clock-impact.csv", rows)
