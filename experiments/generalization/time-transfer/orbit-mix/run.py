"""Joint sensitivity to orbit weights and unknown speeds in the D3 transfer tables."""

import argparse
import csv
from fractions import Fraction
import hashlib
from itertools import combinations, product
import json
import math
from pathlib import Path

import numpy as np
from scipy.optimize import linprog

TOL = 1e-9  # in (km/s)^2
EXACT_TOL = Fraction(1, 10**9)
RULES = ("constant", "last")
PATTERNS = tuple(a + b for a, b in product("AB?", repeat=2))
ROOT = Path(__file__).resolve().parent
DESIGN = "f55238b757267cab598c5eebdd9241ea60f1735b34406c55e96855a140ffc83f"
# Both checked copies use full-precision output from the locked replay.
LOCKS = {
    (
        "7bed5c6f1070eec82bde574550cfc775845a2aece3a2080aabe9f6c47a5e95c9",
        "3dcd9be657a769e5473faf6b2cef0a80ed80e73ce0b7a04fbf04088b70defb7e",
    ),
    (
        "e141d58055c1114e9f50da07c0d7eded27bfad89180785428a69d028801f54af",
        "7558cb60435959a3012b41abb4e0c2c62ea894df57cf37b6920dade85d73e8b0",
    ),
}


def require(test, msg):
    if not test:
        raise ValueError(msg)


def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def signs(row):
    """Classify four endpoints C_lo,C_hi,L_lo,L_hi."""
    return "".join("A" if row[k + 1] < -TOL else "B" if row[k] > TOL else "?" for k in (0, 2))


def endpoints(row, observed):
    """Keep exact decimals for the few sums which might be near a sign threshold."""
    bounds = []
    for rule in RULES:
        if observed:
            a, b = (Fraction(row[rule + "_" + k]) for k in ("a", "b"))
            lo = hi = a * a - b * b
        else:
            lo, hi = (Fraction(row[rule + "_mse_" + k]) for k in ("lo", "hi"))
        require(lo <= hi, "Inverted endpoints")
        bounds.extend([lo, hi])
    return bounds


def count_vectors(g):
    """Stars and bars. Every row encodes g ordered draws up to permutation."""
    require(2 <= g <= 11, "Use between 2 and 11 groups for exact enumeration")
    size = math.comb(2 * g - 1, g - 1)
    bars = np.empty((size, g + 1), dtype=np.int64)
    bars[:, 0] = -1
    bars[:, -1] = 2 * g - 1
    bars[:, 1:-1] = np.fromiter(
        (x for v in combinations(range(2 * g - 1), g - 1) for x in v),
        dtype=np.int64,
        count=size * (g - 1),
    ).reshape(size, g - 1)
    counts = np.diff(bars, axis=1) - 1
    facts = np.array([math.factorial(i) for i in range(g + 1)], dtype=np.int64)
    mass = facts[g] // np.prod(facts[counts], axis=1)
    require(np.all(counts >= 0) and np.all(counts.sum(axis=1) == g), "Counts")
    require(
        mass.sum() == g**g and min(mass) > 0 and np.all(mass @ counts == g**g),
        "Total or first moment",
    )
    gram = counts.T @ (mass[:, None] * counts)
    require(
        np.all(gram == g ** (g - 1) * (g - 1) + np.eye(g, dtype=np.int64) * g**g), "Cross moments"
    )
    return counts, mass


def exact_side(col, vec, bounds):
    value = sum(int(k) * x[col] for k, x in zip(vec, bounds)) / sum(map(int, vec))
    return value < -EXACT_TOL if col % 2 else value > EXACT_TOL


