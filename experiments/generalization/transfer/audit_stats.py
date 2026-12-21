"""Resampling audit from the issued rows. Build independent statistics.
Use independent block counts, different rank calculation and critical value order.
"""

import csv
import io
import json
import zipfile
from collections import defaultdict
from datetime import date
from math import ceil
from pathlib import Path
from statistics import stdev

import numpy as np

ROOT = Path(__file__).resolve().parent
CONTRASTS = {
    "direction": ("x", "direction"),
    "raw": ("x", "raw"),
    "mid": ("x", "mid"),
    "trend": ("x", "trend"),
    "capped": ("x", "capped"),
    "vs_mid": ("mid", "direction"),
    "vs_trend": ("trend", "direction"),
}
COUNT = 10000


def audit_rows(issued, labels):
    daily = {}
    vectors = defaultdict(dict)
    for r in csv.DictReader(io.TextIOWrapper(issued)):
        target = r["target"]
        if target not in labels:
            continue
        v = labels[target]
        d = r["day"]
        errors = {
            q: abs(int(r[q]) - v) for q in ("x", "direction", "capped", "mid", "trend", "raw")
        }
        if d not in daily:
            daily[d] = [0] * 8
        daily[d][0] += 2
        for j, (left, right) in enumerate(CONTRASTS.values(), start=1):
            daily[d][j] += errors[left] - errors[right]
        if int(r["active"]):
            vectors[d][r["step"]] = errors["x"] - errors["direction"]
    return daily, {d: [v["1"], v["2"], v["3"]] for d, v in vectors.items() if len(v) == 3}


def grouped(raw, dates):
    matrix = defaultdict(lambda: np.zeros(8, dtype=int))
    for d, x in raw.items():
        matrix[dates(d)] += x
    return matrix


def month_id(d):
    return (int(d[:4]) - 1995) * 12 + int(d[5:7]) - 1


def assess(draws, observed, index, order):
    standardized = []
    sigmas = {}
    for k, sample in zip(order, draws.T, strict=True):
        sigma = stdev(sample.tolist())
        sigmas[k] = sigma
        if sigma > 1e-13:
            standardized.append(abs(sample - observed[k]) / sigma)
    critical = sorted(np.array(standardized).max(axis=0))[ceil(0.95 * (COUNT - 1))]
    for k in order:
        expected = index[k]
        m = observed[k]
        radius = critical * sigmas[k]
        for field, v in [
            ("estimate", m),
            ("low", m - radius),
            ("high", m + radius),
            ("sd", sigmas[k]),
            ("q", critical),
        ]:
            assert abs(float(expected[field]) - v) < 1.1e-8, (field, k, v, expected[field])
        assert int(expected["family"]) == len(standardized)
    return len(order)


def frequency(repeats, docs, record):
    months = defaultdict(list)
    for k, v in docs.items():
        months[month_id(k)].append(v)
    pos = np.zeros((repeats.shape[1], 2), dtype=int)
    slots = []
    for m, cases in months.items():
        pos[m] = [len(cases), np.sum(cases)]
        scores = np.asarray(cases)
        slots.extend(
            (m, int(a), int(b))
            for a, b in zip(scores.sum(axis=1), np.sort(scores, axis=0).sum(axis=1), strict=True)
        )
    count, initial = (repeats @ pos).T
    kvalues = []
    for order in [1, 2]:
        # Walk each realized positive level from high to low, updating remaining gains.
        masses = defaultdict(lambda: np.zeros(repeats.shape[1]))
        for v in slots:
            if v[order] > 0:
                masses[v[order]][v[0]] += 1
        steps = np.zeros(COUNT)
        remaining = initial.copy()
        # Distinct positive levels sorted independently of their empirical counts.
        levels = sorted(masses, reverse=True)
        freq = repeats @ np.asarray([masses[g] for g in levels]).T
        for i, term in enumerate(levels):
            amount = np.minimum(freq[:, i], np.maximum(0, np.ceil(remaining / term)))
            steps += amount
            remaining -= amount * term
        assert np.max(remaining) <= 0
        kvalues.append(steps)
    gap = kvalues[0] - kvalues[1]
    assert int(record["positive"]) == np.sum(initial > 0)
    assert int(record["separated"]) == np.sum(gap > 0)
    assert int(record["tied"]) == np.sum((gap == 0) & (initial > 0))
    assert np.min(gap) >= 0
    ordered = sorted(gap / count)
    for k, q in [("q025", 0.025), ("median", 0.5), ("q975", 0.975)]:
        assert abs(float(record[k]) - ordered[ceil(q * (COUNT - 1))]) < 5.01e-9


