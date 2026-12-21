"""Independent seven-slot reader, source selection, resampling and D2 checks."""

import argparse
from collections import Counter
from datetime import datetime, timedelta, time
from hashlib import sha256
import csv
import json
from pathlib import Path
import sys
import gzip

import numpy as np
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
sys.path.insert(0, str(BASE / "decade"))
from audit_pairs import TOTAL, expect, check, verify_pair, verify_distribution

START = datetime(2023, 1, 1)
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
DATES = tuple(START + i * DAY for i in range(1369))
EV = (0, 3, 6)
ORIGINAL = (1, 2, 4, 5)
SLOTS = tuple(range(7))
U = [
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


def read(file):
    with file.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def keyed(out, name, fields, count):
    table = read(out / (name + ".csv"))
    index = {tuple(r[k] for k in fields.split()): r for r in table}
    expect(len(index) == len(table) == count, "Key population " + name)
    return index


def dt(s):
    return datetime.fromisoformat(s[:-1])


def minute(d, h, m=0):
    return datetime.combine(d.date(), time(h, m))


def issues(day):
    return tuple(
        minute(day - k * DAY, h, 0 if h == 22 else 30)
        for k, h in [(3, 22), (2, 0), (2, 12), (2, 22), (1, 0), (1, 12), (1, 22)]
    )


def delay(t, d):
    return int((t - d).total_seconds())


def source_inputs():
    # Use nominal dates as keys and expand each evening row, merging by bin time.
    index = {}
    evening = {}
    receipt = {}
    for row in read(HERE / "evening.csv"):
        origin = dt(row["nominal_utc"])
        target = datetime.fromisoformat(row["target_date"])
        expect(origin + int(row["days"]) * DAY - 22 * HOUR == target, "Evening dates")
        v = (origin, row["issued_utc"], row["modified_utc"], row["state"])
        expect(receipt.setdefault(row["file"], v) == v, "Evening stamp conflict")
        if row["state"] == "ok":
            for h in range(0, 24, 3):
                index[(target + h * HOUR, origin)] = (
                    int(row[f"kp_{h:02d}"]),
                    dt(row["issued_utc"]),
                    dt(row["modified_utc"]),
                )
            evening[(target, origin)] = 8 * int(row["daily_ap"])
    meta = json.loads((HERE / "sources.json").read_bytes())
    expect(len(meta) == len(receipt) == 1371, "Evening records")
    for name, v in meta.items():
        origin, issued, mod, state = receipt[name]
        expect(
            name == origin.strftime("%Y%m%dgeomag_forecast.txt")
            and (state == "absent") == (v["status"] == 404),
            "Nominal file",
        )
        if v["status"] == 200:
            expect(mod == v["modified"] and mod <= "2026-12-13T15:09:54Z", "Evening clock")
    obs = {}
    for folder in (BASE / "kp/data", BASE / "kp/data-2026"):
        for row in read(folder / "updates.csv"):
            if row["kp_thirds"]:
                key = dt(row["target_utc"]), dt(row["scheduled_utc"])
                expect(key not in index, "Slot repeated")
                index[key] = (int(row["kp_thirds"]), dt(row["issued_utc"]), dt(row["modified_utc"]))
        for row in read(folder / "observations.csv"):
            obs[dt(row["target_utc"])] = int(row["kp_thirds"])
    gfz = {
        datetime.fromisoformat(r["target"]): int(r["daily_ap"])
        for r in read(BASE / "dispatch/data/gfz.csv")
    }
    x = np.full((7, len(DATES), 8), -1)
    a = np.full((7, len(DATES), 1), -1)
    t = np.full((7, len(DATES)), 10**9)
    m = t.copy()
    kp = []
    ap = []
    for i, d in enumerate(DATES):
        hours = [d + h * HOUR for h in range(0, 24, 3)]
        y = [obs.pop(moment) for moment in hours]
        expect(abs(sum(U[v] for v in y) - gfz[d] * 8) <= 4, "Ap verification")
        kp.append(y)
        ap.append([gfz[d] * 8])
        for j, slot in enumerate(issues(d)):
            v = [index.pop((moment, slot), None) for moment in hours]
            if not any(v):
                continue
            expect(None not in v and len(set(r[1:] for r in v)) == 1, "Trajectory split")
            x[j, i] = [r[0] for r in v]
            t[j, i] = delay(v[0][1], d)
            m[j, i] = max(t[j, i], delay(v[0][2], d))
            if j in EV:
                a[j, i] = evening.pop((d, slot))
    expect(not (index or obs or evening), "Unexpected keys")

    def transform(vals):
        return np.where(vals[:, :, :1] == -1, -1, np.array(U)[vals].sum(axis=2, keepdims=True))

    derived = transform(x)
    rounded = transform(np.where(x < 0, -1, 3 * np.rint(x / 3).astype(int)))
    return (np.asarray(kp), np.asarray(ap)), dict(
        header=t, modified=m, kp=x, direct=a, path=derived, coarse=rounded
    )


def select(allowed, ready, cutoff, data, backup):
    eligible = (ready <= cutoff) & np.isin(np.arange(7), allowed)[:, None]
    col = 6 - np.argmax(eligible[::-1], axis=0)
    empty = ~eligible.any(axis=0)
    forecast = data[col, np.arange(len(col))].copy()
    expect((forecast[~empty] >= 0).all(), "Missing value accepted")
    forecast[empty] = backup
    col[empty] = -1
    return forecast, col


def inspect_daily(out, truth, inputs):
    keys = "period clock evening task cycle"
    coverage = keyed(out, "coverage", keys, 252)
    changes = keyed(out, "changes", keys + " effect", 1368)
    aps = keyed(out, "ap", keys + " effect", 504)
    coherence = keyed(out, "same_file", keys, 63)
    for name, idx in [
        ("2023-25", slice(0, 1096)),
        ("2026", slice(1096, None)),
        ("2026-Jan4", slice(1099, None)),
    ]:
        dates = DATES[idx]
        x = {k: v[:, idx] for k, v in inputs.items()}
        observed, ap = truth[0][idx], truth[1][idx]
        for key, row in list(coherence.items()):
            period, mode, grace, _, slot = key
            if period != name:
                continue
            j = int(slot)
            valid = x["direct"][j, :, 0] != -1
            if mode != "archive":
                cutoff = delay(issues(dates[0])[j], dates[0]) + int(grace) * 60
                valid &= x[mode][j] <= cutoff
            direct, path, coarse = [
                np.where(valid[:, None], x[col][j], -1) for col in ["direct", "path", "coarse"]
            ]
            verify_pair(row, "Ap", dates, ap, path, direct)
            masked = valid[:, None]
            error = (path - direct)[masked]
            rounded = (coarse - direct)[masked]
            check(
                row,
                within_half=(abs(error) <= 4).sum(),
                within_coarse=(abs(rounded) <= 4).sum(),
                identical=(error == 0).sum(),
            )
            if valid.any():
                check(
                    row,
                    max_mismatch=abs(error).max() / 8,
                    abs_mismatch=abs(error).mean() / 8,
                    bias=error.mean() / 8,
                    coarsened_mismatch=abs(rounded).mean() / 8,
                )
            comp = {
                "n": row["n"],
                "blocks": row["blocks"],
                **{
                    k: row.get("coarse_" + k, "")
                    for k in ("a_loss", "low", "high", "delta", "better", "worse")
                },
            }
            p, q = (abs(coarse - ap)[masked], abs(direct - ap)[masked])
            check(comp, better=(p < q).sum(), worse=(p > q).sum())
            if valid.any():
                check(comp, a_loss=p.mean() / 8, delta=(p - q).mean() / 8)
            # Replicate the alternate intervals using only nonempty days.
            alternate = np.abs(coarse - ap) - np.abs(direct - ap)
            verify_coarsened(dates, alternate, masked, coarse != direct, comp)
            coherence.pop(key)
        for mode in ("modified", "header"):
            ready = x[mode]
            for minute_of_hour in ("5", "30", "119"):
                deadlines = [
                    delay(t, dates[0]) + 60 * (int(minute_of_hour) if i in EV else 5)
                    for i, t in enumerate(issues(dates[0]))
                ]
                for task, data, y, backup in [
                    ("Ap", x["path"], ap, 80),
                    ("Kp", x["kp"], observed, 6),
                ]:
                    for k, cutoff in enumerate(deadlines):
                        key = (name, mode, minute_of_hour, task, str(k))

                        def get(ids, deadline=cutoff, grid=data, fill=backup):
                            return select(ids, ready, deadline, grid, fill)

                        full, route = get(range(k + 1))
                        new = (full, route)
                        daily = get([i for i in EV if i <= k])
                        both = get([i for i in ORIGINAL if i <= k])
                        hit = route >= 0
                        report = coverage.pop(key)
                        check(
                            report,
                            days=len(dates),
                            available=(data[k, :, 0] != -1).sum(),
                            on_time=(route == k).sum(),
                            fallback=(~hit).sum(),
                            **{"from" + str(z): (route == z).sum() for z in SLOTS},
                        )
                        if hit.any():
                            age = -ready[route[hit], np.flatnonzero(hit)] / 3600
                            h = age[:, None] + np.arange(y.shape[1]) * 3
                            check(report, min_hours=h.min(), max_hours=h.max(), mean_hours=h.mean())

                        def match(tag, a, b, archive=changes):
                            verify_pair(
                                archive.pop(key + (tag,)), task, dates, y, a[0], b[0], a[1], b[1]
                            )

                        match("all_minus_evening", new, daily)
                        match("all_minus_twice", new, both)
                        if k > 0:
                            prior = get(range(k), deadlines[k - 1])
                            delayed = get(range(k))
                            match("total", new, prior)
                            match("late", delayed, prior)
                            match("scheduled", new, delayed)
                            match(
                                "direct", get([k], fill=-1), get([k - 1], deadlines[k - 1], fill=-1)
                            )
                        if task == "Ap":
                            native = get([i for i in EV if i <= k], grid=x["direct"])
                            coarsened = get(range(k + 1), grid=x["coarse"])
                            match("latest_path_minus_direct", new, native, aps)
                            match("evening_path_minus_direct", daily, native, aps)
                            match("latest_path_minus_evening_path", new, daily, aps)
                            match("coarsened_latest_minus_latest", coarsened, new, aps)
    expect(not (changes or aps or coherence or coverage), "Extra rows")


def verify_coarsened(dates, delta, active, changed, row):
    from audit_pairs import blocks

    code, mult = blocks(dates)
    sums = np.zeros((mult.shape[1], 2))
    np.add.at(sums, code, np.column_stack([np.where(active, delta, 0).ravel(), active.ravel()]))
    if len(set(code[(active & changed).ravel()])) < 2:
        check(row, low=None, high=None)
        return
    x, n = (mult @ sums).T
    ok = n > 0
    if ok.mean() >= 0.95:
        a, b = np.quantile(x[ok] / (8 * n[ok]), [0.025, 0.975])
        check(row, low=a, high=b)


def bridge_metrics(table, issues, y, p, q):
    use = np.isfinite(p + q)
    delta = np.abs(p - y) - np.abs(q - y)
    check(table, n=use.sum(), changed=(use & (p != q)).sum(), positive=(y[use] >= 5).sum())
    if use.any():
        check(
            table,
            a_loss=abs(p[use] - y[use]).mean(),
            b_loss=abs(q[use] - y[use]).mean(),
            delta=delta[use].mean(),
        )
    else:
        check(table, a_loss=None, b_loss=None, delta=None)
    for name, model in (("a", p), ("b", q)):
        tally = Counter(zip(y[use] >= 5, model[use] >= 5, strict=True))
        for label, combo in [
            ("tp", (True, True)),
            ("fn", (True, False)),
            ("fp", (False, True)),
            ("tn", (False, False)),
        ]:
            check(table, **{name + "_" + label: tally[combo]})
    verify_distribution(table, tuple(issues), delta[:, None], use[:, None], (p != q)[:, None], 1)
    TOTAL["exact_pairs"] += 1


def inspect_exact(out, inputs, actual, source, original):
    cases = keyed(out, "exact", "period clock lead source", 72)
    scores = keyed(out, "comparisons", "period clock lead a b", 264)
    regress = keyed(original, "coverage", "mode lead", 6)
    compare = [
        r for r in read(original / "metrics.csv") if r["a"] == "native" and r["b"] == "bulletin"
    ]
    with gzip.open(source / "recent.csv.gz", "rt", encoding="utf8") as f:
        records = {
            (int(r["lead"]), dt(r["target_utc"])): r for r in csv.DictReader(f) if r["task"] == "Kp"
        }
    end = datetime(2026, 1, 1)
    grid = [(i, j) for i in range(1096) for j in range(8)]
    for k in (24, 48, 72):
        keys = grid[k // 3 :]
        targets = [DATES[i] + 3 * j * HOUR for i, j in keys]
        rows = [records.pop((k, d)) for d in targets]
        issues = [dt(r["issue_utc"]) for r in rows]
        expect(
            issues[0] == START
            and targets[-1] == end - 3 * HOUR
            and all(t == u - k * HOUR for t, u in zip(issues, targets, strict=True)),
            "D2 time grid",
        )
        pred = np.array([float(r["native"]) for r in rows])
        y = np.array([actual[i, j] for i, j in keys]) / 3
        for mode in ("header", "modified"):
            supply = {}
            for label, candidates in [("twice", ORIGINAL), ("seven", SLOTS), ("evening", EV)]:
                obs = []
                for issue, (i, j) in zip(issues, keys, strict=True):
                    available = issues_for_day[i]
                    possible = [c for c in candidates if available[c] <= issue]
                    selected = next(
                        (
                            c
                            for c in reversed(possible)
                            if inputs[mode][c, i] <= delay(issue, DATES[i])
                        ),
                        -1,
                    )
                    if selected < 0:
                        obs.append((selected, np.nan, not possible, np.nan))
                    else:
                        lead = 3 * j - inputs[mode][selected, i] / 3600
                        expect(lead >= k, "Too recent")
                        obs.append((selected, inputs["kp"][selected, i, j] / 3, False, lead))
                who, values, early, realized = np.asarray(obs).T
                supply[label] = (who, values, early.astype(bool), realized)
            for period in ("2023-25", "2023", "2024", "2025"):
                flag = np.array([period == "2023-25" or str(t.year) == period for t in issues])
                info = (period, mode, str(k))
                methods = {"native": pred}
                first = supply["seven"][0]
                prior = supply["twice"][0]
                extension = (first != -1) & (prior == -1)
                revised = (prior != -1) & (first != prior)
                for label, (who, values, early, age) in supply.items():
                    row = cases.pop(info + (label,))
                    good = (who != -1) & flag
                    check(
                        row,
                        n=flag.sum(),
                        too_early=early[flag].sum(),
                        missing=(flag & ~early & ~good).sum(),
                        covered=good.sum(),
                        **{"from" + str(j): int((who[flag] == j).sum()) for j in SLOTS},
                    )
                    if label == "seven":
                        check(
                            row,
                            added=extension[flag].sum(),
                            switched=revised[flag].sum(),
                            changed=(flag & revised & (values != supply["twice"][1])).sum(),
                        )
                    if good.any():
                        check(
                            row,
                            min_hours=age[good].min(),
                            mean_hours=age[good].mean(),
                            max_hours=age[good].max(),
                        )
                    methods[label] = values
                    methods[label + "_2"] = np.nan_to_num(values, nan=2.0)
                    methods[label + "_native"] = np.where(who == -1, pred, values)
                    if label == "twice" and period == "2023-25":
                        old = regress.pop((mode, str(k)))
                        check(
                            old,
                            scheduled=flag.sum(),
                            not_scheduled=early.sum(),
                            no_copy=(~early & ~good).sum(),
                            with_copy=good.sum(),
                        )
                methods["added"] = np.where(extension, methods["seven"], np.nan)
                methods["revised"] = np.where(revised, methods["seven"], np.nan)
                v = [s for s, use in zip(issues, flag, strict=True) if use]
                for key in [t for t in scores if t[:3] == info]:
                    r = scores.pop(key)
                    bridge_metrics(r, v, y[flag], methods[key[3]][flag], methods[key[4]][flag])
                    if key[3:] == ("native", "twice") and period == "2023-25":
                        (old,) = [m for m in compare if m["lead"] == str(k) and m["mode"] == mode]
                        check(old, n=int(r["n"]))
                        if old["n"] != "0":
                            check(
                                old,
                                mae_a=float(r["a_loss"]),
                                mae_b=float(r["b_loss"]),
                                mae_delta=float(r["delta"]),
                            )
    expect(not (records or regress or cases or scores), "Unused exact rows")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("original", type=Path)
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    issues_for_day = [issues(day) for day in DATES]
    with threadpool_limits(limits=1):
        truth, inputs = source_inputs()
        inspect_daily(a.out, truth, inputs)
        inspect_exact(a.out, inputs, truth[0], a.source, a.original)
    proof = dict(
        status="passed",
        days=len(DATES),
        exact_keys=26256,
        checks=dict(TOTAL),
        tables={f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(a.out.glob("*.csv"))},
        scope="Unshared seven-slot expansion, matching, losses, intervals and regression to four-slot D2.",
    )
    if a.report:
        with a.report.open("x", encoding="utf8", newline="") as f:
            f.write(json.dumps(proof, indent=2) + "\n")
    print(json.dumps(proof))
