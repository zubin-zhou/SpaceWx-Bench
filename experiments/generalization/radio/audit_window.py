"""Independent checks on the start-of-window fits and the entire evening decision series.

This file uses the alternative parsers and estimators, with no imports from the
programs that generated the reported scores. Also tabulates how many predictions
differ on identical numeric test rows when a few earlier inputs change.
"""

from argparse import ArgumentParser
from collections import defaultdict, Counter
import csv
from datetime import datetime, timedelta
from decimal import Decimal
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reference import read, need, active, use, np, DATES, YEARS, KNOWN, FOCAL, fixed
from audit_scores import avg, count, basic, verify, omissions, resampled, bootstrap
from audit_inputs import event, documents, truths, views, verify_forecasts, KEY, signed, utc, civil

SHIFT = "564700015636bbd96ea0487d657f971e148b872056680d97734e174bc1ef6645"
EXTRA = YEARS >= 2023
PAIRS = (("combined", "original"), ("combined", "current"), ("report_service", "current"))
BEGIN = datetime(2023, 1, 1)
CATS = (("M1", Decimal("0.00001")), ("X1", Decimal("0.0001")))


def hashed(file):
    return sha256(file.read_bytes()).hexdigest()


def save(file, rows):
    with file.open("x", newline="", encoding="ascii") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def inputs(a, db, data, docs):
    original = {(r["target_utc"][:10], r["lead"]): r for r in read(a.grid / "features.csv")}
    features = defaultdict(list)
    early = defaultdict(list)
    changed = {}
    for r, u in zip(read(a.opening / "routes.csv"), read(a.opening / "features.csv"), strict=True):
        h = int(r["lead"])
        when = civil(r["target_utc"])
        require_key = when.strftime("%H:%M:%S") == "19:30:00" and h in (72, 48, 24)
        need(require_key, "Opening clock")
        trace, vals = event(when, h, db)
        need(all(trace[k] == value for k, value in r.items()) and vals == u, "Opening join")
        key = (r["target_utc"][:10], r["lead"])
        other = original[key]
        changed[key] = {k for k in list(vals)[4:] if vals[k] != other[k]}
        features[h].append(u)
        early[h].append(fixed(trace, docs))
    need(
        len(changed) == len(original) == 15063 and sum(bool(q) for q in changed.values()) == 9,
        "Shifted views",
    )
    run = json.loads(signed(a.shift / "seal.json", SHIFT))
    signed(HERE / "fit_models.py", run["script"])
    signed(HERE / "fit_opening.py", run["driver"])
    model = json.loads(gzip.decompress(signed(a.shift / "models.json.gz", run["models"])))
    eq = json.loads(signed(a.opening / "views/views.json", run["views"]))["files"]
    signed(a.shift / "predictions.csv", run["predictions"])
    predictions = {tuple(r[k] for k in KEY): r for r in read(a.shift / "predictions.csv")}
    previous = {(r["target_utc"][:10], r["lead"]): r for r in read(a.fit / "predictions.csv")}
    need(len(predictions) == len(previous) == 8490, "Shifted forecasts")
    labels = {s.replace("T20:00:", "T19:30:"): q for s, q in data.items()}
    influence = []
    for h in (24, 48, 72):
        for y in range(2019, 2027):
            train, test = views(a.opening / "views", eq, y, h, features[h], labels)
            spec = model[f"{y}-{h}"]
            verify_forecasts(train, test, spec, predictions)
            for kind in ("obs", "daily", "weekly", "both"):

                def altered(row):
                    names = changed[row["target_utc"][:10], str(h)]
                    return any(
                        k.partition("_")[0] not in ("daily", "weekly")
                        or kind == "both"
                        or k.startswith(kind + "_")
                        for k in names
                    )

                changes = sum(map(altered, train))
                for family in ("tree", "ridge"):
                    name = family + "_" + kind
                    updated = stable = held = 0
                    for q in test:
                        day = q["target_utc"][:10]
                        old = float(previous[day, str(h)][name])
                        new = float(predictions[tuple(q[k] for k in KEY)][name])
                        diff = abs(old - new) > 1e-10
                        updated += int(diff)
                        if not altered(q):
                            stable += 1
                            held += int(diff)
                    need(changes or not held, "Predictions changed without any numerical change")
                    influence.append(
                        dict(
                            year=y,
                            lead=h,
                            method=name,
                            train=len(train),
                            different_train=changes,
                            test=len(test),
                            different_test=len(test) - stable,
                            changed=updated,
                            stable_x=stable,
                            changed_on_stable_x=held,
                        )
                    )
    save(a.out / "refit.csv", influence)
    return early, predictions