def recheck(path, folder):
    if not __debug__:
        raise RuntimeError("Assertions required")
    with zipfile.ZipFile(ROOT / "inputs.zip") as data:
        labels = {
            r["day"]: int(r["flux"]) * 2
            for r in csv.DictReader(io.TextIOWrapper(data.open("target.csv")))
            if r["flux"]
        }
    draws = {}
    triples = {}
    alt = {}
    with zipfile.ZipFile(path) as z:
        for name in ["B01", "B13", "N15", "N24", "N96"]:
            draws[name], triples[name] = audit_rows(z.open(name + "-base.csv"), labels)
        for name in ["both", "change_x", "change_f"]:
            changes = audit_rows(z.open("last-" + name + ".csv"), labels)[0]
            alt[name] = {
                d: [row[0]] + [row[i] - draws["N24"][d][i] for i in range(1, 8)]
                for d, row in changes.items()
            }

    def records(f):
        with (folder / (f + ".csv")).open() as file:
            return list(csv.DictReader(file))

    total = 0
    for length in [1, 3, 28, 56, 366]:
        monthly = length < 10

        def key(d):
            if monthly:
                return month_id(d)
            day = date.fromisoformat(d)
            return day.year, (day - date(day.year, 1, 1)).days // length

        levels = (
            list(range(384))
            if monthly
            else sorted(set(key(d) for panel in draws.values() for d in panel))
        )
        gen = np.random.Generator(np.random.PCG64((61600 if monthly else 95600) + length))
        if monthly:
            m = 12 // length
            a = gen.integers(0, m, COUNT * 32 * m).reshape(-1, m)
            w = np.column_stack([np.sum(a == q, axis=1) for q in range(m)]).reshape(COUNT, -1)
            w = np.repeat(w, length, axis=1).astype(float)
            for r in records("stability"):
                if int(r["months"]) == length:
                    frequency(w, triples[r["panel"]], r)
        else:
            w = gen.standard_exponential(size=COUNT * len(levels)).reshape(COUNT, -1)
        for kind, sets in [("gain", draws), ("product", alt)]:
            samples = []
            point = {}
            keys = []
            for tag, stats in sets.items():
                blocks = grouped(stats, key)
                subset = [j for j, m in enumerate(levels) if m in blocks]
                v = np.stack([blocks[levels[j]] for j in subset])
                obs = v.sum(axis=0)
                matrix = w[:, subset] @ v
                for j, k in enumerate(CONTRASTS, start=1):
                    point[tag, k] = obs[j] / obs[0]
                    samples.append(matrix[:, j] / matrix[:, 0])
                    keys.append((tag, k))
            selected = records(("means" if kind == "gain" else "bias") if monthly else "year_mix")
            index = {
                (r["panel"], r["pair"]): r
                for r in selected
                if int(r.get("days", r.get("months"))) == length
                and r.get("family_name", kind) == kind
            }
            assert set(index) == set(keys)
            total += assess(np.asarray(samples).T, point, index, keys)
    return {"bands": total, "crossing_resamples": COUNT * 10, "base_panels": len(draws)}


if __name__ == "__main__":
    import sys

    print(json.dumps(recheck(Path(sys.argv[1]), Path(sys.argv[2]))))
