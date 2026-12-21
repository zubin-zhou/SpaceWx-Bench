"""Independent DAYTDF slots, catalog decisions, exact loss components and later-panel regressions."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits
from audit_pairs import TOTAL, check, expect, verify_pair, verify_shift

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
DAY = timedelta(days=1)
DATES = tuple(date(2013, 1, 1) + i * DAY for i in range(5021))
TIMES = {"printed_5": 5, "wmo_0": 0, "wmo_1": 1, "wmo_5": 5, "wmo_60": 60, "ordered_5": 5}
LABELS = ["flux", "scale", "code", "edited"]
FLOW = [("0", "1"), ("1", "2"), ("2", "3"), ("0", "3")]
AP = [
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


def records(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def table(out, name, columns, n):
    items = records(out / (name + ".csv"))
    index = {tuple(row[x] for x in columns.split()): row for row in items}
    expect(len(index) == len(items) == n, "Unexpected key set " + name)
    return index


def stamp(s):
    return datetime.fromisoformat(s.removesuffix("Z"))


def parse(date):
    return datetime.fromisoformat(date).date()


def read_labels():
    daydata = records(HERE / "data/days.csv") + records(BASE / "flare/data/days.csv")
    expect([parse(r["target_utc"]) for r in daydata] == list(DATES), "Solar dates")
    files = {}
    counts = defaultdict(Counter)
    seen = set()
    previous = None
    for folder in [HERE / "data", BASE / "flare/data"]:
        for row in records(folder / "peaks.csv"):
            u = stamp(row["peak_utc"])
            expect(previous is None or u > previous, "Peak order")
            previous = u
            t = stamp(row["start_utc"])
            expect(t <= u and t.strftime("%Y%m%d%H%M") == row["flare_id"], "Flare key")
            expect(t not in seen, "Repeated flare ID")
            seen.add(t)
            platform = int(row["spacecraft"].split("-")[1])
            flux = Decimal(row["xrsb_w_m2"]) * 10000
            s = counts[u.date()]
            s["catalog"] += 1
            s["legacy"] += int(8 <= platform < 16)
            s["threshold_peaks"] += int(flux >= 1)
            s["code"] += int(row["flare_class"][0] == "X")
            s["scale"] += int(flux * (7 if platform < 16 else 10) >= 10)
        events = defaultdict(list)
        for r in records(folder / "xra.csv"):
            t = parse(r["date"])
            events[t].append(r)
            if r["peak_utc"]:
                when = t + DAY if int(r["maximum"]) < int(r["begin"]) else t
                expect(
                    parse(r["peak_utc"]) == when
                    and stamp(r["peak_utc"]).strftime("%H%M") == r["maximum"],
                    "XRA assignment",
                )
        for r in records(folder / "reports.csv"):
            key = parse(r["date"])
            expect(int(r["records"]) == len(events[key]), "XRA count")
            signature = (
                r["status"],
                tuple((e["event"], e["class"], e["peak_utc"]) for e in events[key]),
            )
            expect(key not in files or files[key] == signature, "Diverging overlap")
            files[key] = signature
    expect(len(files) == 5022, "Missing report status")
    for status, events in files.values():
        for number, cls, t in events:
            if t and cls.startswith("X"):
                counts[parse(t)]["edited"] += 1
    labels = defaultdict(list)
    for d, r in zip(DATES, daydata, strict=True):
        s = counts[d]
        ok = files[d][0] == files[d - DAY][0] == "ok"
        truth = dict(
            flux=int(s["threshold_peaks"] > 0),
            edited=int(s["edited"] > 0) if ok else -1,
            scale=int(s["scale"] > 0),
            code=int(s["code"] > 0),
        )
        for k, v in truth.items():
            labels[k].append(v)
            if k in r:
                expect(int(r[k] or -1) == v, "Label disagreement " + str(d) + " " + k)
        labels["common"].append(truth["flux"] if ok else -1)
        for k in ("catalog", "legacy", "threshold_peaks"):
            labels[k].append(s[k])
        check(r, flares=s["catalog"], threshold_peaks=s["threshold_peaks"])
        if d.year < 2023:
            check(r, legacy_peaks=s["legacy"], uncertain=int(len(set(truth.values())) > 1))
    labels = {k: np.array(v).reshape(-1, 1) for k, v in labels.items()}
    obs = {}
    for folder in [HERE / "data", BASE / "kp/data", BASE / "kp/data-2026"]:
        for r in records(folder / "observations.csv"):
            t = stamp(r["target_utc"])
            expect(t not in obs, "Repeated target")
            obs[t] = int(r["kp_thirds"])
    daily = {parse(r["target"]): r for r in records(BASE / "dispatch/data/gfz.csv")}
    trajectory = []
    for day in DATES:
        z = [obs.pop(datetime.combine(day, time(h))) for h in range(0, 24, 3)]
        s = daily[day]
        expect(abs(sum(AP[x] for x in z) - 8 * int(s["daily_ap"])) <= 4, "GFZ arithmetic")
        expect(int(max(z) >= 15) == int(s["kp_ge5"]), "Storm flag")
        trajectory.append(z)
    expect(not obs, "Future or duplicate bin")
    labels["Kp"] = np.asarray(trajectory)
    return labels


def feeds():
    roster = json.loads((HERE / "messages.json").read_bytes())
    copies = records(HERE / "messages.csv")
    expect(
        Counter((r["member"], r["sha256"]) for r in copies)
        == Counter(tuple(pair) for v in roster.values() for pair in v),
        "Raw identity",
    )
    selected = {}
    for r in copies + records(BASE / "kp/wire.csv"):
        if not r["scheduled_utc"] or r["state"] in ("kp_date", "matrix_date_conflict"):
            continue
        t = stamp(r["scheduled_utc"])
        w = stamp(r["wmo_utc"])
        h = stamp(r["issued_utc"])
        expect(
            h.date() == w.date() == t.date()
            and abs(t - h) < timedelta(hours=6)
            and t.hour in (0, 12)
            and t.minute == 30,
            "Nominal cycle",
        )
        if t not in selected:
            expect(r["state"] == "chosen", "Skipped earlier copy")
            selected[t] = (h, w, r)
        else:
            expect(r["state"] in ("revision", "repeat") and selected[t][1] <= w, "Updated prior")
    pct = {}
    for row in records(BASE / "flare/forecasts.csv"):
        if row["archive"] == "iem" and row["r3_pct"]:
            te = stamp(row["scheduled_utc"])
            expect(row["message"] == selected[te][2]["member"], "D4-D5 copy")
            pct[(te, parse(row["target_utc"]))] = int(row["r3_pct"])
    result = {"Kp": np.full((4, len(DATES), 8), -1), "R3": np.full((4, len(DATES), 1), -1)}
    marks = np.full((2, 4, len(DATES)), 99999)
    for t, (h, w, r) in selected.items():
        for offset in (1, 2):
            day = t.date() + offset * DAY
            if not DATES[0] <= day <= DATES[-1]:
                continue
            i = (day - DATES[0]).days
            j = (2 - offset) * 2 + (t.hour == 12)
            marks[:, j, i] = [(s - t) // timedelta(minutes=1) for s in [h, w]]
            result["Kp"][j, i] = [int(r[f"day{offset}_h{b:02d}"]) for b in range(0, 24, 3)]
            result["R3"][j, i, 0] = (
                int(r["r3_day" + str(offset)] or -1) if day.year < 2023 else pct.pop((t, day), -1)
            )
    expect(not pct and len(selected) == 6326, "IEM coverage")
    return marks, result


def services(data, marks, clock, default):
    h, w = marks
    r = h if clock == "printed_5" else np.maximum(h, w)
    if clock == "ordered_5":
        r = np.where((w >= h) & (abs(h) <= 60), r, 99999)
    r = r + 720 * np.arange(4)[:, None]
    r[data[:, :, 0] < 0] = 99999

    def at(i, j):
        allowed = r[: j + 1] <= TIMES[clock] + 720 * i
        ids = np.where(allowed, np.arange(j + 1)[:, None], -1).max(axis=0)
        ans = data[ids, np.arange(len(ids))].copy()
        ans[ids == -1] = default
        return ans, ids

    actual = [at(j, j) for j in range(4)]
    return actual, at


def confirm(path):
    base = table(path, "changes", "period task clock variant old new effect", 5984)
    coverage = table(path, "coverage", "period task clock cycle", 1056)
    limits = table(path, "bounds", "period old new effect scope", 704)
    differences = table(path, "conventions", "period task variant old new effect", 1408)
    states = table(path, "labels", "period", 22)
    marks, data = feeds()
    observed = read_labels()
    periods = {
        "2013-19": (2013, 2019),
        "2020-22": (2020, 2022),
        "2023-25": (2023, 2025),
        "2026Q1-Q3": (2026, 2026),
    }
    ranges = {
        k: tuple(i for i, d in enumerate(DATES) if lo <= d.year <= hi)
        for k, (lo, hi) in periods.items()
    }
    ranges.update({k + "-trim": v[:-1] for k, v in ranges.items()})
    ranges.update(
        {str(y): tuple(i for i, d in enumerate(DATES) if d.year == y) for y in range(2013, 2027)}
    )
    for key, ii in ranges.items():
        days = tuple(DATES[i] for i in ii)
        y = {k: v[list(ii)] for k, v in observed.items()}
        unavailable = y["edited"] < 0
        disputed = np.ptp(np.stack([y[k] for k in LABELS]), axis=0) != 0
        zero = y["catalog"] == 0
        check(
            states.pop((key,)),
            days=len(ii),
            bins=len(ii) * 8,
            kp5=(y["Kp"] >= 15).sum(),
            catalog=y["catalog"].sum(),
            legacy=y["legacy"].sum(),
            threshold_peaks=y["threshold_peaks"].sum(),
            no_entries=zero.sum(),
            positive=y["flux"].sum(),
            scale=y["scale"].sum(),
            code=y["code"].sum(),
            edited=(y["edited"] == 1).sum(),
            edited_known=(~unavailable).sum(),
            changed_scale=(y["scale"] != y["flux"]).sum(),
            changed_code=(y["code"] != y["flux"]).sum(),
            changed_edited=((~unavailable) & (y["edited"] != y["flux"])).sum(),
            free=disputed.sum(),
            free_wide=(disputed | zero).sum(),
        )
        for task in ("Kp", "R3"):
            main = "Kp" if task == "Kp" else "flux"
            code = marks[:, :, ii]
            original = data[task][:, ii]
            refs = {}
            for clock in TIMES:
                variants = [main]
                if clock == "wmo_5":
                    variants += (
                        ["integer"] if task == "Kp" else ["scale", "edited", "common", "code"]
                    )
                for variant in variants:
                    obs = y["Kp" if variant == "integer" else variant]
                    z = (
                        original
                        if variant != "integer"
                        else np.where(original >= 0, np.rint(original / 3).astype(int) * 3, -1)
                    )
                    svc, latest = services(z, code, clock, 6 if task == "Kp" else 5)
                    direct = [
                        np.where((index == j)[:, None], pred, -1)
                        for j, (pred, index) in enumerate(svc)
                    ]
                    if variant == main:
                        for c, (_, who) in enumerate(svc):
                            v = coverage.pop((key, task, clock, str(c)))
                            good = z[c, :, 0] >= 0
                            check(
                                v,
                                days=len(days),
                                slots=z[c].size,
                                available=good.sum(),
                                inverted=(good & (code[0, c] > code[1, c])).sum(),
                                on_time=(who == c).sum(),
                                fractional=np.count_nonzero(direct[c][direct[c] >= 0] % 3)
                                if task == "Kp"
                                else None,
                                fallback=(who == -1).sum(),
                                **{"from" + str(k): (who == k).sum() for k in range(4)},
                            )
                    for lo, hi in FLOW:
                        j, k = int(lo), int(hi)
                        before, ib = svc[j]
                        after, ia = svc[k]
                        old, io = latest(k, j)
                        for what, p, q, ip, iq in [
                            ("direct", direct[k], direct[j], None, None),
                            ("total", after, before, ia, ib),
                            ("scheduled", after, old, ia, io),
                            ("late", old, before, io, ib),
                        ]:
                            row = base.pop((key, task, clock, variant, lo, hi, what))
                            delta, valid = verify_pair(row, task, days, obs, p, q, ip, iq)
                            if clock != "wmo_5":
                                continue
                            identity = (lo, hi, what)
                            result = (delta, valid, 3 if task == "Kp" else 10000)
                            if variant == main:
                                refs[identity] = result
                                if task == "R3":
                                    flipped = (p - 100 * (1 - obs)) ** 2 - (
                                        q - 100 * (1 - obs)
                                    ) ** 2
                                    for name, free in (
                                        ("disputes", disputed),
                                        ("plus_empty", disputed | zero),
                                    ):
                                        target = limits.pop((key, lo, hi, what, name))
                                        active = valid & free
                                        add = (flipped - delta)[active]
                                        n = valid.sum()
                                        check(
                                            target,
                                            n=n,
                                            free=active.sum(),
                                            affected=np.count_nonzero(add),
                                        )
                                        if n:
                                            core = delta[valid].sum()
                                            check(
                                                target,
                                                observed=core / (10000 * n),
                                                low=(core + add[add < 0].sum()) / (10000 * n),
                                                high=(core + add[add > 0].sum()) / (10000 * n),
                                            )
                            elif variant != "common":
                                alt = differences.pop((key, task, variant, lo, hi, what))
                                verify_shift(alt, days, result, refs[identity])
    expect(not (base or coverage or limits or differences or states), "Unused cells")


def regression(path, source):
    items = records(path / "changes.csv")
    index = {
        (r["period"], r["task"], r["clock"], r["old"], r["new"], r["effect"]): r
        for r in items
        if r["variant"] in ("Kp", "flux")
    }
    comparisons = set()
    for old in records(source / "effects.csv"):
        if old["effect"] not in ("late", "total", "scheduled") or not old["clock"].startswith(
            "wmo_"
        ):
            continue
        task = {"D4": "Kp", "D5": "R3"}[old["task"]]
        key = (old["period"], task, old["clock"], old["old"], old["new"], old["effect"])
        r = index[key]
        for c in ["n", "changed", "better", "worse", "delta", "switched"]:
            check(r, **{c: float(old[c])})
        check(r, a_loss=float(old["left_loss"]), b_loss=float(old["right_loss"]))
        expect(key not in comparisons, "Repeated contrast")
        comparisons.add(key)
    expect(len(comparisons) == 2 * 2 * 4 * len(FLOW) * 3, "Later service checks")
    return len(comparisons)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--increment", type=Path, required=True)
    p.add_argument("--report", type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        confirm(a.out)
        count = regression(a.out, a.increment)
    receipt = dict(
        status="passed",
        days=len(DATES),
        later_contrasts=count,
        checks=dict(TOTAL),
        tables={f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(a.out.glob("*.csv"))},
        scope="Independent schedule, labels, paired scores, resampling and earlier implementation cross-check.",
    )
    if a.report:
        with a.report.open("x", encoding="utf8", newline="") as f:
            f.write(json.dumps(receipt, indent=2) + "\n")
    print(json.dumps(receipt))
