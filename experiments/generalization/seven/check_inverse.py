"""Independent reconstruction. Optimize by multisets of four and the rearrangement inequality."""

from argparse import ArgumentParser
import csv
from collections import Counter, defaultdict
from datetime import date, timedelta
from functools import lru_cache
from hashlib import sha256
from itertools import combinations_with_replacement
import json
from math import isclose
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
F = [
    0,
    2,
    3,
    4,
    5,
    6,
    7,
    9,
    12,
    15,
    18,
    22,
    27,
    32,
    39,
    48,
    56,
    67,
    80,
    94,
    111,
    132,
    154,
    179,
    207,
    236,
    300,
    400,
]
TRIALS = Counter()


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def table(p):
    with p.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def verify(r, parts):
    for key, v in parts.items():
        z = r[key]
        if isinstance(v, str):
            need(z == v, (key, z, v))
        elif isinstance(v, (int, np.integer)):
            need(z == str(v), (key, z, v))
        else:
            need(isclose(float(z), v, abs_tol=9e-13, rel_tol=8e-12), (key, z, v))
        TRIALS["fields"] += 1


def inputs():
    scheduled = defaultdict(list)
    sky = {}
    dates = []
    for prefix in ("data", "data-2026"):
        directory = HERE.parent / "kp" / prefix
        for r in table(directory / "updates.csv"):
            if r["issued_utc"]:
                scheduled[r["target_utc"][:10], int(r["cycle"])].append(
                    (r["issued_utc"], r["scheduled_utc"], int(r["kp_thirds"]))
                )
        for r in table(directory / "observations.csv"):
            sky[r["target_utc"]] = int(r["kp_thirds"])
            if r["target_utc"].endswith("T00:00:00Z"):
                dates.append(r["target_utc"][:10])
    reports = {
        (r["nominal"], r["source"]): r
        for r in table(HERE.parent / "dispatch/data/noaa.csv")
        if r["state"] == "ok" and r["source"] != "early"
    }
    paths = {
        (r["target_date"], int(r["days"])): r
        for r in table(HERE / "evening.csv")
        if r["issued_utc"] and r["state"] == "ok"
    }
    grid = {}
    pairs = {}
    for t in dates:
        day = date.fromisoformat(t)
        y = np.array([sky[t + f"T{j * 3:02d}:00:00Z"] for j in range(8)])
        for lag in range(1, 4):
            evening = (day - timedelta(days=lag)).isoformat()
            cap = evening + "T22:30:00Z"
            ref = [6] * 8
            code = -1
            for c in reversed(range(4)):
                b = scheduled[t, c]
                if len(b) == 8 and max(max(s, m) for s, m, _ in b) <= cap:
                    ref = [k for _, _, k in b]
                    code = (1, 2, 4, 5)[c]
                    break
            base = int(abs(y - ref).sum())
            r = paths.get((t, lag))
            timely = bool(r and r["issued_utc"] <= cap)
            if r:
                path = [int(r[f"kp_{3 * i:02d}"]) for i in range(8)]
                obs = int(abs(y - path).sum())
            period = "2026" if day.year == 2026 else "2023-25"
            q = dict(
                period=period, issue=evening, lag=lag, delta=obs - base if timely else 0, target=t
            )
            grid[t, lag] = q
            for source in ("daypre", "RSGA"):
                other = reports.get((evening, source))
                if not other or (not r and source != "daypre"):
                    continue
                stamp = other["issued_utc"]
                a = int(other["day" + str(lag)])
                lab = source if r else "missing"
                fields = dict(
                    period=period,
                    issue=evening,
                    lag=lag,
                    target=t,
                    base=base,
                    base_slot=code,
                    study=lab,
                    daily=a,
                    evening_by_2230=int(timely),
                    proxy_by_2230=int(stamp <= cap),
                )
                if r:
                    fields.update(
                        observed=obs,
                        alarm_count=sum(i >= 15 for i in path),
                        coherent=int(sum(F[k] for k in path) in range(8 * a - 4, 8 * a + 4)),
                    )
                pairs[t, lag, lab] = (fields, y)
    need(len(dates) == 1369 and len(grid) == 4107, "Schedule")
    return grid, pairs


# A multiset may be used in any order. Equal ranks minimize absolute error.
# Opposite ranks maximize it. Apply this only within each four-bin half.
FOUR = np.array(list(combinations_with_replacement(range(28), 4)), dtype="int16")
SUMS = np.asarray(F, dtype="int16")[FOUR].sum(1)
IND = np.arange(1601)


