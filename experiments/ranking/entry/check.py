"""Independent checks of forecasts, cutoff order statistics, alerts and all estimates.

This verifier uses the participant's standard-library scorer. It does not
import the reference prediction, threshold, evaluation or block routines.
Requires NumPy for the stored network tensor and resampling check.
"""

import argparse
from calendar import isleap
from collections import Counter
import csv
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import json
from math import fsum, isclose
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import alerts
from alerts import require, HOUR, PANELS, observed, calibration, opportunities

FIELDS = {
    "thresholds": "era end_h service",
    "services": "era end_h service cooldown_h",
    "years": "era end_h service cooldown_h year",
    "leads": "era end_h service cooldown_h",
    "contrasts": "era end_h a b a_cooldown b_cooldown metric",
}
BASE = {"reuse_linear": "now_linear", "reuse_native": "native", "reuse_climate": "now_climate"}


def read(file):
    with file.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def reader(folder):
    registry = {}
    counts = Counter()
    fields = Counter()
    for k, cols in FIELDS.items():
        registry[k] = {}
        for row in read(folder / (k + ".csv")):
            key = tuple(row.pop(c) for c in cols.split())
            require(key not in registry[k], "Duplicate record")
            registry[k][key] = row

    def compare(k, keys, expected):
        r = registry[k].pop(tuple(map(str, keys)))
        require(r.keys() == expected.keys(), "Different columns " + str(r.keys() ^ expected.keys()))
        for col, v in expected.items():
            if isinstance(v, str) or v is None:
                require(r[col] == (v or ""), "String field " + col)
            else:
                require(
                    isclose(float(r[col]), v, rel_tol=7e-12, abs_tol=2e-12),
                    f"{k} {keys} {col}: {v} vs {r[col]}",
                )
        counts[k] += 1
        fields[k] += len(r)

    return registry, compare, counts, fields


def observations(folder, era):
    root = folder / "forecasts"
    network = root / "neural"
    first, val, test = alerts.periods(era)
    use = set(val) | set(test)
    points = {}
    # Read exact forecast issue and label keys. Do not generate or refit anything.
    with gzip.open(root / "rolling" / (era + ".csv.gz"), "rt", newline="", encoding="utf8") as f:
        for r in csv.DictReader(f):
            if r["task"] != "entry":
                continue
            t = datetime.strptime(r["target_utc"], "%Y-%m-%dT%H:%M:%SZ")
            s = (t - first) // HOUR
            if s not in use:
                continue
            at = datetime.strptime(r["issue_utc"], "%Y-%m-%dT%H:%M:%SZ")
            lead = int(r["lead"])
            require(
                at + (lead - 24) * HOUR == t and t == first + s * HOUR and at >= first, "Time key"
            )
            rec = {k: float(r[k]) for k in ("native", "inclusive", "linear", "climate")}
            rec["strict"] = float(r["strict"]) if r["strict"] else None
            require((rec["strict"] is None) == bool(int(r["missing"])), "Complete history gate")
            require((s, lead) not in points, "Duplicate date")
            points[s, lead] = rec
    manifest = json.loads((network / "manifest.json").read_bytes())
    model = manifest["methods"]
    cube = np.load(network / (era + ".npy"), mmap_mode="r", allow_pickle=False)
    require(len(points) == len(use) * 3 and len(model) == 8, "Forecast calendar")
    result = {}
    for h in (72, 48, 24):
        col = manifest["order"].index("entry" + str(h))
        for split, dates in (("v", val), ("t", test)):
            service = {}
            for s in dates:
                row = points[s, h].copy()
                latest = row.pop("strict")
                row["silent"] = latest or 0.0
                current = next(
                    (
                        points[s, t]["strict"]
                        for t in (24, 48, 72)
                        if t >= h and points[s, t]["strict"] is not None
                    ),
                    None,
                )
                for backup in ("native", "climate", "linear"):
                    if backup != "native":
                        row["now_" + backup] = row[backup] if latest is None else latest
                    row["reuse_" + backup] = row[backup] if current is None else current
                issue = (s + 24 - h) // 3
                for j, key in enumerate(model):
                    row[key] = fsum(cube[issue, col, j]) / 3
                for name, v in row.items():
                    service.setdefault(name, []).append(v)
            for u in BASE:
                service["fixed_" + u] = service[u]
            result[h, split] = service
    return result


