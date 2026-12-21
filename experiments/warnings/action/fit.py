"""Chronological radio folds. Features never read verification. Keep every scheduled row.

No floating point linear algebra is needed: integer training inputs imply rational
ridge predictions even after standardization. Drop constant columns, multiply
the centered normal equations by n^2 and solve exactly. Rounding uses ties to even.
"""

import sys
from datetime import date, datetime, timedelta
from fractions import Fraction
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (
    CUT,
    DAY,
    HOURS,
    SETS,
    SPAN,
    audit_inputs,
    between,
    deadline,
    digest,
    need,
    original,
    read,
    save,
    write,
)

LEVEL = 10**10
BASE = ("x", "f", "half", "trend", "direction", "H", "H_plus", "G", "G_plus")
MODELS = tuple(m + s for m in "HPGQ" for s in ("", "_plus"))
TEN = ("H21", "H45", "H69", "P21", "P45", "G21", "G45", "G69", "Q21", "Q45")
ORIGIN = date.fromisoformat


def reports(data, kind):
    # (release, latest observation, three point forecasts, SHA256)
    seen = {}
    if kind == "earlier":
        for r in read(data / "earlier.csv"):
            if r["status"] != "ready":
                continue
            d = ORIGIN(r["date"])
            stamp = r["issue"][:17] + "59Z"
            need(
                d not in seen and stamp[:10] == str(d) and stamp >= str(d) + "T20:00:00Z",
                "Legacy issue",
            )
            seen[d] = (stamp, int(r["x"]), list(map(int, r["forecast"].split("/"))), r["doc"])
        need(len(seen) == 3617, "Legacy IDs")
        return seen
    meta = {r["doc"]: r for r in original(data, "documents") if r["kind"] == "RSGA"}
    ids = {}
    for r in original(data, "report"):
        key = r["doc"]
        obj = meta[key]
        if r["status"] != "ready" or obj["status"] != "ready":
            continue
        d = ORIGIN(obj["origin"])
        stamp = obj["issued_utc"][:17] + "59Z"
        clock = max(stamp, obj["archive_utc"])
        need(
            str(d) == r["date"]
            and clock == r["release"] == obj["eligible_utc"] <= CUT
            and stamp >= str(d) + "T20:00:00Z"
            and d not in seen
            and int(r["flux"]) > 0,
            "RSGA issue",
        )
        ids[key] = d
        seen[d] = (clock if kind == "recent" else stamp, int(r["flux"]), [None] * 3, obj["sha256"])
    for r in original(data, "values"):
        if r["doc"] in ids and int(r["flux"] or 0) > 0:
            d = ids[r["doc"]]
            j = (ORIGIN(r["date"]) - d).days
            need(
                1 <= j <= 3 and j == int(r["position"]) and seen[d][2][j - 1] is None, "RSGA target"
            )
            seen[d][2][j - 1] = int(r["flux"])
    need(len(seen) == 1363, "Recent IDs")
    return seen


def labels(data, limit=CUT):
    table = {}
    for r in original(data, "daily"):
        if r["primary"] != "1" or r["eligible_utc"] >= limit:
            continue
        when = max(r["issue_upper_utc"], r["modified_utc"])
        need(
            r["date"] + "T20:00:00Z" < when == r["eligible_utc"] <= CUT and r["date"] not in table,
            "DSD",
        )
        table[r["date"]] = (int(r["flux"]), when)
    return table


