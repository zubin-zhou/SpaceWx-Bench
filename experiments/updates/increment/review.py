"""Independent table checks. No imports from the production scoring library."""
from collections import defaultdict
import csv
import math

import numpy as np


def check(condition, msg):
    if not condition:
        raise ValueError(msg)


def rows(f):
    with f.open(encoding="ascii",newline="") as stream:
        return list(csv.DictReader(stream,strict=True))


def by(records, keys):
    result = {}
    for r in records:
        k = tuple(r[v] for v in keys.split())
        check(k not in result, f"Duplicate {k}")
        result[k] = r
    return result


class Reviewer:
    def __init__(self):
        self.counts = defaultdict(int)
        self.error = 0.

    def test(self, label, r, **values):
        for k, v in values.items():
            if isinstance(v, (float,np.floating)):
                diff = abs(float(v)-float(r[k]))
                check(math.isfinite(diff) and diff <= 2e-8,
                      f"{label} {k} {r[k]} vs {v} {list(r.values())[:3]}")
                self.error = max(self.error,diff)
            else:
                check(str(v) == r[k],f"{label} {k} {v} vs {r[k]}")
            self.counts[label] += 1

    def report(self):
        return dict(checked=dict(self.counts), fields=sum(self.counts.values()),
                    maximum_error=self.error)


def draws(sizes, seed):
    g = np.random.Generator(np.random.PCG64(seed))
    counts = np.empty((10000, sum(sizes)))
    start = 0
    for m in sizes:
        counts[:,start:start+m] = g.multinomial(m, np.repeat(1./m,m),size=10000)
        start += m
    return counts


def percentile(x, q):
    a = np.sort(x,axis=0)
    t = (len(a)-1)*q
    n = int(t)
    return a[n] + (a[n+1]-a[n])*(t-n)


def verify_bands(audit, table, estimates, bootstrap, group, width, unit, file):
    actual = [r for r in table if r["family"] == group and r["unit"] == unit and int(r["width"])==width]
    tags = [r["contrast"] for r in actual]
    check(len(tags)==len(set(tags)) and set(tags)==set(estimates)==set(bootstrap),f"Family {group}")
    sim = np.array([bootstrap[k] for k in tags]).T
    check(sim.shape == (10000,len(tags)), "Resampling count")
    mu = np.array([estimates[k] for k in tags])
    sd = np.sqrt(np.sum(np.square(sim-np.mean(sim,axis=0)),axis=0)/9999)
    good = sd > 1e-12
    z = np.max(np.abs((sim[:,good]-mu[good])/sd[good]),axis=1)
    crit = percentile(z,.95)
    lower, upper = percentile(sim,.025), percentile(sim,.975)
    for i,r in enumerate(actual):
        audit.test(file,r, size=len(tags), included=good.sum(),estimate=mu[i],
                   point_lo=lower[i] if good[i] else "",point_hi=upper[i] if good[i] else "",
                   joint_lo=mu[i]-crit*sd[i] if good[i] else "",
                   joint_hi=mu[i]+crit*sd[i] if good[i] else "",critical=crit,sd=sd[i])
