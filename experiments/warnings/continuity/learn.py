"""Fit sealed aggregation rules, with no access to test-year scores during selection."""

from argparse import ArgumentParser
import csv
import json

import numpy as np
from threadpoolctl import threadpool_limits

from panel import TASKS, PLAN, arguments, support, forecasts, hour, stamp, require
from fit import digest, hash_array
from policy import panel, options


def coefficient(x, y):
    """Best fraction of a step along one direction."""
    size = float(x @ x)
    return 0.0 if size == 0 else float(np.clip((x @ y) / size, 0.0, 1.0))


def solve(a, m, z):
    """Step directions are relative to b, target is y-b."""
    old = coefficient(a, z)
    mean = coefficient(m, z)
    pair = coefficient(a - m, z - m)
    candidates = [(0.0, 0.0), (old, 0.0), (0.0, mean), (pair, 1.0 - pair), (1.0, 0.0), (0.0, 1.0)]
    if len(z):
        sol, _, rank, _ = np.linalg.lstsq(np.column_stack([a, m]), z, rcond=None)
        if rank == 2 and min(sol) >= 0 and sum(sol) <= 1:
            candidates.append(tuple(map(float, sol)))

    def loss(item):
        u, v = item
        residual = u * a + v * m - z
        return float(residual @ residual), u, v

    _, u, v = min(loss(w) for w in candidates)
    return dict(old=old, mean=mean, both_old=u, both_mean=v)


def fit(parts, year, task):
    t = np.concatenate([d["t"][d["eligible"]] for d in parts])
    last = max(p["when"][-1] for p in parts)
    cutoff = hour(year - 1, 12, 5)
    require(last < cutoff and np.all(np.diff(t) > 0), "Chronology")
    a, m, z = (
        np.concatenate([d[key][d["eligible"]] for d in parts]) for key in ("earlier", "mean", "y")
    )
    meta = dict(
        year=year,
        task=task,
        first_year=year - 5,
        cutoff=stamp(cutoff),
        latest_release=stamp(last),
        n=sum(len(d["t"]) for d in parts),
        eligible=len(a),
        times=hash_array(t, "<i8"),
        earlier=hash_array(a),
        climate=hash_array(m),
        target=hash_array(z),
    )
    for name in options(task):
        b = np.concatenate([d["base"][name][d["eligible"]] for d in parts])
        yield dict(**meta, fallback=name, current=hash_array(b), **solve(a - b, m - b, z - b))


def train(a):
    x, kp = support(a, 2025)
    buffer = {}
    # The 2026 rule requires only the earlier periods. It can be sealed without a 2026 file.
    for prev, history in forecasts(a, through=2025):
        year = prev + 1
        buffer[prev] = history
        if year < 1980:
            continue
        cut = hour(prev, 12, 5)
        require(set(buffer) == set(range(year - 5, year)), "Training history")
        for task in TASKS:
            segments = [
                panel(h, y, task, x[: cut - hour(1963)], kp[: cut - hour(1963)], cut)
                for y, h in buffer.items()
            ]
            yield from fit(segments, year, task)
        del buffer[year - 5]
        print("Policy", year, flush=True)


def run(a):
    with threadpool_limits(limits=1):
        rows = list(train(a))
    require(len(rows) == 47 * 13, "Weight count")
    a.out.mkdir(exist_ok=False, parents=True)
    dest = a.out / "weights.csv"
    with dest.open("x", newline="", encoding="utf8") as f:
        table = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        table.writeheader()
        table.writerows(rows)
    receipt = dict(protocol=PLAN, count=len(rows), start=1980, end=2026, sha256=digest(dest))
    with (a.out / "policy.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(receipt, f, indent=2)
        f.write("\n")
    print(receipt)


if __name__ == "__main__":
    run(arguments(ArgumentParser(description=__doc__), scoring=True).parse_args())