def sample(ledger, t, h):
    n = (h + 3) // 24
    d = t - n * DAY
    clock = str(d) + "T23:00:00Z"

    def avail(origin):
        r = ledger.get(origin)
        if r and r[0] <= clock:
            need(origin <= d and r[0] >= str(origin) + "T20:00:00Z", "Input from a later issue")
            return r
        return None

    current = avail(d)
    recent = [avail(d - i * DAY) for i in range(1, 8)]
    pair = bool(current and current[2][n - 1])
    fallback = next((r[1] for r in recent if r), 100)
    x = current[1] if pair else fallback
    step = current[2][n - 1] - x if pair else 0
    trend = x - recent[n - 1][1] if pair and recent[n - 1] else 0
    more = [avail(t - i * DAY) for i in (27, 54)]
    cols = [r[1] if r else None for r in recent + more]
    cols += [recent[i - 1][2][n + i - 1] if recent[i - 1] else None for i in range(1, 4 - n)]
    features = [x]
    for val in cols:
        features += [0 if val is None else val - x, int(val is None)]
    features.append(step)
    stamps = [r[0] for r in ([current] if pair else []) + recent + more if r]
    at = max(stamps, default="")
    need(
        at <= clock
        and datetime.fromisoformat(str(t) + "T20:00:00Z") - datetime.fromisoformat(clock)
        == timedelta(hours=h),
        "Clock",
    )
    slack = (
        int((datetime.fromisoformat(clock) - datetime.fromisoformat(current[0])).total_seconds())
        if pair
        else None
    )
    meta = dict(
        decision=str(d),
        target=str(t),
        lead=h,
        pair=int(pair),
        doc=current[3] if pair else "",
        stamp=current[0] if pair else "",
        latest=at,
        slack=slack,
        x=x,
        f=x + step,
        backup=fallback,
        trend_change=trend,
    )
    return meta, features


def equations(rows, targets):
    n = len(rows)
    cols = list(zip(*rows, strict=True))
    cols.append(tuple(targets))
    total = list(map(sum, cols))
    # Exact C_ij = n * sum_i (X_i - mean_i)(X_j - mean_j)
    c = [
        [n * sum(u * v for u, v in zip(a, b)) - total[i] * total[j] for j, b in enumerate(cols)]
        for i, a in enumerate(cols)
    ]
    return n, total, c


def solve(n, total, c, tag):
    # Standardized alpha=10 is equivalent to a raw penalty 10 * Var(X_j).
    p = len(total) - 1
    ix = [
        j
        for j in range(p)
        if c[j][j]
        and not (
            (j == 0 and tag[0] in "GQ")
            or (19 <= j < p - 1 and tag[0] in "HG")
            or (j == p - 1 and not tag.endswith("_plus"))
        )
    ]
    lines = [[(n + 10 * (i == j)) * c[i][j] for j in ix + [p]] for i in ix]
    pivot = 1
    for j, row in enumerate(lines):
        need(row[j] > 0, "Ridge pivot")
        for other in lines[j + 1 :]:
            for k in range(j + 1, len(row)):
                q, r = divmod(row[j] * other[k] - other[j] * row[k], pivot)
                need(not r, "Elimination")
                other[k] = q
            other[j] = 0
        pivot = row[j]
    slopes = [0] * len(ix)
    for j in reversed(range(len(ix))):
        row = lines[j]
        slopes[j] = Fraction(
            row[-1] - sum(row[k] * slopes[k] for k in range(j + 1, len(ix))), row[j]
        )
    # One shared denominator for the active slopes and intercept.
    import math

    den = math.lcm(*(b.denominator for b in slopes))
    coef = [0] * p
    for i, value in zip(ix, slopes):
        coef[i] = int(value * den)
    offset = den * total[p] - sum(v * t for v, t in zip(coef, total))
    w = [n * v for v in coef]

    def predict(f):
        return f[0] * LEVEL + round(
            Fraction(LEVEL * (offset + sum(a * b for a, b in zip(w, f))), n * den)
        )

    return predict


def parse(value):
    # Official forecasts have ten fractional digits or fewer.
    x = Fraction(value) * LEVEL
    need(x.denominator == 1, "Stored precision")
    return x.numerator


def canonical(data):
    out = {}
    for stem in ("predictions", "translated"):
        for r in original(data, stem):
            key = r["target_utc"][:10], int(r["lead"])
            tag = out.setdefault(key, {})
            for k in set(MODELS + ("x", "f", "half")) & r.keys():
                need(k not in tag, "Duplicate forecast")
                tag[k] = parse(r[k])
    need(len(out) == 3012 and all(len(row) == 11 for row in out.values()), "Official rows")
    return out


