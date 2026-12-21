"""Witness and upper bound for the largest simultaneous reversal.

Release checks use only integer dot products and fractions. The optimizer
can be replaced by any algorithm that emits the same witness format.
"""

import argparse
from fractions import Fraction
from math import gcd
from itertools import product
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from matched import decimal, digest, need, panels, save, source, write


def totals(states):
    return tuple(map(sum, zip(*states, strict=True)))


def instances(archive):
    for p in panels(archive):
        p.validate()
        init = [sum(e.states[()][i] for e in p.events) for i in p.cols]
        sign = [1 if v < 0 else -1 for v in init]
        values = [
            {s: tuple(x[i] * d for i, d in zip(p.cols, sign)) for s, x in e.states.items()}
            for e in p.events
        ]
        yield p.name, "relative", p.names, values, tuple(map(abs, init))
        if p.name.startswith("radio"):
            yield p.name, "sfu", p.names, values, p.divisors


def dot(x, y):
    return sum(a * b for a, b in zip(x, y, strict=True))


def upper(values, scale, weights):
    need(
        len(weights) == len(scale)
        and all(type(k) is int and k >= 0 for k in weights)
        and sum(weights),
        "Nonnegative prices needed",
    )
    numerator = sum(max(dot(weights, row) for row in d.values()) for d in values)
    return Fraction(numerator, dot(weights, scale))