def verify_seal(issued, cache, folder, era, compare):
    base, val, test = alerts.periods(era)
    known = observed(cache, era, True)
    sources = observations(folder, era)
    outputs = {}
    for k in (24, 48, 72):
        validation = sources[k, "v"]
        for name, v in sources[k, "t"].items():
            key = era, k, name
            model = BASE[name.removeprefix("fixed_")] if name.startswith("fixed_") else name
            threshold = calibration(val, known, validation[model])["threshold"]
            c = calibration(val, known, validation[name], threshold)
            compare("thresholds", key, dict(cutoff_from=model, **c))
            raw, sent = alerts.decide(v, threshold)
            rec = issued.pop(key)
            for code, data, fmt in zip(
                rec["hashes"], (test, v, raw, sent), ("<i8", "<f8", "B", "B"), strict=True
            ):
                require(
                    sha256(np.array(data, dtype=fmt).tobytes()).hexdigest() == code,
                    "Decision stream",
                )
            require(
                rec["threshold"] == threshold
                and rec["n"] == len(v)
                and rec["raw"] == sum(raw)
                and rec["suppressed"] == sum(raw) - sum(sent),
                "Receipt fields",
            )
            outputs[name, k] = v, raw, sent
    return outputs


def verify_summary(era, by_policy, cache, compare):
    origin, _, test = alerts.periods(era)
    events, mapping, y = opportunities(test, observed(cache, era, False))
    when_w = [origin + t * HOUR for t in test]
    when_e = [origin + t * HOUR for t in events]
    wy = np.array([t.year for t in when_w])
    ey = np.array([t.year for t in when_e])
    rows = {}
    for (name, h), (values, raw, sent) in by_policy.items():
        for cool, alarms in ((0, raw), (24, sent)):
            key = era, h, name, cool
            first = alerts.leads(test, events, mapping, alarms, h)
            d = alerts.statistics(values, alarms, y, first, mapping)
            compare("services", key, d)
            hist = Counter(v for v in first if v >= 0)
            compare(
                "leads",
                key,
                dict(start_h=h - 24, **{f"offset_{j:02d}": hist[h - 24 + j] for j in range(24)}),
            )
            for year in np.unique(wy):
                w = np.flatnonzero(wy == year)
                e = np.flatnonzero(ey == year)
                sub = lambda x, ix: list(map(x.__getitem__, ix))
                annual = alerts.statistics(
                    sub(values, w), sub(alarms, w), sub(y, w), sub(first, e), sub(mapping, e)
                )
                compare("years", key + (year,), annual)
            false = np.array([int(on and not event) for on, event in zip(alarms, y, strict=True)])
            series = {
                "recall": np.array(first) >= 0,
                "recall_6h": np.array(first) >= 6,
                "test_fpr": false,
                "false_per_100_days": false * 800,
                "brier": (np.asarray(values) - y) ** 2,
            }
            rows[h, name, cool] = d, series
    return rows, when_w, when_e, y


def align(times, years, size):
    """Make a calendar first, locate every window or event in a block second."""
    spans = []
    draws = []
    rng = np.random.default_rng(141225)
    for year in years:
        n = 365 + isleap(year)
        starts = [datetime(year, 1, 1) + timedelta(days=j) for j in range(0, n, size or 366)]
        spans.extend(starts)
        if size:
            samples = len(starts)
            draws.append(rng.multinomial(samples, np.ones(samples) / samples, 10000))
    i = (
        np.searchsorted(
            np.array(spans, dtype="datetime64[h]"),
            np.array(times, dtype="datetime64[h]"),
            side="right",
        )
        - 1
    )
    require((i >= 0).all(), "Before first block")
    return i, len(spans), np.hstack(draws).astype("d") if size else None


