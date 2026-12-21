"""Verify the paired inspection study from the separate Kp and flare panels.

This script uses no imports from cases, proof, study, vintages or reproduce.
It checks the masks, all baseline priorities, first stopping times, full
permutation traces, endpoint witnesses and minima, including the sweep.
"""

import argparse
from collections import Counter
import csv
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from reconstruct import IDENTITY, PERIODS, require, rebuild, interval
from bound import requirements, rule_out

PROTOCOL = "fb0cd62ebd4b22f3a17fa05f124d63edda70f0a8c79c5bd046e22ea0c9085fda"
SECONDS = "4a17462584f5eca1209abdd3871793c376594e74e03117c867b2375e786af579"
RULES = ["normalized", "first", "second", "calendar"]
CATEGORIES = ["time_total", "time_scheduled", "kp_bin", "kp_day", "flare"]


def digest(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":")).encode("ascii")
    ).hexdigest()


def h(p):
    return sha256(p.read_bytes()).hexdigest()


def read(p):
    return json.loads(p.read_bytes())


def index(path, keys, archive=None):
    result = {}
    with path.open(encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            if archive and r["archive"] != archive:
                continue
            k = tuple(r[col] for col in keys.split())
            require(k not in result, ("duplicate", path, k))
            result[k] = r
    return result


def check(row, **kw):
    for k, v in kw.items():
        require(row[k] == str(v), (row["name"], row.get("second", "30"), k, row[k], v))


def check_box(row, prefix, box):
    for k, v in zip(("low1", "low2", "high1", "high2"), box or [""] * 4, strict=True):
        check(row, **{prefix + "_" + k: v})


def restored(base, terms):
    return [base[j] + sum(v[j] for v in terms.values()) for j in (0, 1)]


def bounds(base, lo, hi, truth, keys):
    return [
        base[j] + sum((truth[k] if k in keys else q[k])[j] for k in q)
        for q in (lo, hi)
        for j in (0, 1)
    ]


def consistent(box, full, j):
    if full[j] == 0:
        return box[j] == box[j + 2] == 0
    return box[j] > 0 if full[j] > 0 else box[j + 2] < 0


def orders(lo, hi):
    both = sorted(k for k in lo if lo[k] != hi[k])
    x, y = [{k: hi[k][j] - lo[k][j] for k in both} for j in (0, 1)]
    sx = sum(x.values()) or 1
    sy = sum(y.values()) or 1
    return dict(
        normalized=sorted(both, key=lambda k: -Fraction(x[k], sx) - Fraction(y[k], sy)),
        first=sorted(both, key=lambda k: (-x[k], -y[k])),
        second=sorted(both, key=lambda k: (-y[k], -x[k])),
        calendar=both,
    )


def cost(order, gains, needs):
    # The coordinatewise deficits decrease monotonically. The last
    # positive deficit fixes each marginal stopping time.
    u, v = needs
    a = b = 0
    for k in order:
        if u <= 0 and v <= 0:
            break
        a += int(u > 0)
        b += int(v > 0)
        x, y = gains[k]
        u -= x
        v -= y
    require(u <= 0 and v <= 0, "Missing records")
    return a, b, max(a, b)


def random_sample(row, active, gains, needs):
    seed = sha256(b"SpaceWx inspection 1 " + row["name"].encode("ascii")).hexdigest()
    stream = random.Random(int(seed, 16))
    costs = []
    initial = [gains[k] for k in active]
    for rep in range(1024):
        draw = list(initial)
        stream.shuffle(draw)
        a, b = needs
        n = 0
        for x, y in draw:
            if a <= 0 and b <= 0:
                break
            a -= x
            b -= y
            n += 1
        require(a <= 0 and b <= 0, "Permutation failed")
        costs.append(n)
    dist = sorted(costs)
    check(
        row,
        second=30,
        draws=1024,
        seed=seed,
        trace=digest(costs),
        sum=sum(costs),
        mean=format(sum(costs) / 1024, ".10f"),
        low=dist[25],
        high=dist[998],
        minimum=min(costs),
        maximum=max(costs),
    )


def solved(row, base, lo, hi, truth, counts):
    items, needs = requirements(base, lo, hi, truth)
    claimed = [int(row[k]) for k in ("min1", "min2", "joint_min")]
    rule_out(items, needs, claimed, counts)
    gains = {k: (x, y) for x, y, k in items}
    # Check the precise tie rule behind the union of the two shortest
    # single-objective proofs, even where that union is not unique.
    single = [sorted(gains, key=lambda k: (-gains[k][j], k))[: claimed[j]] for j in (0, 1)]
    full = restored(base, truth)
    check(
        row,
        active=sum(lo[k] != hi[k] for k in lo),
        sum1=full[0],
        sum2=full[1],
        extra_vs_max=claimed[2] - max(claimed[:2]),
        separate_union=len(set(single[0] + single[1])),
    )
    return gains, needs, full, claimed, single


def reference_at(records, period, ij, metrics, full, den, sec):
    for label, out, scale in zip(metrics, full, den, strict=True):
        task, mode = label.split("_")
        key = (task, period, ij[0], ij[1], mode, str(sec))
        r = records[key]
        require(int(r["recovered_sum"]) == out and int(r["denominator"]) == scale, ("Score", key))


def verify(folder, result, reference):
    seconds = reference / "outputs/precision/seconds.csv"
    require(h(seconds) == SECONDS and h(HERE / "protocol.md") == PROTOCOL, "Input hash")
    refs = index(seconds, "task period old new mode second", "ncei")
    require(len(refs) == 2880, "Incomplete reference scores")
    book = read(folder / "seal.json")
    report = read(result / "report.json")
    require(
        book["protocol"] == report["protocol"] == PROTOCOL
        and h(folder / "seal.json") == report["seal"],
        "Seal",
    )
    definition = {
        "panels": ("name", 60),
        "orders": ("name rule", 240),
        "witnesses": ("name goal", 180),
        "permutations": ("name", 60),
        "timing": ("name second", 1440),
    }
    counts = {k: n for k, (_, n) in definition.items()}
    require(counts == report["counts"], "Different rows")
    files = [q + ".csv" for q in counts] + ["keys.json"]
    require({q: h(result / q) for q in files} == report["sha256"], "Changed output")
    tables = {k: index(result / (k + ".csv"), schema) for k, (schema, n) in definition.items()}
    require({k: len(t) for k, t in tables.items()} == counts, "Incomplete tables")
    witness = read(result / "keys.json")
    require(len(book["files"]) == len(witness) == 60, "Coverage")
    stats = Counter()
    for category in CATEGORIES:
        for period in PERIODS:
            for i, j in combinations("0123", 2):
                name = "/".join([category, period, i + j])
                path = folder / (name.replace("/", "-") + ".json")
                require(h(path) == book["files"][path.name], "Changed order")
                base, den, metrics, lo, hi, truth, metadata = rebuild(name)
                mask = dict(
                    name=name,
                    metrics=metrics,
                    denominators=den,
                    fixed=base,
                    records=[[k, *lo[k], *hi[k]] for k in sorted(lo)],
                )
                ranks = orders(lo, hi)
                require(
                    dict(view=digest(mask), orders=ranks) == read(path), ("Mask or order", name)
                )
                row = tables["panels"][(name,)]
                check(
                    row,
                    second=30,
                    records=len(truth),
                    scale1=den[0],
                    scale2=den[1],
                    first=metrics[0],
                    second_metric=metrics[1],
                )
                check_box(row, "start", bounds(base, lo, hi, truth, set()))
                gains, needs, full, mins, single = solved(row, base, lo, hi, truth, stats)
                reference_at(refs, period, i + j, metrics, full, den, 30)
                active = set(ranks["calendar"])
                require(len(witness[name]) == 3, "Witness count")
                for m, label in enumerate(("first", "second", "both")):
                    cert = witness[name][m]
                    keys = set(cert["keys"])
                    require(
                        sorted(keys) == cert["keys"] and keys <= active and len(keys) == mins[m],
                        "Proof keys",
                    )
                    if m < 2:
                        require(keys == set(single[m]), "Marginal tie order")
                    box = bounds(base, lo, hi, truth, keys)
                    require(
                        box == cert["box"]
                        and all(consistent(box, full, x) for x in ((m,) if m < 2 else (0, 1))),
                        "Witness",
                    )
                    output = tables["witnesses"][name, label]
                    check(output, second=30, sha256=digest(cert), count=mins[m])
                    check_box(output, "end", box)
                for rule in RULES:
                    r = tables["orders"][name, rule]
                    seq = ranks[rule]
                    a, b, c = cost(seq, gains, needs)
                    check(r, second=30, first=a, second_cost=b, joint=c, excess=c - mins[2])
                    end = bounds(base, lo, hi, truth, set(seq[:c]))
                    prev = bounds(base, lo, hi, truth, set(seq[: c - 1])) if c else []
                    require(
                        all(consistent(end, full, t) for t in (0, 1))
                        and (not prev or not all(consistent(prev, full, t) for t in (0, 1))),
                        "Stop",
                    )
                    check_box(r, "before", prev)
                    check_box(r, "end", end)
                random_sample(tables["permutations"][(name,)], ranks["calendar"], gains, needs)
                if metadata:
                    for sec in range(60):
                        r = tables["timing"][name, str(sec)]
                        l0, h0, z = interval(*metadata, sec)
                        g, n, total, _, _ = solved(r, base, l0, h0, z, stats)
                        reference_at(refs, period, i + j, metrics, total, den, sec)
                        rank = ranks["normalized"] if sec < 59 else []
                        check(r, normalized=cost(rank, g, n)[2])
    return dict(
        status="passed",
        study=h(result / "report.json"),
        seal=report["seal"],
        protocol=PROTOCOL,
        reference=SECONDS,
        inputs=IDENTITY,
        rows=counts,
        permutations=60 * 1024,
        matched_scores=len(refs),
        lower_bound=stats,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("orders", "results", "reference", "out"):
        parser.add_argument("--" + k, type=Path, required=True)
    args = parser.parse_args()
    data = verify(args.orders, args.results, args.reference)
    with args.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, allow_nan=False, sort_keys=True, indent=2)
        f.write("\n")
    print(data["status"], data["rows"], data["lower_bound"], h(args.out))