def discrete(values, scale, weights, lo, hi):
    # Enumerate sparse panels exactly, including all endpoint cases.
    variable = [tuple(d.values()) for d in values if len(d) > 1]
    if len(variable) <= 9 and all(len(d) == 2 for d in variable):
        fixed = (
            totals(d[()] for d in values if len(d) == 1)
            if len(variable) < len(values)
            else (0,) * len(scale)
        )
        optimum = max(
            min(Fraction(v, den) for v, den in zip(totals((fixed, *opts)), scale))
            for opts in product(*variable)
        )
        need(lo == optimum <= hi, "Sparse witness is not optimal")
        return optimum, optimum
    # The bottleneck column lies on one of the loss lattices. If the
    # weighted ceiling already leaves very few attainable candidates,
    # round every required numerator up to its own lattice as well.
    nominal = totals(d[()] for d in values)
    steps = [
        gcd(*(row[i] - d[()][i] for d in values for row in d.values())) for i in range(len(scale))
    ]
    candidates = {lo}
    for a, g, q in zip(nominal, steps, scale):
        if g == 0:
            if lo < Fraction(a, q) <= hi:
                candidates.add(Fraction(a, q))
            continue
        start = (lo * q - a) // g + 1
        end = (hi * q - a) // g
        if end - start > 10000:
            return lo, hi
        candidates.update(Fraction(a + g * j, q) for j in range(start, end + 1))
    for t in sorted(candidates, reverse=True):
        req = [a - g * ((a - t * q) // g) if g else a for a, g, q in zip(nominal, steps, scale)]
        if dot(weights, req) <= hi * dot(weights, scale) and all(
            x >= t * q for x, q in zip(req, scale)
        ):
            return lo, t
    raise ValueError("No achievable lattice point")


def check(values, scale, cert):
    need(
        set(cert) == {"files", "weights"} and all(type(x) is int and x > 0 for x in scale),
        "File/weight format",
    )
    weights = cert["weights"]
    files = cert["files"]
    need(isinstance(files, list) and sorted(set(files)) == files, "Miss identifiers")
    remaining = set(files)
    rows = []
    for d in values:
        state = tuple(sorted(remaining.intersection(max(d, key=len))))
        rows.append(d[state])
        remaining.difference_update(state)
    need(not remaining, "Ineligible file")
    lower = min(Fraction(x, y) for x, y in zip(totals(rows), scale, strict=True))
    separate = tuple(
        Fraction(sum(max(r[i] for r in d.values()) for d in values), den)
        for i, den in enumerate(scale)
    )
    ceiling = upper(values, scale, weights)
    need(lower <= min(ceiling, min(separate)), "Bounds crossed")
    limit = min(ceiling, min(separate))
    # The price bound, not the separate ceiling, is needed in lattice rounding.
    lower, top = discrete(values, scale, weights, lower, ceiling)
    return lower, min(top, limit), separate


def discover(values, scale):
    import numpy as np
    from scipy.optimize import Bounds, LinearConstraint, linprog, milp

    # Maximize z, the minimum oriented gap. A variable for each nonempty
    # action, plus z. Allowing fractions gives candidate upper-bound prices.
    m = len(scale)
    choices, columns, at_most_one = [], [], []
    for d in values:
        start = len(choices)
        for ids, vec in sorted(d.items()):
            if ids:
                columns.append([(a - b) / c for a, b, c in zip(d[()], vec, scale)])
                choices.append(ids)
        if len(choices) > start + 1:
            at_most_one.append(slice(start, len(choices)))
    n = len(choices)
    a = np.zeros((m + len(at_most_one), n + 1))
    a[:m, :n] = np.array(columns).T
    a[:m, -1] = 1
    for r, s in enumerate(at_most_one, m):
        a[r, s] = 1
    b = np.r_[np.array(totals(d[()] for d in values)) / scale, np.ones(len(at_most_one))]
    c = np.r_[np.zeros(n), -1.0]
    lp = linprog(c, A_ub=a, b_ub=b, bounds=[(0.0, 1.0)] * n + [(None, None)], method="highs-ds")
    need(lp.success, lp.message)
    weights = [
        max(0, round(-x * 10**14 * max(scale) / q)) for x, q in zip(lp.ineqlin.marginals[:m], scale)
    ]
    common = gcd(*weights)
    weights = [v // common for v in weights]

    def certificate(x):
        return dict(
            files=sorted(f for s, t in zip(choices, x) if t > 0.5 for f in s), weights=weights
        )

    opt = certificate(lp.x)
    lo, hi, _ = check(values, scale, opt)
    if hi - lo > Fraction(1, 1000000):
        mip = milp(
            c,
            integrality=np.r_[np.ones(n), 0],
            bounds=Bounds(np.r_[np.zeros(n), -np.inf], np.r_[np.ones(n), np.inf]),
            constraints=LinearConstraint(a, -np.inf, b),
            options={"time_limit": 45, "mip_rel_gap": 1e-8},
        )
        if mip.x is not None:
            candidate = certificate(mip.x)
            if check(values, scale, candidate)[0] > lo:
                opt = candidate
    return opt


def run(file, cert_path, out=None):
    need(
        digest(HERE / "FOLLOWUP.md")
        == "99eb8821ad688d3c43aeb48b8aabe3871f017fe7086ea4bf595f24c4d106e10c",
        "Follow-up",
    )
    discovery = out is None
    if discovery:
        cert_path.mkdir(exist_ok=True, parents=True)
    else:
        out.mkdir(parents=True)
        if cert_path.is_dir():
            proofs = {path.stem: json.loads(path.read_bytes()) for path in cert_path.glob("*.json")}
        else:
            proofs = json.loads(cert_path.read_bytes())
    rows, extra = [], []
    for name, unit, labels, states, scale in instances(source(file)):
        key = name + "_" + unit
        if discovery:
            candidate = cert_path / (key + ".json")
            if not candidate.exists():
                save(candidate, discover(states, scale))
            cert = json.loads(candidate.read_bytes())
        else:
            cert = proofs.pop(key)
        lo, hi, sep = check(states, scale, cert)
        if discovery:
            print(key, float(lo), float(hi), float(hi - lo), flush=True)
        else:
            rows.append(
                dict(
                    panel=name,
                    unit=unit,
                    weakest_separate=decimal(min(sep).numerator, min(sep).denominator),
                    feasible=decimal(lo.numerator, lo.denominator),
                    ceiling=decimal(hi.numerator, hi.denominator),
                    files=len(cert["files"]),
                    lower_exact=str(lo),
                    upper_exact=str(hi),
                    limited_by=" ".join(label for label, t in zip(labels, sep) if t == min(sep)),
                )
            )
            for j, label in enumerate(labels):
                extra.append(
                    dict(
                        panel=name,
                        unit=unit,
                        column=label,
                        maximum=str(sep[j]),
                        weight=cert["weights"][j],
                        divisor=scale[j],
                    )
                )
    if not discovery:
        need(not proofs and len(rows) == 46, "Effect panel count")
        write(out / "limits.csv", rows)
        write(out / "weights.csv", extra)
        print("Checked", len(rows), "size brackets")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("inputs", type=Path)
    ap.add_argument("proofs", type=Path)
    ap.add_argument("out", type=Path, nargs="?")
    ap.add_argument("--discover", action="store_true")
    args = ap.parse_args()
    need(args.discover == (args.out is None), "Specify output for replay only")
    run(args.inputs, args.proofs, args.out)
