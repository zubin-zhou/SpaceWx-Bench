"""Audit from sums with an independent accumulation and reference hash comparison.

Does not import intervals.py. A frozen reference can be generated separately
from the original small tables. No original draw values are shipped here.
"""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
import numpy as np

FIELDS = [
    "task",
    "period",
    "comparison",
    "part",
    "metric",
    "width",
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
]
PATHS = {
    "initial": ("initial/bands.csv", "initial/sim_max.csv"),
    "followup": ("second/extended.csv", "second/extended_max.csv"),
    "stress": ("final/stress_bands.csv", "final/stress_max.csv"),
}
HERE = Path(__file__).resolve().parent


def check(ok, key):
    if not ok:
        raise ValueError(key)


def data(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def ids(row):
    return tuple(row[k] for k in FIELDS[:5])


def hashed(lines):
    h = sha256()
    for row in sorted(lines):
        h.update(json.dumps(row, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n")
    return h.hexdigest()


def hashes(folder, original=False):
    result = {}
    if original:
        spec = json.loads((HERE / "lock.json").read_bytes())
        for key, expected in spec["source_tables"].items():
            check(sha256((folder / key).read_bytes()).hexdigest() == expected, key)
    for name, (bands, maxima) in PATHS.items():
        scope = FIELDS + ([] if name == "initial" else ["scheduled", "verified", "family"])
        rows = list(data(folder / (bands if original else name + ".csv")))
        draws = data(folder / (maxima if original else name + "_draws.csv"))
        result[name] = dict(
            positions=len(rows),
            statistics=hashed([r[c] for c in scope] for r in rows),
            physical_maxima=hashed(
                [r["width"], r["draw"], r["z" if original else "physical"]] for r in draws
            ),
        )
    return result


def rescore(rows, width):
    # Date units are sampled by stratum. A paired weight vector follows a
    # stratum across all columns. Orbits use equal, not daily, weights.
    seed = 151231 if width == 28 else 151232
    strata = defaultdict(list)
    for r in rows:
        strata[r["stratum"]].append(r)
    num = np.zeros(10000)
    den = np.zeros(10000)
    units = []
    for label, block in sorted(strata.items()):
        orbit = label == "orbit"
        g = np.random.default_rng(
            [seed, (100 if block[0]["task"] == "psp" else 200) if orbit else int(label)]
        )
        ordered = sorted(block, key=lambda x: x["unit"] if orbit else int(x["unit"]))
        n = len(ordered)
        ix = g.integers(0, n, (10000, n)) if orbit else (g.uniform(size=(10000, n)) * n).astype(int)
        # Increment one selected unit at a time in draw order.
        sums = np.array([float(r["sum"]) for r in ordered])
        counts = np.array([int(r["n"]) for r in ordered])
        if orbit:
            sums /= counts
            counts[:] = 1
        units.extend(zip(sums, counts))
        for j in range(n):
            num += sums[ix[:, j]]
            den += counts[ix[:, j]]
    total = fsum(v for v, n in units)
    count = sum(n for v, n in units)
    omitted = [(total - v) / (count - n) for v, n in units]
    active = sum(abs(v) > 1e-11 for v, n in units)
    draws = num / den
    mean = total / count
    sd = np.std(draws, ddof=1)
    yes = int(sd > 1e-12 and active >= 2)
    rec = dict(
        estimate=mean,
        sd=sd,
        units=len(units),
        active=active,
        supported=yes,
        omit_min=min(omitted),
        omit_max=max(omitted),
        verified=sum(int(q["n"]) for q in rows),
        scheduled=sum(int(q["scheduled"]) for q in rows),
    )
    return rec, (abs(draws - mean) / sd if yes else np.zeros(len(draws)))


def audit(blocks, build, ref, out):
    expected = json.loads(ref.read_bytes())
    check(hashes(build) == expected, "Original table or physical draw mismatch")
    inputs = defaultdict(list)
    for row in data(blocks):
        for w in (28, 56) if row["width"] == "0" else (int(row["width"]),):
            inputs[ids(row), w].append(row)
    check(len(inputs) == 348, "Panel roster")
    recalculated = {k: rescore(rows, k[1]) for k, rows in inputs.items()}
    status = []
    for stage in PATHS:
        tables = list(data(build / (stage + ".csv")))
        draws = list(data(build / (stage + "_draws.csv")))
        for width in (28, 56):
            model = np.zeros(10000)
            bulletin = np.zeros(10000)
            part = [r for r in tables if int(r["width"]) == width]
            z = [r for r in draws if int(r["width"]) == width]
            for r in part:
                meta, new = recalculated[ids(r), width]
                for key, x in meta.items():
                    check(
                        np.isclose(float(r[key]), x, rtol=1e-9, atol=1e-9),
                        ("Moment", r["task"], key, r[key], x),
                    )
                if r["task"] in ("Kp", "X"):
                    bulletin = np.maximum(bulletin, new)
                else:
                    model = np.maximum(model, new)
            check([int(r["draw"]) for r in z] == list(range(10000)), "Resampling order")
            delta = max(
                float(np.max(abs(s - [float(r[k]) for r in z])))
                for k, s in (("physical", model), ("bulletin", bulletin))
            )
            check(delta < 1e-8, ("Independent draw mismatch", delta))
            vector = np.maximum(bulletin, model)
            critical = np.quantile(vector, 0.95, method="higher")
            for r in part:
                meta, _ = recalculated[ids(r), width]
                check(abs(float(r["critical"]) - critical) < 1e-8, "Critical value")
                for key, sign in (("low", -1), ("high", 1)):
                    if meta["supported"]:
                        bound = meta["estimate"] + sign * critical * meta["sd"]
                        check(
                            np.isclose(bound, float(r[key]), rtol=1e-8, atol=1e-8),
                            ("Band", key, bound),
                        )
                    else:
                        check(not r[key], "Unsupported interval")
            status.append(
                dict(
                    stage=stage,
                    width=width,
                    positions=len(part),
                    supported=sum(int(q["supported"]) for q in part),
                    critical_to_8_decimals=f"{critical:.8f}",
                    draws=len(z),
                    independent_max_error_lt_1e_8=True,
                )
            )
    return dict(
        original_hash_match=True,
        summary=status,
        block_rows=sum(1 for _ in data(blocks)),
        old_draws_total=sum(s["draws"] for s in status),
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--blocks", type=Path)
    p.add_argument("--reference", type=Path)
    p.add_argument("--make-reference", action="store_true")
    args = p.parse_args()
    if args.make_reference:
        result = hashes(args.folder, True)
    elif args.blocks and args.reference:
        result = audit(args.blocks, args.folder, args.reference, args.output)
        print(result["old_draws_total"], "prior maxima and all family hashes checked")
    else:
        p.error("Supply --blocks and --reference or specify --make-reference")
    with args.output.open("x", encoding="utf8", newline="\n") as f:
        json.dump(result, f, sort_keys=True, indent=2)
        f.write("\n")