@lru_cache(maxsize=128)
def support(a):
    polynomial = np.zeros(401, dtype="int64")
    polynomial[F] = 1
    seven = np.polynomial.polynomial.polypow(polynomial, 7)
    per = [
        sum(int(seven[8 * a - i + e]) for e in range(-4, 4) if 0 <= 8 * a - i + e < len(seven))
        for i in F
    ]
    available = [i for i, n in enumerate(per) if n]
    # Enumeration by #alarms among four elements, then combine halves.
    alarms = (FOUR >= 15).sum(1)
    sums = [set(SUMS[alarms == h]) for h in range(5)]
    ok = []
    for h in range(5):
        for j in range(5):
            if any(8 * a - u + e in sums[j] for u in sums[h] for e in range(-4, 4)):
                ok.append(h + j)
    return sum(per), available, min(ok), max(ok)


def envelope(y):
    order = np.sort(y)
    # Each achievable sum has its own optimal four-coefficient assignment.
    result = []
    for z in (order, order[::-1]):
        v = abs(FOUR - z).sum(1)
        first = np.full(1601, 2000)
        last = np.full(1601, -2000)
        np.minimum.at(first, SUMS, v)
        np.maximum.at(last, SUMS, v)
        result.append((first, last))
    return result[0][0], result[1][1]


@lru_cache(maxsize=1460)
def halves(t):
    return envelope(t[:4]), envelope(t[4:])


def solve(y, a):
    (left, right), (left2, right2) = halves(tuple(y.tolist()))
    # Iterate over all possible sums produced by the interval, including exact halves.
    pairs = 8 * a - IND[None, :] + np.arange(-4, 4)[:, None]
    ok = (pairs >= 0) & (pairs < 1601)
    i, j = np.where(ok)
    k = pairs[i, j]
    low = (left[j] + left2[k]).min()
    high = (right[j] + right2[k]).max()
    size, proj, alarm0, alarm1 = support(a)
    box = np.abs(y[:, None] - proj)
    return dict(
        lo=low,
        hi=high,
        box_lo=box.min(1).sum(),
        box_hi=box.max(1).sum(),
        unconstrained_hi=np.maximum(y, 27 - y).sum(),
        paths=size,
        levels=len(proj),
        alarm_lo=alarm0,
        alarm_hi=alarm1,
    )


def verify_paths(out, grid, pairs):
    derived = []
    for row in table(out / "paths.csv"):
        k = (row["target"], int(row["lag"]), row["study"])
        facts, y = pairs.pop(k)
        a = facts["daily"]
        estimate = solve(y, a)
        facts.update(estimate)
        if k[2] != "missing":
            loss = facts["observed"]
            ref = facts["base"]
            facts.update(
                loss_inside=int(facts["lo"] <= loss <= facts["hi"]),
                alarms_inside=int(facts["alarm_lo"] <= facts["alarm_count"] <= facts["alarm_hi"]),
                false_order=int(
                    (facts["lo"] > ref and loss <= ref) or (facts["hi"] < ref and loss >= ref)
                ),
            )
        elif facts["proxy_by_2230"]:
            grid[k[:2]]["lost"] = facts
        verify(row, facts)
        for label, field in (
            ("low", "lo"),
            ("high", "hi"),
            ("low_alarm", "alarm_lo"),
            ("high_alarm", "alarm_hi"),
        ):
            p = [int(v) for v in row[label + "_path"].split()]
            need(len(p) == 8 and min(p) >= 0 and max(p) <= 27, "Vector domain")
            need(int(sum(F[k] for k in p) / 8 + 0.5) == a, "Broken coherence")
            value = sum(k >= 15 for k in p) if "alarm" in label else abs(y - p).sum()
            need(facts[field] == value, field + " endpoint")
            TRIALS["certificates"] += 1
        derived.append(facts)
        TRIALS["paths"] += 1
    need(not pairs, "Skipped path")
    return derived


def selected(values, period, lag):
    return [
        v
        for v in values
        if (period == "combined" or v["period"] == period)
        and (lag == "all" or str(v["lag"]) == lag)
    ]