def check_series(data, denom, layout):
    from math import fsum

    stats = [
        dict(n=int(sum(denom)), changed=int((v != 0).sum()), delta=fsum(v) / sum(denom))
        for v in data
    ]
    for size, (idx, groups, rng) in layout.items():
        group_n = np.bincount(idx, weights=denom, minlength=groups)
        if size == 0:
            # Direct year exclusions, without using total-minus-block.
            for j, row in enumerate(stats):
                without = [
                    data[j, idx != yr].sum() / denom[idx != yr].sum()
                    for yr in range(groups)
                    if denom[idx != yr].sum()
                ]
                row.update(
                    delete_min=min(without, default=None), delete_max=max(without, default=None)
                )
            continue
        total = group_n @ rng.T
        keep = total > 0
        counts = np.stack([np.bincount(idx, weights=v, minlength=groups) for v in data])
        samples = (counts @ rng.T[:, keep]) / total[keep]
        if keep.sum() >= 9500:
            samples.sort(axis=1)
        for j, row in enumerate(stats):
            used = len(set(idx[data[j] != 0]))

            def bound(q):
                if used < 2 or keep.sum() < 9500:
                    return None
                position = q * (samples.shape[1] - 1)
                left = int(position)
                p = position - left
                return samples[j, left] * (1 - p) + samples[j, left + 1] * p

            row.update(
                {
                    f"blocks_{size}": used,
                    f"usable_{size}": int(keep.sum()),
                    f"low_{size}": bound(0.025),
                    f"high_{size}": bound(0.975),
                }
            )
    return stats


def comparisons(era, rows, windows, events, truth, compare):
    years = sorted(set(t.year for t in windows))
    calendar = {
        e: {size: align(t, years, size) for size in (0, 27, 28)}
        for e, t in ((True, events), (False, windows))
    }
    nets = "conv24 conv72 convSW convDst convMask convLate patch24 patch72".split()
    pre = [(a, b) for u, b in BASE.items() for a in (u, "fixed_" + u)]
    pre += [(u, "native") for u in ["linear", "inclusive"] + nets]
    pre += [("conv72", "conv24"), ("patch72", "patch24")]
    for k in (24, 48, 72):
        order = [(a, b, t, t) for t in (24, 0) for a, b in pre]
        order += [(key, key, 24, 0) for h, key, d in rows if h == k and d == 24]
        for metric in ("test_fpr", "false_per_100_days", "brier", "recall", "recall_6h"):
            e = metric.startswith("recall")
            weight = (
                ~np.array(truth) if metric == "test_fpr" else np.ones(len(events if e else windows))
            )
            data = []
            for a, b, i, j in order:
                left = rows[k, a, i][1][metric].astype(float)
                right = rows[k, b, j][1][metric].astype(float)
                data.append(left - right)
            values = check_series(np.stack(data), weight, calendar[e])
            for (a, b, i, j), value in zip(order, values, strict=True):
                value["a_score"] = rows[k, a, i][0][metric]
                value["b_score"] = rows[k, b, j][0][metric]
                compare("contrasts", (era, k, a, b, i, j, metric), value)


def audit(args):
    files, compare, counts, fields = reader(args.study)
    issued = json.loads((args.study / "issued.json").read_bytes())
    records = {(r["era"], r["end_h"], r["service"]): r for r in issued["records"]}
    require(len(records) == len(issued["records"]) == 189, "Warning roster")
    decisions = sum(r["n"] for r in records.values())
    panels = {}
    for era in PANELS:
        allp = verify_seal(records, args.cache, args.reference, era, compare)
        result, windows, events, truth = verify_summary(era, allp, args.cache, compare)
        comparisons(era, result, windows, events, truth, compare)
        panels[era] = {"events": len(events), "windows": len(windows), "positive": sum(truth)}
    require(not records and not any(files.values()), "Unverified results")
    d = dict(status="passed", decisions=decisions, counts=counts, fields=fields, series=panels)
    with args.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(d, f, indent=2)
        f.write("\n")
    print(d)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("study", "cache", "reference", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    audit(p.parse_args())
