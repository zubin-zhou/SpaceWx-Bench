"""Post-seal field sensitivity. Distinguish repeat transmissions and products."""

from collections import defaultdict
from datetime import date

from archive import DAY, HOURS, SCALE, N, dates, decimal, need, upper, write
from menus import reports
from panels import ALL

COLUMNS = ALL + tuple(("adaptive", h, "D", "C") for h in HOURS)
PAIRED = (("dsd", "report"), ("dsd", "first"), ("dsd", "last"), ("first", "last"))


def readings(source, truth):
    by = reports(source)
    docs = {r["doc"]: r for r in source.rows("documents.csv") if r["kind"] == "DAYIND"}
    pool = defaultdict(list)
    for r in source.rows("values.csv"):
        if r["doc"] not in docs or int(r["flux"] or 0) <= 0:
            continue
        item = docs[r["doc"]]
        t = date.fromisoformat(r["date"])
        if t.year < 2024:
            continue
        a, b = item["issued_utc"], item["archive_utc"]
        stamp = max(upper(a), upper(b))
        need(item["status"] == "ready" and stamp == item["eligible_utc"], "DAYIND clock")
        if min(a, b) >= str(t) + "T20:00:00Z" and stamp <= str(t + 2 * DAY) + "T20:00:00Z":
            pool[t].append(((a, b), r["doc"], int(r["flux"])))
    result, log = {}, []
    for t in dates():
        full = t + 2 * DAY <= date(2026, 9, 29)
        r = by.get(t)
        v = {"dsd": truth[t][1]}
        if r:
            v["report"] = r.level
        item = dict(
            target=str(t),
            dsd=v["dsd"],
            report=v.get("report", ""),
            report_id=r.file if r else "",
            followup=int(full),
        )
        for name, func in (("first", min), ("last", max)):
            file, status = "", "missing" if full else "incomplete"
            if full and pool[t]:
                pref = func(row[0] for row in pool[t])
                tied = [(f, k) for time, f, k in pool[t] if time == pref]
                if len({k for f, k in tied}) == 1:
                    file, v[name] = min(tied)
                    status = "available"
                else:
                    status = "conflict"
            item[name] = v.get(name, "")
            item[name + "_id"] = file
            item[name + "_status"] = status
        log.append(item)
        result[t] = v
    return result, log


def study(source, forecasts, truth, out):
    values, log = readings(source, truth)
    write(out / "verifiers.csv", log)
    keys = list(dates())
    coverage, paired, bounds, witnesses = [], [], [], []
    tests = {k + str(h): [(h, a, b)] for k, h, a, b in COLUMNS}
    for label in ("H", "G", "f", "half", "adaptive"):
        tests["mean_" + label] = [(h, a, b) for k, h, a, b in COLUMNS if k == label]
    need(len(tests) == 24, "Verification family")

    for x, y in PAIRED:
        common = [t for t in keys if x in values[t] and y in values[t]]
        diffs = [values[t][y] - values[t][x] for t in common]
        coverage.append(
            dict(
                reference=x,
                alternative=y,
                n=N,
                common=len(common),
                missing_reference=sum(x not in values[t] for t in keys),
                missing_alternative=sum(y not in values[t] for t in keys),
                disagreement=sum(z != 0 for z in diffs),
                signed=decimal(sum(diffs), len(common)),
                absolute=decimal(sum(map(abs, diffs)), len(common)),
            )
        )
    write(out / "overlap.csv", coverage)
    for tag, components in tests.items():
        width = len(components)
        per_target = {}
        free_lower = free_upper = 0
        for t in keys:
            losses = {}
            for field, value in values[t].items():
                val = value * SCALE
                losses[field] = tuple(
                    abs(forecasts[t, h][a] - val) - abs(forecasts[t, h][b] - val)
                    for h, a, b in components
                )
            per_target[t] = cost = {k: sum(v) for k, v in losses.items()}
            free_lower += sum(map(min, zip(*losses.values())))
            free_upper += sum(map(max, zip(*losses.values())))
            if len(set(cost.values())) > 1:
                witnesses.append(
                    dict(
                        contrast=tag,
                        target=str(t),
                        minimum=min(cost, key=cost.get),
                        maximum=max(cost, key=cost.get),
                        low_sum=min(cost.values()),
                        high_sum=max(cost.values()),
                    )
                )
        lo = sum(min(r.values()) for r in per_target.values())
        hi = sum(max(r.values()) for r in per_target.values())
        base = sum(r["dsd"] for r in per_target.values())
        need(free_lower <= lo <= base <= hi <= free_upper, "Envelope error")
        denom = len(keys) * width * SCALE
        bounds.append(
            dict(
                contrast=tag,
                targets=len(keys),
                leads=width,
                dsd=decimal(base, denom),
                low=decimal(lo, denom),
                high=decimal(hi, denom),
                separate_low=decimal(free_lower, denom),
                separate_high=decimal(free_upper, denom),
                margin_low=lo,
                margin_high=hi,
                divisor=denom,
                status="negative" if hi < 0 else "positive" if lo > 0 else "unresolved",
            )
        )
        for x, y in PAIRED:
            pairs = [r for r in per_target.values() if x in r and y in r]
            left, right = [sum(p[name] for p in pairs) for name in (x, y)]
            size = len(pairs) * width * SCALE
            paired.append(
                dict(
                    contrast=tag,
                    reference=x,
                    alternative=y,
                    n=len(pairs),
                    missing=N - len(pairs),
                    changed=sum(p[x] != p[y] for p in pairs),
                    original=decimal(left, size),
                    other=decimal(right, size),
                    shift=decimal(right - left, size),
                )
            )
    write(out / "common.csv", paired)
    write(out / "ranges.csv", bounds)
    write(out / "field_extrema.csv", witnesses)
    return dict(
        ranges=len(bounds),
        changed=len(witnesses),
        either_sign=sum(r["status"] == "unresolved" for r in bounds),
    )