def historical(a, docs, early, predictions):
    previous = defaultdict(list)
    here = {}
    forecasts = {"begin": {}, "mid": {}}
    for r in read(a.grid / "routes.csv"):
        h = int(r["lead"])
        if h % 24 == 0:
            previous[h].append(fixed(r, docs))
        if r["target_utc"] >= "2023":
            here[r["target_utc"][:10], h] = r
    mid = {(r["target_utc"][:10], int(r["lead"])): r for r in read(a.fit / "predictions.csv")}
    start = {(k[0][:10], int(k[1])): q for k, q in predictions.items()}
    for label, fc, trace in (("begin", start, early), ("mid", mid, previous)):
        for h in (24, 48, 72):
            frame = {k: np.array([row[k] for row in trace[h]]) for k in trace[h][0]}
            for k in list(next(iter(fc.values())))[3:]:
                frame[k] = np.array([float(fc[t, h][k]) if t >= "2019" else np.nan for t in DATES])
            forecasts[label][h] = frame
    return forecasts, here


def pairing(r, mask, first, second, y):
    eligible = mask & active(r["era"])
    valid = eligible & KNOWN(first) & KNOWN(second) & KNOWN(y)
    a = abs(y[valid] - first[valid])
    b = abs(y[valid] - second[valid])
    delta = a - b
    v = np.full(len(y), np.nan)
    v[valid] = delta
    v = v[active(r["era"])]
    verify(
        r,
        eligible=count(eligible),
        paired=len(a),
        mae_first=avg(a),
        mae_second=avg(b),
        delta=avg(delta),
        lower=count(delta < 0),
        same=count(delta == 0),
        higher=count(delta > 0),
    )
    if r["era"] == FOCAL:
        omissions(r, v)
    return r, v


def check_start(a, fc, y):
    batches = defaultdict(list)
    for r in read(a.before / "scores.csv"):
        tag = r["method"]
        lead = int(r["lead"])
        a0 = fc["begin"][lead]
        a1 = fc["mid"][lead]
        region = use(tag) & active(r["era"])
        raw = a0.get("raw_" + tag, a0[tag])
        old = a1.get("raw_" + tag, a1[tag])
        valid = region & KNOWN(raw) & KNOWN(y)
        d = raw[valid] - y[valid]
        verify(
            r,
            earlier_direct=count(region & KNOWN(raw)),
            midpoint_direct=count(region & KNOWN(old)),
            changed=count(region & (abs(a0[tag] - a1[tag]) > 1e-10)),
            scheduled=count(region),
            direct_mae=avg(abs(d)),
            direct_rmse=np.sqrt(avg(d**2)),
        )
        basic(r, region, a0[tag], y)
    for r in read(a.before / "contrasts.csv"):
        h = int(r["lead"])
        x, z = r["first"], r["second"]
        first = fc["begin"][h][x]
        second = fc["mid"][h][z[9:]] if z.startswith("midpoint_") else fc["begin"][h][z]
        batches[r["era"]].append(pairing(r, use(x), first, second, y))
    for era, pairs in batches.items():
        resampled(era, pairs)
    return sum(len(q) for q in batches.values())