def inspect_panels(out, derived):
    panels = {
        (p, lag, t)
        for p in ("2023-25", "2026", "combined")
        for lag in ("1", "2", "3", "all")
        for t in ("daypre", "RSGA", "missing", "paired_RSGA", "paired_daypre")
    }
    for r in table(out / "panels.csv"):
        p, lag, t = r["period"], r["lag"], r["study"]
        panels.remove((p, lag, t))
        sub = selected(derived, p, lag)
        vals = [z for z in sub if z["study"] == t.split("_")[-1]]
        if t.startswith("paired_"):
            also = {(v["target"], v["lag"]) for v in sub if v["study"] != t.split("_")[-1]}
            vals = [v for v in vals if (v["target"], v["lag"]) in also]
        verify(r, dict(n=len(vals), files=len(set(x["issue"] for x in vals))))
        if not vals:
            need(
                not any(
                    v for k, v in r.items() if k not in ("n", "files", "period", "lag", "study")
                ),
                "Empty result",
            )
            continue
        col = lambda k: np.asarray([v[k] for v in vals])
        b = col("base")
        paths = col("paths")
        margin = np.maximum(col("lo") - b, b - col("hi"))
        verify(
            r,
            dict(
                ordered_targets=len(set(col("target")[margin > 0])),
                ordered_files=len(set(col("issue")[margin > 0])),
                **{f"beyond_{limit}": np.count_nonzero(margin > limit) for limit in (1, 3, 8)},
            ),
        )
        verify(
            r,
            dict(
                min_paths=paths.min(),
                max_paths=paths.max(),
                median_paths=np.median(paths),
                unique=sum(paths == 1),
                alarm_yes=sum(col("alarm_lo") > 0),
                alarm_no=sum(col("alarm_hi") == 0),
                fixed_alarms=sum(col("alarm_lo") == col("alarm_hi")),
                better=sum(col("hi") < b),
                worse=sum(col("lo") > b),
                box_ordered=sum((col("box_hi") < b) | (col("box_lo") > b)),
                unconstrained_lo=-b.mean() / 24,
            ),
        )
        for u in ("lo", "hi", "box_lo", "box_hi", "unconstrained_hi"):
            verify(r, {u: (col(u) - b).mean() / 24})
        if t != "missing":
            verify(
                r,
                dict(
                    delta=(col("observed") - b).mean() / 24,
                    false_tie=np.count_nonzero((margin > 0) & (col("observed") == b)),
                    false_reversed=np.count_nonzero(
                        ((col("lo") > b) & (col("observed") < b))
                        | ((col("hi") < b) & (col("observed") > b))
                    ),
                ),
            )
            verify(
                r,
                {
                    z: col(z).sum()
                    for z in ("coherent", "loss_inside", "alarms_inside", "false_order")
                },
            )
        TRIALS["nonempty_panels"] += 1
    need(not panels, "Omitted panel")


def inspect_service(out, grid):
    services = {
        (r["period"], r["lag"], int(r["allow_nonarrival"]), int(r["unrestricted_files"])): r
        for r in table(out / "service.csv")
    }
    for name in ("2023-25", "2026", "combined"):
        for lag in ("1", "2", "3", "all"):
            decisions = selected(grid.values(), name, lag)
            constant = sum(x["delta"] for x in decisions)
            by_file = defaultdict(list)
            for x in decisions:
                if "lost" in x:
                    by_file[x["issue"]].append(x["lost"])
            n = len(decisions)
            scale = 24 * n
            for optional in (0, 1):
                # Independent knapsack over choices: obey, optionally skip, or spend one exception.
                bounds = [(constant, constant)]
                for records in by_file.values():
                    b = sum(r["base"] for r in records)
                    legal = (sum(r["lo"] for r in records) - b, sum(r["hi"] for r in records) - b)
                    if optional:
                        legal = min(0, legal[0]), max(0, legal[1])
                    relaxed = -b, sum(r["unconstrained_hi"] for r in records) - b
                    next_ = []
                    for budget in range(len(bounds) + 1):
                        low, high = bounds[min(budget, len(bounds) - 1)]
                        a, z = low + legal[0], high + legal[1]
                        if budget > 0:
                            u, v = bounds[budget - 1]
                            a, z = min(a, u + relaxed[0]), max(z, v + relaxed[1])
                        next_.append((a, z))
                    bounds = next_
                for k, (a, b) in enumerate(bounds):
                    r = services.pop((name, lag, optional, k))
                    verify(
                        r,
                        dict(
                            gaps=sum(len(group) for group in by_file.values()),
                            days=n,
                            files=len(by_file),
                            scale=scale,
                            original=constant / scale,
                            lower_sum=a,
                            upper_sum=b,
                            lower=a / scale,
                            upper=b / scale,
                        ),
                    )
                    TRIALS["service"] += 1
    need(not services, "Unused service bounds")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    grid, pairs = inputs()
    data = verify_paths(a.out, grid, pairs)
    inspect_panels(a.out, data)
    inspect_service(a.out, grid)
    report = dict(
        status="passed",
        checks=dict(TRIALS),
        files={r.name: sha256(r.read_bytes()).hexdigest() for r in sorted(a.out.glob("*.csv"))},
    )
    if a.report:
        with a.report.open("x", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report))
