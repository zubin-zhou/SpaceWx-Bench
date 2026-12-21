"""Optional optimizer for candidate certificates. Replay does not call a solver.
Use SciPy 1.17.1 with NumPy. Exact file sets can vary on timeout. No value is
trusted until ten.bound independently checks both inequalities in integers.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from math import gcd

import numpy as np
from common import need, save
from scipy.optimize import Bounds, LinearConstraint, linprog, milp
from ten import bound, cases, prior


def search(panel, scale, seconds):
    exposed = [v for v in panel if v["pair"]]
    gain = np.array([v["ten"] for v in exposed], float)
    m = len(exposed)
    a = np.column_stack((-gain.T / np.array(scale)[:, None], np.ones(len(scale))))
    b = -gain.sum(0) / scale
    obj = np.r_[np.zeros(m), -1.0]
    lp = linprog(obj, A_ub=a, b_ub=b, bounds=[(0.0, 1.0)] * m + [(None, None)], method="highs-ds")
    need(lp.success, lp.message)
    w = [max(0, round(-v * 10**14 * max(scale) / s)) for v, s in zip(lp.ineqlin.marginals, scale)]
    g = gcd(*w)
    best = None

    def probe(x):
        nonlocal best
        if x is None:
            return
        c = dict(
            files=sorted(v["key"] for v, f in zip(exposed, x) if f > 0.5),
            weights=[j // g for j in w],
        )
        try:
            lo, hi, *_ = bound(panel, scale, c)
        except ValueError:
            return
        if best is None or lo > best[0]:
            best = (lo, hi, c)

    probe(np.ones(m))
    probe(lp.x)
    if float(best[1] - best[0]) > 1e-6:
        fit = milp(
            obj,
            integrality=np.r_[np.ones(m), 0],
            bounds=Bounds(np.r_[np.zeros(m), -np.inf], np.r_[np.ones(m), np.inf]),
            constraints=LinearConstraint(a, -np.inf, b),
            options={"time_limit": seconds, "mip_rel_gap": 1e-7, "presolve": True},
        )
        probe(fit.x)
    return best[2]


if __name__ == "__main__":
    data, forecasts, out = map(Path, sys.argv[1:4])
    old = prior(data)
    for k, y, p, u, n, o, scale in cases(data, forecasts):
        key = k + "_" + y + "_" + u
        path = out / (key + ".json")
        if path.exists():
            continue
        c = old[u] if k == "recent" and y == "all" else search(p, scale, float(sys.argv[4]))
        lo, hi, sep, *_ = bound(p, scale, c)
        print(key, round(float(min(sep)), 5), round(float(lo), 6), round(float(hi), 6), flush=True)
        save(path, c)