def by_minute(visible, times):
    timeline = {}
    for item in visible:
        j = times(item)
        if j >= 270:
            continue
        order = (
            item["origin"] if item.get("kind") == "WEKOUT" else "",
            item["issued_utc"],
            item["archive_utc"],
        )
        key = (order, item["doc"])
        timeline.setdefault(max(j, 0), []).append((key, item))
    result = {}
    best = None
    for j, group in sorted(timeline.items()):
        for (order, k), record in group:
            if not best or order > best[0] or (order == best[0] and k < best[1]):
                best = (order, k, record)
        result[j] = best[2]
    return result


def replay(a, db, docs, baseline):
    # Score only after these dated selections have been compared to the segment log.
    log = defaultdict(dict)
    for r in read(a.decisions / "segments.csv"):
        group = log[r["date"], int(r["days"])]
        need(int(r["minute"]) not in group, "Segment identity")
        group[int(r["minute"])] = r
    measurements = {r["date"]: r for r in read(HERE / "data/report.csv") if r["status"] == "ready"}
    fixed_obs = {
        (r["target_utc"][:10], int(r["lead"])): r for r in read(a.info / "measurements.csv")
    }
    history = {}
    arrays = defaultdict(lambda: np.zeros((count(EXTRA), 270), dtype=int))
    count_rows = 0
    for i, day in enumerate(DATES[EXTRA]):
        t = BEGIN + timedelta(days=i)
        need(t.date().isoformat() == day, "Curve calendar")
        for n in (1, 2, 3):
            prior = t - timedelta(days=n)
            day0 = prior.replace(hour=19, minute=30)

            def tick(s):
                seconds = int((civil(s) - day0).total_seconds())
                return -(-seconds // 60)

            times = lambda q: tick(q["eligible_utc"])
            slots = {
                k: by_minute(db.get((v, t.date()), []), times)
                for k, v in (("daily", "DAYPRE"), ("weekly", "WEKOUT"), ("report", "RSGA"))
            }
            updates = {}
            for j in range(8):
                then = (prior - timedelta(days=j)).date()
                if j:
                    slots["obs" + str(j)] = by_minute(db.get(("DAYIND", then), []), times)
                other = measurements.get(then.isoformat())
                if other:
                    msg = docs[other["doc"]]
                    if min(msg["archive_utc"], msg["issued_utc"]) >= other["date"] + "T20:30:00Z":
                        pos = max(0, tick(other["release"]))
                        if pos < 270:
                            updates.setdefault(pos, []).append(other)
            found = log.pop((day, n))
            times = sorted(
                {
                    0,
                    30,
                    210,
                    270,
                    *found,
                    *updates,
                    *[k for events in slots.values() for k in events],
                }
            )
            current = {}
            recent = {}
            prev = None
            seen = 0
            for j, end in zip(times, times[1:]):
                for key, series in slots.items():
                    if j in series:
                        current[key] = series[j]
                for other in updates.get(j, []):
                    if other["date"] > recent.get("date", ""):
                        recent = other
                obs = next(
                    (current["obs" + str(k)] for k in range(1, 8) if "obs" + str(k) in current), {}
                )
                last = recent if recent.get("date", "") > obs.get("date", "") else obs
                src = next((k for k in ("daily", "weekly") if k in current), "obs")
                ordinary = int(obs.get("flux", 100))
                value = int(last.get("flux", 100))
                ids = {k: current.get(k, {}).get("doc", "") for k in ("daily", "weekly", "report")}
                entry = dict(
                    **ids,
                    obs=obs.get("doc", ""),
                    updated=last.get("doc", ""),
                    obs_date=obs.get("date", ""),
                    updated_date=last.get("date", ""),
                    source=src,
                    original=ordinary,
                    current=value,
                    same_day=int(last.get("date") == prior.date().isoformat()),
                    combined=int(current[src]["flux"]) if src != "obs" else ordinary,
                    report_service=int(current.get("report", {}).get("flux", value)),
                )
                if entry != prev or j in found:
                    need(entry != prev and j in found, "Missing or spurious segment")
                    line = found[j]
                    need(
                        line["effective"] == utc(day0 + timedelta(minutes=j))
                        and all(line[k] == str(v) for k, v in entry.items()),
                        "Minute selection",
                    )
                    seen += 1
                prev = entry
                for k in (
                    "combined",
                    "current",
                    "original",
                    "report_service",
                    "same_day",
                    "daily",
                    "weekly",
                    "report",
                ):
                    v = int(bool(entry[k])) if k in ids else entry[k]
                    arrays[n, k][i, j:end] = v
                arrays[n, "via_" + src][i, j:end] = 1
                if j in (30, 210):
                    h = 24 * n - (3 if j == 210 else 0)
                    ref = baseline[day, h]
                    ref2 = fixed_obs[day, h]
                    need(
                        all(ref[k + "_doc"] == v for k, v in ids.items())
                        and ref2["doc_0"] == entry["updated"]
                        and ref2["obs_doc"] == entry["obs"],
                        "Endpoint identity",
                    )
                    history[day, h] = entry
            need(len(found) == seen, "Segments")
            count_rows += seen
    need(not log and count_rows == 12169, "Segment count")
    return arrays, history


def curves(a, panel, y):
    lines = {
        (s["era"], int(s["days"]), s["first"], s["second"], s["clock"]): s
        for s in read(a.profile / "minute.csv")
    }
    avgdiff = {
        (s["era"], int(s["days"]), s["first"], s["second"]): s
        for s in read(a.profile / "averages.csv")
    }
    bands = {(s["era"], int(s["block"])): s for s in read(a.profile / "bands.csv")}
    for era in ("2023", "2024", "2025", "2026", FOCAL):
        marker = active(era)[EXTRA]
        truth = y[active(era)][:, None]
        groups = []
        for n in (1, 2, 3):
            for first, second in PAIRS:
                x = abs(panel[n, first][marker] - truth)
                z = abs(panel[n, second][marker] - truth)
                delta = x - z
                groups.append(delta)
                mid = np.mean(delta, axis=0)
                k = (era, n, first, second)
                verify(
                    avgdiff.pop(k),
                    targets=len(x),
                    minutes=270,
                    delta=np.mean(delta),
                    lower=count(mid < 0),
                    equal=count(mid == 0),
                    higher=count(mid > 0),
                )
                for j in range(270):
                    h, m = divmod(1170 + j, 60)
                    r = lines.pop((*k, f"{h:02d}:{m:02d}"))
                    counts = {
                        name: count(panel[n, name][marker, j])
                        for name in (
                            "daily",
                            "weekly",
                            "report",
                            "via_daily",
                            "via_obs",
                            "via_weekly",
                            "same_day",
                        )
                    }
                    verify(
                        r,
                        targets=len(x),
                        delta=mid[j],
                        mae_first=np.mean(x[:, j]),
                        mae_second=np.mean(z[:, j]),
                        minutes_to_start=n * 1440 - j,
                        minutes_to_midpoint=n * 1440 - j + 30,
                        **counts,
                    )
                    for width in (28, 56):
                        if (era, width) in bands:
                            limit = float(bands[era, width]["radius"])
                            for sign, field in ((-1, "low"), (1, "high")):
                                need(
                                    abs(float(r[field + str(width)]) - mid[j] - sign * limit)
                                    < 1.1e-8,
                                    "Band",
                                )
                        else:
                            need(not r["low56"] and not r["high56"], "Unexpected band")
        for width in [28, 56] if era == FOCAL else [28]:
            block, indices = bootstrap(era, width)
            # Direct maximum over every reported time, no column compression.
            weights = indices @ (block.sum(axis=1))
            upper = np.zeros(len(weights))
            for d in groups:
                run = indices @ (block @ d)
                maxima = np.max(abs(run / weights[:, None] - d.mean(axis=0)), axis=1)
                upper = np.maximum(upper, maxima)
            verify(
                bands[era, width],
                radius=np.quantile(upper, 0.95),
                draws=len(upper),
                blocks=len(block),
                positions=2430,
            )
    need(not lines and not avgdiff, "Minute count")


def strata(a, rows, y):
    counts = defaultdict(Counter)
    for r in read(a.peaks):
        dt = civil(r["peak_utc"])
        if (
            timedelta(minutes=-30)
            <= dt - dt.replace(hour=20, minute=0, second=0)
            < timedelta(minutes=30)
        ):
            for kind, limit in CATS:
                if Decimal(r["xrsb_w_m2"]) >= limit:
                    counts[kind][r["peak_utc"][:10]] += 1
    for r in read(a.profile / "coincidence.csv"):
        dates = DATES[active(r["era"])]
        v = counts[r["limit"]]
        verify(
            r,
            scheduled=len(dates),
            days=sum(t in v for t in dates),
            events=sum(v[t] for t in dates),
        )
    batches = defaultdict(list)
    for lead in (72, 69, 48, 45, 24, 21):
        subset = [rows[t, lead] for t in DATES[EXTRA]]
        values = {
            k: np.zeros(len(DATES)) for k in ("combined", "original", "current", "report_service")
        }
        for k in values:
            values[k][EXTRA] = [r[k] for r in subset]
        methods = {
            "current": [r["updated_date"] for r in subset],
            "original": [r["obs_date"] for r in subset],
            "target": DATES[EXTRA],
        }
        masks = {}
        for level, cutoff in CATS:
            statuses = {
                k: np.asarray([-1 if t < "2023" else int(counts[level][t] > 0) for t in dates])
                for k, dates in methods.items()
            }
            statuses["union"] = np.array(
                [-1 if -1 in z else int(1 in z) for z in zip(*statuses.values(), strict=True)]
            )
            for k, b in statuses.items():
                for i, label in enumerate(("absent", "present", "unknown")):
                    m = EXTRA.copy()
                    m[EXTRA] = b == (-1 if i == 2 else i)
                    masks["peak_" + level, k + "_" + label] = m
        for row in read(a.profile / "strata.csv"):
            if int(row["lead"]) == lead:
                m = masks[row["study"], row["sample"]]
                one, two = values[row["first"]], values[row["second"]]
                batches[row["era"]].append(pairing(row, m, one, two, y))
    for era, pairs in batches.items():
        resampled(era, pairs)
    return sum(len(z) for z in batches.values())


def run(a):
    a.out.mkdir(exist_ok=False, parents=True)
    data = truths()
    y = np.array([float(data[t + "T20:00:00Z"]["observed"]) for t in DATES])
    docs = {r["doc"]: r for r in read(HERE / "data/documents.csv")}
    db = documents()
    early, fc = inputs(a, db, data, docs)
    values, original = historical(a, docs, early, fc)
    before = check_start(a, values, y)
    series, records = replay(a, db, docs, original)
    curves(a, series, y)
    checks = strata(a, records, y)
    need(checks == 2160 and before == 1257, "Pair counts")
    out = dict(
        seal=SHIFT,
        refit=hashed(a.out / "refit.csv"),
        opening_keys=len(fc),
        opening_predictions=len(fc) * 8,
        opening_contrasts=before,
        flaring_contrasts=checks,
        decisions=count(EXTRA) * 3 * 270,
        coincidence_endpoints=len(records),
        curve_positions=5 * 2430,
        bands=6,
        source=hashed(a.peaks),
    )
    (a.out / "audit.json").write_text(
        json.dumps(out, sort_keys=True, indent=2) + "\n", encoding="ascii", newline="\n"
    )
    print(out)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for field in (
        "grid",
        "fit",
        "opening",
        "shift",
        "before",
        "info",
        "decisions",
        "profile",
        "out",
    ):
        p.add_argument("--" + field, type=Path, required=True)
    p.add_argument("--peaks", type=Path, default=HERE.parent / "flare/data/peaks.csv")
    run(p.parse_args())
