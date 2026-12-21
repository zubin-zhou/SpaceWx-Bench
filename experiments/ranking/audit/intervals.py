"""Rebuild the three nested families from loss sums and counts only.

CPython 3.11 with NumPy 2.2.6. No original observations, score tables,
precomputed maxima, reference intervals or saved draws are read during build.
"""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path
import numpy as np

N = 10000
SEEDS = {28: 151231, 56: 151232}
STAGES = {"initial": 104, "followup": 150, "stress": 174}
NAMES = ("task", "period", "comparison", "part", "family", "metric")
FIELDS = (
    *NAMES,
    "width",
    "scheduled",
    "verified",
    "units",
    "active",
    "supported",
    "estimate",
    "sd",
    "omit_min",
    "omit_max",
    "critical",
    "low",
    "high",
)
ORBITS = {"psp": 100, "solo": 200}
BLOCKS = "57bc269a20fbdf5004770c286a4906884f178a2c570cfd149ec208f08541577e"


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def read_blocks(path):
    require(sha256(path.read_bytes()).hexdigest() == BLOCKS, "Block file changed")
    groups = defaultdict(dict)
    with path.open("r", encoding="utf8", newline="") as io:
        for v in csv.DictReader(io):
            name = tuple(v[k] for k in NAMES)
            width = int(v["width"])
            orb = v["task"] in ORBITS
            require(v["family"] in STAGES and v["task"] in {"Kp", "X", "Wind", *ORBITS}, name)
            require((orb and width == 0) or (not orb and width in SEEDS), name)
            index = (v["stratum"], v["unit"] if orb else int(v["unit"]))
            n, s, u = int(v["n"]), float(v["sum"]), int(v["scheduled"])
            require(np.isfinite(s) and 0 <= n <= u and u > 0 and (n > 0 or s == 0), name)
            require(index not in groups[name, width], "Duplicate unit")
            groups[name, width][index] = (n, s, u)
    names = sorted({n for n, w in groups})
    require(len(names) == 174, "Position count")
    for name in names:
        if name[0] in ORBITS:
            require(all(v[0] > 0 and i[0] == "orbit" for i, v in groups[name, 0].items()), name)
            continue
        # Every 56-day statistic must also be obtainable from adjacent 28-day sums.
        short, long = groups[name, 28], groups[name, 56]
        pairs = defaultdict(list)
        for (year, j), value in short.items():
            pairs[year, j // 2].append(value)
        require(pairs.keys() == long.keys() and len(pairs) > 0, name)
        for key, values in pairs.items():
            q = long[key]
            require(
                sum(v[0] for v in values) == q[0]
                and sum(v[2] for v in values) == q[2]
                and np.isclose(sum(v[1] for v in values), q[1], rtol=1e-12, atol=1e-10),
                "Inconsistent partition",
            )
    return names, groups


def sampling(task, keys, seed):
    """Preserve year coupling, including differing numbers of blocks per panel."""
    n = len(keys)
    if task in ORBITS:
        g = np.random.default_rng([seed, ORBITS[task]])
        return g.integers(n, size=(N, n))
    parts = []
    for year in sorted({y for y, _ in keys}):
        idx = [i for i, k in enumerate(keys) if k[0] == year]
        draw = np.random.default_rng([seed, int(year)]).random((N, len(idx)))
        parts.append(np.asarray(idx)[(draw * len(idx)).astype(int)])
    return np.hstack(parts)


def matrix(name, records):
    task = name[0]
    raw = np.array([records[k] for k in sorted(records)])
    size = raw[:, 0].astype(np.int64)
    values = raw[:, 1]
    sched, verified = int(raw[:, 2].sum()), int(size.sum())
    if task in ORBITS:
        values = values / size
        size = np.ones(len(values), dtype=np.int64)
    return values, size, sched, verified


def assess(sums, n, counts, gather):
    """Count-matrix calculation for stages one and two, direct draws for stage three."""
    tot = n.sum()
    require((tot > n).all(), "One supported unit")
    mean = sums.sum(axis=0) / tot
    removed = (sums.sum(axis=0) - sums) / (tot - n[:, None])
    if gather:
        denominator = n[counts].sum(axis=1)
        raw = sums[counts].sum(axis=1)
    else:
        frequencies = np.zeros((N, len(n)), dtype=np.int16)
        for j in range(counts.shape[1]):
            frequencies[np.arange(N), counts[:, j]] += 1
        denominator = frequencies @ n
        raw = np.zeros((N, sums.shape[1]))
        for j in range(len(n)):
            raw += frequencies[:, j, None] * sums[j]
    require((denominator > 0).all(), "Empty replicate")
    draws = raw / denominator[:, None]
    active = (np.abs(sums) > 1e-11).sum(axis=0)
    return mean, removed, draws, active


def statistics(names, records, width, stage):
    used = list(STAGES)[: list(STAGES).index(stage) + 1]
    batch = defaultdict(list)
    for name in names:
        if name[4] not in used:
            continue
        k = name, 0 if name[0] in ORBITS else width
        # Preserve the original column grouping for the order of floating-point sums.
        units = tuple(sorted(records[k]))
        vals, size, scheduled, verified = matrix(name, records[k])
        batch[name[:-1], units, tuple(size)].append((name, vals, scheduled, verified))
    sim, bulletin = np.zeros(N), np.zeros(N)
    result = []
    for (identity, keys, counts), columns in batch.items():
        task = identity[0]
        sample = sampling(task, keys, SEEDS[width])
        data = np.column_stack([col[1] for col in columns])
        mu, omit, draws, active = assess(data, np.array(counts), sample, stage == "stress")
        for j, (key, _, sched, valid) in enumerate(columns):
            sd = float(draws[:, j].std(ddof=1))
            enabled = active[j] >= 2 and sd > 1e-12
            if enabled:
                field = bulletin if task in ("X", "Kp") else sim
                np.maximum(field, abs(draws[:, j] - mu[j]) / sd, out=field)
            record = dict(zip(NAMES, key))
            record.update(
                width=width,
                scheduled=sched,
                verified=valid,
                units=len(keys),
                active=int(active[j]),
                supported=int(enabled),
                estimate=mu[j],
                sd=sd,
                omit_min=omit[:, j].min(),
                omit_max=omit[:, j].max(),
            )
            result.append(record)
    require(len(result) == STAGES[stage], "Family size")
    z = np.maximum(sim.round(10), bulletin.round(10))
    c = float(np.sort(z)[9500])
    for v in result:
        v["critical"] = c
        if v["supported"]:
            v["low"] = v["estimate"] - c * v["sd"]
            v["high"] = v["estimate"] + c * v["sd"]
    return result, sim.round(10), bulletin.round(10)


def formatted(value):
    if isinstance(value, (float, np.floating)):
        require(np.isfinite(value), "Nonfinite")
        return format(value if abs(value) > 5e-12 else 0, ".10g")
    return value


def build(path, out):
    names, records = read_blocks(path)
    out.mkdir(parents=True)
    summary = []
    for stage in STAGES:
        with (
            (out / (stage + ".csv")).open("x", encoding="utf8", newline="") as f,
            (out / (stage + "_draws.csv")).open("x", encoding="utf8", newline="") as g,
        ):
            writer = csv.DictWriter(f, fieldnames=FIELDS, lineterminator="\n")
            writer.writeheader()
            w = csv.writer(g, lineterminator="\n")
            w.writerow(["width", "draw", "physical", "bulletin"])
            for width in SEEDS:
                result, phys, bulletin = statistics(names, records, width, stage)
                for item in result:
                    writer.writerow({k: formatted(v) for k, v in item.items()})
                for i, (a, b) in enumerate(zip(phys, bulletin)):
                    w.writerow([width, i, f"{a:.10f}", f"{b:.10f}"])
                summary.append(
                    dict(
                        family=stage,
                        width=width,
                        positions=len(result),
                        supported=sum(v["supported"] for v in result),
                        critical=result[0]["critical"],
                    )
                )
    (out / "summary.json").write_bytes(
        (json.dumps(summary, indent=2, sort_keys=True) + "\n").encode()
    )
    print("Rebuilt", sum(r["positions"] for r in summary), "positions including nested families")


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("blocks", type=Path)
    ap.add_argument("out", type=Path)
    args = ap.parse_args()
    build(args.blocks, args.out)
