"""Optional certificate discovery with SciPy. Replay needs no LP/MIP solver.

The checker uses arbitrary-precision integers and makes no use of solver status.
An unsuccessful search raises, never labels a case infeasible without a proof.
"""

import sys
from math import gcd
from pathlib import Path

import numpy as np
from archive import Archive, save
from frontier import _exclude, achieved, problem, sub, verify
from panels import offers, series
from scipy.optimize import Bounds, LinearConstraint, linprog, milp


def simple(rhs, groups, budget):
    for j, t in enumerate(rhs):
        w = [int(i == j) for i in range(len(rhs))]
        z = sum(max(v[j] for v in opts.values()) for opts in groups.values())
        if z <= t:
            return dict(weights=w, price=0)
    if budget < 0:
        return "over"


def matrix(rhs, groups):
    keys, records, limits = [], [], []
    for day, states in groups.items():
        start = len(keys)
        for files, gain in states.items():
            if files and max(gain) > 0:  # Otherwise dominated by taking nothing.
                keys.append((day, files))
                records.append(gain)
        if len(keys) > start + 1:
            limits.append((start, len(keys)))
    m = len(keys)
    scale = [max(1, max((abs(row[j]) for row in records), default=0)) for j in range(len(rhs))]
    steps = [gcd(*(row[j] for row in records)) or 1 for j in range(len(rhs))]
    need = [(t // step + 1) * step for t, step in zip(rhs, steps)]
    a = np.zeros((len(rhs) + len(limits), m))
    a[: len(rhs)] = -np.array(records, dtype=float).T / np.array(scale)[:, None]
    b = np.array([-v / s for v, s in zip(need, scale)] + [1.0] * len(limits))
    for i, (first, last) in enumerate(limits, len(rhs)):
        a[i, first:last] = 1
    return keys, scale, np.array([len(s) for _, s in keys], dtype=float), a, b


def exclude(rhs, groups, budget, depth=0):
    if budget < 0:
        return "over"
    stop = simple(rhs, groups, budget)
    if stop:
        return stop
    if depth > 36:
        raise RuntimeError("No short proof found")
    keys, scale, c, a, b = matrix(rhs, groups)
    lp = linprog(c, A_ub=a, b_ub=b, bounds=(0, 1), method="highs-ds")
    if not lp.success:
        # Maximize a common slack, yielding prices also when the relaxation is infeasible.
        extra = np.zeros(len(b) + 1)
        extra[: len(rhs)] = 1
        mat = np.column_stack((np.vstack((a, c)), extra))
        r = linprog(
            np.r_[np.zeros(len(c)), -1.0],
            A_ub=mat,
            b_ub=np.r_[b, budget],
            bounds=[(0, 1)] * len(c) + [(None, None)],
            method="highs-ds",
        )
        if not r.success:
            raise RuntimeError(r.message)
        weights, price, x = -r.ineqlin.marginals[: len(rhs)], -r.ineqlin.marginals[-1], r.x[:-1]
    else:
        weights, price, x = -lp.ineqlin.marginals[: len(rhs)], 1, lp.x
    for base in (10**6, 10**10, 10**14, 10**16):
        unit = base * max(scale)
        w = [max(0, round(unit * float(u) / s)) for u, s in zip(weights, scale)]
        fee = max(0, round(unit * float(price)))
        d = gcd(fee, *w) or 1
        cert = dict(weights=[n // d for n in w], price=fee // d)
        try:
            _exclude(rhs, groups, budget, cert)
            return cert
        except ValueError:
            pass
    day = keys[int(np.argmin(abs(x - 0.5)))][0]
    rest = groups.copy()
    states = rest.pop(day)
    return dict(
        branch=day,
        cases=[
            exclude(sub(rhs, states[s]), rest, budget - len(s), depth + 1) for s in sorted(states)
        ],
    )


def solve(p):
    maximum = sum(max(map(len, s)) for s in p.groups.values())
    impossible = simple(p.rhs, p.groups, maximum)
    if impossible:
        return dict(witness=None, exclude=impossible)
    if min(achieved(p, ())) > 0:
        return dict(witness=[], exclude="over")
    keys, _, c, a, b = matrix(p.rhs, p.groups)
    for epsilon in (0.0, 1e-6, 1e-5):
        right = b.copy()
        right[: len(p.rhs)] -= epsilon
        opt = milp(
            c,
            integrality=np.ones(len(c)),
            bounds=Bounds(0, 1),
            constraints=LinearConstraint(a, -np.inf, right),
            options=dict(mip_rel_gap=0, time_limit=60),
        )
        if opt.x is None:
            if opt.status == 2 and epsilon == 0.0:
                return dict(witness=None, exclude=exclude(p.rhs, p.groups, maximum))
            continue
        files = sorted(f for (_, s), t in zip(keys, opt.x, strict=True) if t > 0.5 for f in s)
        if min(achieved(p, files)) > 0:
            return dict(witness=files, exclude=exclude(p.rhs, p.groups, len(files) - 1))
    raise RuntimeError("Search inconclusive")


def run(path, out):
    a = Archive(path)
    menus = offers(a)
    out.mkdir(parents=True)
    for key, ev, cols, tags in series(a, menus):
        p = problem(ev, cols, "_protect_" in key)
        cert = solve(p)
        result = verify(p, cert)
        print(key, result["minimum"], result["leaves"], flush=True)
        save(out / (key + ".json"), cert)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit("python search.py inputs.zip new_certificate_directory")
    run(Path(sys.argv[1]), Path(sys.argv[2]))