def enumerate_patterns(bounds, counts, mass):
    g = len(bounds)
    a = np.asarray(bounds, dtype=float)
    means = counts @ a / g
    active = np.column_stack([means[:, j] < -TOL if j % 2 else means[:, j] > TOL for j in range(4)])
    # A conservative float envelope for at most 11 dot-product terms.
    err = 128 * np.finfo(float).eps * np.maximum(1.0, np.max(np.abs(a), axis=0))
    near = np.argwhere(np.abs(means - np.array([TOL, -TOL, TOL, -TOL])) <= err)
    for i, j in near:
        active[i, j] = exact_side(j, counts[i], bounds)

    def code(j):
        require(not np.any(active[:, j] & active[:, j + 1]), "Inconsistent signs")
        return np.where(active[:, j + 1], 0, np.where(active[:, j], 1, 2))

    key = code(0) * 3 + code(2)
    results = {k: int(mass[key == i].sum()) for i, k in enumerate(PATTERNS)}
    require(sum(results.values()) == g**g, "Pattern totals")
    return results, len(near)


def ordered_six(bounds):
    """Independent check. Sum all 6^6 ordered assignments as exact integers."""
    require(len(bounds) == 6, "Six-group brute-force check")
    denom = math.lcm(EXACT_TOL.denominator, *(f.denominator for row in bounds for f in row))
    columns = [[int(x * denom) for x in col] for col in zip(*bounds)]
    limit = 6 * (denom // EXACT_TOL.denominator)
    out = dict.fromkeys(PATTERNS, 0)
    for ids in product(range(6), repeat=6):
        name = ""
        for j in [0, 2]:
            lower = sum(columns[j][i] for i in ids)
            upper = sum(columns[j + 1][i] for i in ids)
            name += "B" if lower > limit else "A" if upper < -limit else "?"
        out[name] += 1
    return out


def lp_distance(v):
    """Minimize half the L1 change in orbit weights, with an explicit simplex constraint."""
    g = len(v)
    eye = np.eye(g)
    init = np.ones(g) / g
    scale = max(1.0, np.max(abs(v)))
    fit = linprog(
        np.r_[np.zeros(g), np.full(g, 0.5)],
        A_ub=np.vstack(
            [np.hstack([eye, -eye]), np.hstack([-eye, -eye]), np.r_[v / scale, np.zeros(g)]]
        ),
        b_ub=np.r_[init, -init, TOL / scale],
        A_eq=[np.r_[np.ones(g), np.zeros(g)]],
        b_eq=[1.0],
        bounds=(0, None),
        method="highs",
        options={"primal_feasibility_tolerance": 1e-10, "dual_feasibility_tolerance": 1e-10},
    )
    if fit.status == 2:
        return None
    require(fit.success, fit.message)
    return fit.fun


def distance(adv):
    """Each entry is the lower bound on the current winner's advantage on that orbit."""
    g = len(adv)
    d = sum(adv, Fraction(0)) / g - EXACT_TOL
    require(d > 0, "Need a definite starting sign")
    check = lp_distance(np.array(adv, float))
    floor = min(adv)
    if floor > EXACT_TOL:
        require(check is None, "LP found a change where none is possible")
        return None
    # Moving mass from largest to smallest advantage gives the most reduction per unit.
    moved = Fraction(0)
    for x in sorted(adv, reverse=True):
        if x == floor or d <= 0:
            break
        delta = min(Fraction(1, g), d / (x - floor))
        d -= delta * (x - floor)
        moved += delta
    require(
        d == 0 and check is not None and abs(float(moved) - check) < 1.0e-8, "Boundary LP mismatch"
    )
    return float(moved)


def radius(values, pattern):
    out = []
    for j, w in enumerate(pattern):
        if w == "?":
            out.append(0.0)
        else:
            adv = [-b[j * 2 + 1] if w == "A" else b[j * 2] for b in values]
            out.append(distance(adv))
    out.append(min((x for x in out if x is not None), default=None))
    return ["all" if x is None else f"{x:.9f}" for x in out]


def verify(bounds, kept, row, observed):
    require(len(kept) == int(row["groups"]) == int(row["measured_groups"]), "Orbit count")
    wanted = np.array(endpoints(row, observed), float)
    actual = np.mean(np.array(bounds, float)[kept, :], axis=0)
    require(
        np.max(np.abs(wanted - actual)) < 1.0e-7,
        "Mismatch with original equal-weight or omission results",
    )
    key = signs(actual)
    require(key == signs(wanted), "Sign mismatch with source")
    code = row["measured_pattern" if observed else "full_pattern"]
    require(code == ("unresolved" if "?" in key else key), "Published winner pair differs")
    return key


def analyze(src):
    def load(name):
        with (src / name).open(newline="", encoding="utf-8") as fp:
            return list(csv.DictReader(fp))

    files = ("groups.csv", "scores.csv")
    hashes = tuple(digest(src / file) for file in files)
    require(digest(ROOT / "design.md") == DESIGN, "Check the published design")
    require(hashes in LOCKS, "Unrecognized replay. Use the two original files from main.")
    groups, scores = map(load, files)
    result = []
    checks = dict(
        design_sha256=DESIGN,
        input_sha256=dict(zip(files, hashes)),
        equal=0,
        omitted=0,
        ordered_checks=0,
        lp_checks=0,
        exact_near_limit=0,
    )
    for panel, g in (("solo", 6), ("psp", 11)):
        counts, mass = count_vectors(g)
        for contrast, phase in product(("control", "models"), ("00", "pooled")):

            def match(r):
                return (r["panel"], r["contrast"], r["phase"]) == (panel, contrast, phase)

            (base,) = filter(match, scores)
            data = list(filter(match, groups))
            blocks = sorted({r["block"] for r in data})
            lookup = {(r["block"], r["mode"]): r for r in data}
            require(len(blocks) == g and len(data) == len(lookup) == 2 * g, "Orbit identities")
            for observed in (True, False):
                bounds = [endpoints(lookup[b, "only"], observed) for b in blocks]
                key = verify(bounds, list(range(g)), base, observed)
                checks["equal"] += 1
                for j, b in enumerate(blocks):
                    verify(bounds, [i for i in range(g) if i != j], lookup[b, "omit"], observed)
                    checks["omitted"] += 1
                freq, near = enumerate_patterns(bounds, counts, mass)
                checks["exact_near_limit"] += near
                if g == 6:
                    require(freq == ordered_six(bounds), "Ordered-draw check failed")
                    checks["ordered_checks"] += 1
                dist = radius(bounds, key)
                checks["lp_checks"] += 2 - key.count("?")
                result.append(
                    dict(
                        panel=panel,
                        contrast=contrast,
                        phase=phase,
                        targets="measured" if observed else "scheduled",
                        orbits=g,
                        uniform=key,
                        vectors=len(counts),
                        draws=g**g,
                        **freq,
                        constant_tv=dist[0],
                        last_tv=dist[1],
                        pair_tv=dist[2],
                    )
                )
    require(
        len(result) == 16 and checks["omitted"] == 136 and checks["ordered_checks"] == 8, "Settings"
    )
    return result, checks


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--input", type=Path, required=True, help="Directory with groups.csv and scores.csv"
    )
    ap.add_argument("--out", type=Path, required=True, help="New output directory")
    ap.add_argument("--reference", type=Path, help="Optional comparison to a published summary.csv")
    args = ap.parse_args()
    result, checks = analyze(args.input)
    args.out.mkdir(parents=True, exist_ok=False)
    summary = args.out / "summary.csv"
    with summary.open("x", newline="", encoding="utf-8") as fp:
        writer = csv.DictWriter(fp, fieldnames=list(result[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(result)
    checks["summary_sha256"] = digest(summary)
    if args.reference:
        require(digest(args.reference) == digest(summary), "Summary differs from reference")
    (args.out / "checks.json").write_bytes(
        (json.dumps(checks, sort_keys=True, indent=2) + "\n").encode()
    )
    print("Verified 8 settings on measured dates and full schedules.", checks["summary_sha256"])


if __name__ == "__main__":
    main()
