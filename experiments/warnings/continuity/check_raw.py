"""Rebuild lead and block sufficient statistics from the hourly archives.

This implementation uses explicit UTC keys and arrays, without the panel,
learning or aggregation modules. It fits no model. For resampling and direct
service scores see check_results.py.
"""

from argparse import ArgumentParser
from collections import Counter
from datetime import datetime, timedelta
import csv
import gzip
from hashlib import sha256
from io import BytesIO
import json
import math
from pathlib import Path
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
ORIGIN = datetime(1970, 1, 1)
H = timedelta(hours=1)
FIRST = (datetime(1963, 1, 1) - ORIGIN) // H
STATS = Counter()
INDICES = ("Dst", "Kp", "entry")
HORIZONS = (24, 48, 72)
DELAYS = {"Dst": 2, "Kp": 4, "entry": 1}
BASE = ("native", "inclusive", "linear", "climate")
FIXED = {"immediate": (0.0, 0.0), "replace": (1.0, 0.0), "half": (0.5, 0.0), "shrink": (0.0, 0.5)}
CORE = {"early": (1975, 1984), "historical": (1997, 2009), "recent": (2023, 2025)}


def read(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


def indexed(rows, *names):
    d = {tuple(r[n] for n in names): r for r in rows}
    need(len(d) == len(rows), "Duplicate index")
    return d


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def check(row, **values):
    for k, v in values.items():
        s = row[k]
        if isinstance(v, (float, np.floating)):
            need(math.isclose(float(s), float(v), rel_tol=2e-10, abs_tol=1e-9), (k, s, v))
        else:
            need(str(s) == str(v), (k, s, v))
        STATS["fields"] += 1


def load(p):
    return json.loads(p.read_bytes())


def digest(x, fmt="<f8"):
    return sha256(np.asarray(x, dtype=fmt).tobytes()).hexdigest()


def start(year):
    return (datetime(year, 1, 1) - ORIGIN) // H


def finish(year):
    return start(year + 1) if year < 2026 else start(2026) + 273 * 24


def stamp(t):
    return (ORIGIN + int(t) * H).isoformat() + "Z"


def data(a, last):
    hist = HERE.parent / "dst-history"
    lock = {**load(hist / "decision/lock.json")["years"], **load(hist / "lock.json")["years"]}
    extra = load(HERE / "version.json")["prefix_sha256"] if last == 2026 else None
    items = []
    for year in range(1963, last + 1):
        src = (
            a.cache
            if year <= 1984
            else a.history
            if year <= 2009
            else a.extra
            if year in (2010, 2026)
            else a.recent
        )
        name = "omni2_2026_Jan-Sep.dat" if year == 2026 else "omni2_%d.dat" % year
        b = (src / name).read_bytes()
        need(
            sha256(b).hexdigest() == (extra if year == 2026 else lock[str(year)]["sha256"]),
            name + " content",
        )
        lines = b.splitlines()
        need(len(lines) == finish(year) - start(year), name + " length")
        d = np.empty((len(lines), 6))
        for i, line in enumerate(lines):
            cells = line.split()
            need(list(map(int, cells[:3])) == [year, 1 + i // 24, i % 24], "Time grid")
            d[i] = [float(cells[j]) for j in (40, 24, 23, 16, 8, 38)]
        items.append(d)
    z = np.concatenate(items)
    x = z[:, :5].copy()
    x[x == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
    need(np.isfinite(x[:, 0]).all(), "Dst")
    kp = np.full(len(x), np.nan)
    for level in range(28):
        kp[z[:, 5] == round(level * 10 / 3)] = level / 3
    need(np.isfinite(kp).all() and np.array_equal(kp, np.repeat(kp[::3], 3)), "Kp")
    hit = np.flatnonzero(x[:, 0] <= -50)
    entry = hit[(np.diff(hit, prepend=-24) > 24) & (hit >= 24)]
    info = load(a.basis / "summary.json")["verifications"]
    for folder in info:
        path = HERE.parent / "kp" / folder / "observations.csv"
        prior = read(path)
        gfz = np.array([int(r["kp_thirds"]) for r in prior])
        times = [
            (datetime.fromisoformat(r["target_utc"][:-1]) - ORIGIN) // H - FIRST for r in prior
        ]
        err = np.abs(gfz - np.rint(kp[times] * 3))
        check(
            info[folder],
            n=len(times),
            changed=np.count_nonzero(err),
            max_difference_thirds=int(err.max()),
            sha256=sha256(path.read_bytes()).hexdigest(),
        )
    STATS["hours"] = len(kp)
    return x, kp, entry


def truth(source, task, t, lead):
    i = t - FIRST + lead
    x, kp, hours = source
    if task == "Dst":
        return x[i, 0]
    if task == "Kp":
        return kp[i]
    return np.searchsorted(hours, i) - np.searchsorted(hours, i - 24)


def windows(x, t):
    h = sha256()
    missing = []
    for begin in range(0, len(t), 5000):
        sample = t[begin : begin + 5000, None] - FIRST
        idx = sample - np.arange(2, 26)
        need(idx.min() >= 0 and np.all(idx.max(1) == sample[:, 0] - 2), "Lag window")
        inputs = np.column_stack([signal[idx] for signal in x.T])
        h.update(inputs.astype("<f8", copy=False).tobytes())
        missing.extend(np.isnan(inputs).sum(1))
    return h.hexdigest(), np.asarray(missing)


def prove_fold(source, receipt, t, task, lead, year):
    limit = start(year) - 27 * 24
    stride = 1 if task == "Dst" else 3
    release = lead + DELAYS[task]
    history = np.arange(start(year - 11), limit, stride)
    allowed = history[history + release < limit]
    # No annual training target or feature can cross this boundary.
    need(np.max(allowed) + release < limit <= np.min(t), "Future label")
    x, miss = windows(source[0][: limit - FIRST], allowed)
    values = truth(source, task, allowed, lead)
    z, gaps = windows(source[0], t)
    check(
        receipt,
        year=year,
        task=task,
        lead=lead,
        n=len(allowed),
        complete=np.count_nonzero(miss == 0),
        valid=len(t),
        first_issue=stamp(t[0]),
        last_issue=stamp(t[-1]),
        cutoff=stamp(limit),
        last_available=stamp(allowed[-1] + release),
        x=x,
        y=digest(values),
        z=z,
        times=digest(allowed, "<i8"),
        complete_times=digest(allowed[miss == 0], "<i8"),
    )
    STATS["folds"] += 1
    return gaps, float(values.mean())


def panels(a, source, last, leads):
    origin = load(a.rolling / "forecast.json")
    ranges = {**CORE, "interval1": (1985, 1996), "interval2": (2010, 2022)}
    if last == 2026:
        ranges["extension"] = (2026, 2026)
    for cohort, (begin, end) in sorted(ranges.items(), key=lambda d: d[1]):
        if cohort in CORE:
            folder = a.rolling
            expected = origin["files"][cohort]
            meta = [r for r in origin["folds"] if r["era"] == cohort]
        else:
            folder = a.forecasts
            obj = load(folder / (cohort + ".json"))
            expected = obj["sha256"]
            meta = obj["folds"]
            need(
                obj["protocol"] == sha256((HERE / "protocol.md").read_bytes()).hexdigest(),
                "Historical protocol",
            )
        by_fold = indexed(meta, "year", "task", "lead")
        file = folder / (cohort + ".csv.gz")
        with gzip.open(file, "rb") as f:
            raw = f.read(64 * 1024**2)
        need(sha256(raw).hexdigest() == expected, "Sealed forecast bytes")
        df = pd.read_csv(BytesIO(raw), float_precision="round_trip")
        need((df.era == cohort).all(), "Band")
        df["tick"] = pd.to_datetime(df.issue_utc, utc=True).astype("int64") // 3600000000000
        df["target"] = pd.to_datetime(df.target_utc, utc=True).astype("int64") // 3600000000000
        i = 0
        for year in range(begin, end + 1):
            series = {}
            for task in INDICES:
                for k in HORIZONS:
                    stop = finish(year) - k + (task == "entry")
                    final = finish(year) if year < end and cohort in CORE else stop
                    t = np.arange(start(year), final, 3)
                    d = df.iloc[i : i + len(t)]
                    i += len(t)
                    need(
                        (d.task == task).all()
                        and (d.lead == k).all()
                        and np.array_equal(t, d.tick),
                        "Schedule",
                    )
                    need(np.array_equal(d.target, t + k - 24 * (task == "entry")), "Target")
                    miss, baseline = prove_fold(
                        source, by_fold.pop((year, task, k)), t, task, k, year
                    )
                    pred = d.strict.to_numpy()
                    need(
                        np.array_equal(d.missing, miss)
                        and np.array_equal(~np.isnan(pred), miss == 0),
                        "Gate",
                    )
                    need(
                        np.array_equal(pred[miss == 0], d.native.to_numpy()[miss == 0])
                        and (d.climate == baseline).all(),
                        "Strict prediction or mean",
                    )
                    keep = t < stop
                    t = t[keep]
                    y = truth(source, task, t, k)
                    values = {"tick": t, "target": d.target.to_numpy()[keep], "truth": y}
                    for model in (*BASE, "strict"):
                        v = d[model].to_numpy()[keep]
                        values[model] = v
                        use = np.isfinite(v)
                        need(
                            (use.all() or model == "strict")
                            and (task != "entry" or np.all((v[use] >= 0) & (v[use] <= 1))),
                            "Prediction range",
                        )
                        err = v[use] - y[use]
                        check(
                            leads.pop((str(year), task, str(k), model)),
                            scheduled=len(y),
                            direct=use.sum(),
                            absolute=float(abs(err).sum()),
                            sq=float(np.square(err).sum()),
                            positives=int(y[use].sum()) if task == "entry" else "",
                            predicted=float(v[use].sum()) if task == "entry" else "",
                        )
                    series[task, k] = values
                    STATS["predictions"] += len(t)
            yield year, series
            if year in (1975, 1985, 1997, 2010, 2023, 2026):
                print("Checked through", year, flush=True)
        need(len(df) == i and not by_fold, "Unused forecasts or receipts")


def align(series, year, task, x):
    frames = [series[task, k] for k in HORIZONS]
    common = np.intersect1d(
        np.intersect1d(frames[0]["target"], frames[1]["target"]), frames[2]["target"]
    )
    pos = [np.searchsorted(z["target"], common) for z in frames]
    t = frames[0]["tick"][pos[0]]
    need(t[0] == start(year) + 48 and np.all(np.diff(t) == 3), "Complete triples")
    y = frames[0]["truth"][pos[0]]
    current, mid, earlier = [z["strict"][i] for z, i in zip(frames, pos, strict=True)]
    fail = np.isnan(current)
    take48 = fail & np.isfinite(mid)
    take72 = fail & np.isnan(mid) & np.isfinite(earlier)
    gate = take48 | take72
    old = np.where(take48, mid, earlier)
    mean = np.where(take48, frames[1]["climate"][pos[1]], frames[2]["climate"][pos[2]])
    backups = {m: frames[0][m][pos[0]] for m in BASE}
    if task == "Dst":
        backups["persistence"] = x[t - FIRST - 2, 0]
    when = t + 24 + DELAYS[task]
    block = (t - start(year)) // 672
    next_year = when < start(year + 1) - 27 * 24
    boundaries = np.flatnonzero(np.diff(block) | (np.diff(next_year).astype(int))) + 1
    for name, backup in backups.items():
        present = np.where(fail, backup, current)
        archive = np.where(gate, old, present)
        climate = np.where(gate, mean, present)
        regions = []
        for j in np.split(np.arange(len(y)), boundaries):
            region = (int(block[j[0]]), int(next_year[j[0]]))
            meta = dict(
                n=len(j),
                failed=fail[j].sum(),
                use48=take48[j].sum(),
                use72=take72[j].sum(),
                last_release=stamp(when[j[-1]]),
            )
            e = present[j] - y[j]
            a = archive[j] - present[j]
            m = climate[j] - present[j]
            meta.update(
                s0=float(sum(e * e)),
                ga=float(sum(e * a)),
                gm=float(sum(e * m)),
                aa=float(sum(a * a)),
                am=float(sum(a * m)),
                mm=float(sum(m * m)),
            )
            regions.append((region, meta))
        yield (
            name,
            regions,
            dict(
                t=t,
                y=y,
                when=when,
                a=archive,
                m=climate,
                b=present,
                gate=gate,
                block=block,
                fail=fail,
                mid=take48,
                old=take72,
            ),
        )


def certify(row, key, records):
    y, _, _ = key
    limit = start(y) - 27 * 24
    when = np.concatenate([u["when"] for u in records])
    use = (when < limit) & np.concatenate([u["gate"] for u in records])
    get = lambda s: np.concatenate([u[s] for u in records])[use]
    check(
        row,
        cutoff=stamp(limit),
        first_year=y - 5,
        n=(when < limit).sum(),
        eligible=use.sum(),
        latest_release=stamp(when[when < limit][-1]),
        times=digest(get("t"), "<i8"),
        current=digest(get("b")),
        earlier=digest(get("a")),
        climate=digest(get("m")),
        target=digest(get("y")),
    )
    a, m, z = get("a"), get("m"), get("y")
    b = get("b")
    for names in [("old", None), (None, "mean"), ("both_old", "both_mean")]:
        u, v = [float(row[s]) if s else 0.0 for s in names]
        need(0 <= u <= 1 and 0 <= v <= 1 and u + v <= 1, "Feasibility")
        user = (1 - u - v) * b + u * a + v * m
        vertices = [b] + ([a] if names[0] else []) + ([m] if names[1] else [])
        for point in vertices:
            prod = (user - z) * (point - user)
            need(float(prod.sum()) >= -1e-9 * max(1.0, abs(prod).sum()), "Improving direction")
        STATS["policy_checks"] += 1


def validate(a):
    last = load(a.basis / "summary.json")["last"]
    src = data(a, last)
    leads = indexed(read(a.basis / "horizons.csv"), "year", "task", "lead", "model")
    moments = indexed(
        read(a.basis / "blocks.csv"), "year", "task", "fallback", "block", "trainable"
    )
    weights = indexed(read(a.basis / "weights.csv"), "year", "task", "fallback")
    history = {}
    service = {}
    for year, series in panels(a, src, last, leads):
        for task in INDICES:
            for name, parts, panel in align(series, year, task, src[0]):
                key = year, task, name
                history[key] = panel
                for (block, included), facts in parts:
                    check(moments.pop((str(year), task, name, str(block), str(included))), **facts)
                    STATS["moments"] += 1
                rules = dict(FIXED)
                if year >= 1980:
                    r = weights[(str(year), task, name)]
                    rules.update(
                        learn_old=(float(r["old"]), 0.0),
                        learn_mean=(0.0, float(r["mean"])),
                        both=(float(r["both_old"]), float(r["both_mean"])),
                    )
                if 1979 <= year <= 2025:
                    test = year + 1
                    certify(
                        weights[(str(test), task, name)],
                        (test, task, name),
                        [history[q, task, name] for q in range(test - 5, test)],
                    )
                sums = {"n": np.bincount(panel["block"])}
                y = panel["y"]
                for method, (u, v) in rules.items():
                    pred = (
                        panel["b"] + u * (panel["a"] - panel["b"]) + v * (panel["m"] - panel["b"])
                    )
                    sums[method] = np.bincount(panel["block"], weights=(y - pred) ** 2)
                service[key] = sums
        if year >= 1979:
            history = {k: v for k, v in history.items() if k[0] > year - 4}
    need(not moments and not leads and len(weights) == 611, "Unused records")
    return service


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("basis", "cache", "history", "recent", "extra", "forecasts", "rolling", "out"):
        p.add_argument("--" + k, required=True, type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        checked = validate(a)
    a.out.mkdir(parents=True, exist_ok=False)
    with (a.out / "check.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(dict(status="passed", checks=dict(STATS)), indent=2) + "\n")
    with (a.out / "direct.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(
            [
                dict(year=y, task=t, fallback=n, columns={s: z.tolist() for s, z in obj.items()})
                for (y, t, n), obj in checked.items()
            ],
            f,
            allow_nan=False,
        )
    print(dict(STATS))