def train(data, out):
    out.mkdir(exist_ok=False, parents=True)
    audit_inputs(data)
    saved = canonical(data)
    panel = []
    traces = []
    for kind in SETS:
        first, start, last = SPAN[kind]
        ledger = reports(data, kind)
        views = [
            sample(ledger, t, h) for t in between(date(first, 1, 1), ORIGIN(last)) for h in HOURS
        ]
        write(out / (kind + "_times.csv"), (m for m, _ in views))
        print("Available views", kind, len(views), flush=True)
        for yr in range(start, int(last[:4]) + 1):
            limit = deadline(yr)
            visible = labels(data, limit)
            for h in HOURS:
                past = [
                    (m, f)
                    for m, f in views
                    if m["lead"] == h
                    and m["pair"]
                    and m["target"] >= str(first)
                    and m["target"] in visible
                    and m["target"] < str(yr)
                ]
                test = [
                    (m, f) for m, f in views if m["target"].startswith(str(yr)) and m["lead"] == h
                ]
                need(
                    past
                    and test
                    and max(visible[m["target"]][1] for m, f in past)
                    < limit
                    < test[0][0]["decision"],
                    "Boundary",
                )
                x = [f for m, f in past]
                y = [visible[m["target"]][0] - f[0] for m, f in past]
                stats = equations(x, y)
                models = {k: solve(*stats, k) for k in MODELS}
                count = maximum = 0
                for m, f in test:
                    a, b = m["x"], m["f"]
                    trend = m["trend_change"]
                    mid = (a + b) * (LEVEL // 2)
                    prod = trend * (b - a)
                    row = dict(
                        clock=kind,
                        decision=m["decision"],
                        target=m["target"],
                        lead=h,
                        pair=m["pair"],
                        doc=m["doc"],
                        stamp=m["stamp"],
                        x=a * LEVEL,
                        f=b * LEVEL,
                        half=mid,
                        trend=(2 * a + trend) * (LEVEL // 2),
                        direction=b * LEVEL if prod > 0 else a * LEVEL if prod < 0 else mid,
                    )
                    for k, fn in models.items():
                        row[k] = fn(f) if m["pair"] else a * LEVEL
                    if kind == "recent":
                        fixed = saved[m["target"], h]
                        for k, t in fixed.items():
                            err = abs(t - row[k])
                            need(err <= 1, (yr, h, k, t, row[k]))
                            maximum = max(maximum, err)
                            count += int(err > 0)
                            row[k] = t
                    need(
                        row["G"] == row["Q"]
                        and row["H"] == row["P"]
                        and row["G_plus"] == row["Q_plus"]
                        and row["H_plus"] == row["P_plus"]
                        if h == 69
                        else True,
                        "Missing older curve",
                    )
                    if not m["pair"]:
                        need(len({row[k] for k in BASE + MODELS}) == 1, "Backup inconsistency")
                    if kind == "recent" and m["pair"]:
                        need(0 <= m["slack"] < 3542, "Not exposed")
                    panel.append(row)
                traces.append(
                    dict(
                        clock=kind,
                        year=yr,
                        lead=h,
                        cut=limit,
                        n_train=len(past),
                        last_train=past[-1][0]["target"],
                        last_label=max(visible[m["target"]][1] for m, f in past),
                        first_decision=test[0][0]["decision"],
                        n_test=len(test),
                        paired=sum(m["pair"] for m, f in test),
                        old_digit_changes=count,
                        max_1e10=maximum,
                    )
                )
    panel.sort(key=lambda r: (r["clock"], r["decision"], r["lead"]))
    write(out / "folds.csv", traces)
    write(out / "issued.csv", panel)
    save(
        out / "frozen.json",
        dict(
            issued=digest(out / "issued.csv"),
            folds=digest(out / "folds.csv"),
            forecasts=len(panel),
            models=len(traces) * len(MODELS),
            rounding="1e-10 sfu; locked forecasts retained in recent",
            views={s: digest(out / (s + "_times.csv")) for s in SETS},
        ),
    )
    print("Predictions sealed", len(panel), digest(out / "issued.csv"), flush=True)


if __name__ == "__main__":
    train(*map(Path, sys.argv[1:]))
