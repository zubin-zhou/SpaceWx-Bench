"""Exploratory extensions. Score every rule on each primary extremal mask."""

import sys, zipfile, json, csv
from collections import defaultdict
from pathlib import Path
import numpy as np
from run import ROOT, Panel, issue, KP, RADIO, write, encode, Problem, bounds, runs


def extra(folder, out):
    out.mkdir(parents=True)
    with zipfile.ZipFile(folder / "masks.zip") as z:
        store = json.loads(z.read("masks.json"))
    inputs = list(csv.DictReader((folder / "ranges.csv").open()))
    ranking = []
    front = []
    regrets = []
    random = []
    for study, roster in store["rosters"].items():
        period, clock = study.split("-")
        solar = period == "N24"
        d = Panel("D6" if solar else "KP", issue("D6" if solar else "KP", period, clock))
        assert roster == [[k, d.slots[k]] for k in d.names]
        models = RADIO if solar else KP
        n = len(roster)
        cap = n // 20
        base = dict(period=period, clock=clock, cap=cap)
        baseline = "persistence" if solar else "cal"
        problems = {m: d.problem(m, baseline)[0] for m in models}
        for limit in ("1", "2", "free"):
            grid = [
                r
                for r in inputs
                if r["period"] == period
                and r["clock"] == clock
                and r["mode"] == "primary"
                and int(r["cap"]) == cap
                and r["segments"] == limit
            ]
            losses = {m: [(0.0, m, "")] for m in models}
            for r in grid:
                a, b = r["first"], r["second"]
                losses[a].append((-float(r["minimum"]), b, r["min_id"]))
                losses[b].append((float(r["maximum"]), a, r["max_id"]))
                for side in ["min", "max"]:
                    k = r[side + "_id"]
                    key, mask = store["masks"][k]
                    assert study == key
                    gains = {m: p.value(mask) for m, p in problems.items()}
                    assert abs((gains[a] - gains[b]) / d.den - float(r[side + "imum"])) < 2.0e-8
                    for m in models:
                        d.replay(m, baseline, mask, gains[m])
                        ranking.append(
                            dict(
                                **base,
                                segments=limit,
                                first=a,
                                second=b,
                                side=side,
                                mask=k,
                                model=m,
                                reference=baseline,
                                gain=gains[m] / d.den,
                                rank=1 + sum(v > gains[m] for v in gains.values()),
                            )
                        )
            minimum = min(max(v)[0] for v in losses.values())
            for m in models:
                regret, other, w = max(losses[m])
                regrets.append(
                    dict(
                        **base,
                        segments=limit,
                        model=m,
                        regret=regret,
                        vs=other,
                        witness=w,
                        minimax=int(regret == minimum),
                    )
                )
        for b in ["midpoint"] if solar else ["tuned", "boost"]:
            a = models[0]
            p = d.problem(a, b)[0]
            # Exact number of runs needed to overturn the margin.
            v = bounds(p, [cap], list(range(1, cap + 1)))
            k = next((i for i in range(1, cap + 1) if v[cap, i][0] < 0), None)
            if k is not None:
                value, mask = v[cap, k]
                d.replay(a, b, mask, value)
                assert runs(mask) == k
                front.append(
                    dict(
                        **base,
                        first=a,
                        second=b,
                        first_runs=k,
                        before=v[cap, k - 1][0] / d.den if k > 1 else p.gain / d.den,
                        after=value / d.den,
                        indices=" ".join(map(str, mask)),
                    )
                )
            if clock not in ("header", "triples"):
                continue
            # Uniform over all subsets of this exact size. No outcomes in sampling.
            for kind in ("two", "scattered"):
                draws = 10000
                rng = np.random.default_rng(20261217 + n)
                mask = np.zeros((draws, n), bool)
                for i in range(draws):
                    if kind == "two":
                        x = int(rng.integers(1, cap))
                        l, r = sorted(rng.choice(n - cap + 1, 2, replace=False))
                        mask[i, l : l + x] = True
                        mask[i, r + x : r + cap] = True
                    else:
                        mask[i, rng.choice(n, cap, replace=False)] = True
                assert np.all(mask.sum(1) == cap)
                gains = np.full(draws, p.gain, np.int64)
                for term, val in p.terms.items():
                    gains -= val * mask[:, list(term)].all(1)
                for j in (0, int(gains.argmin()), int(gains.argmax())):
                    missing = tuple(map(int, np.flatnonzero(mask[j])))
                    assert kind != "two" or runs(missing) == 2
                    d.replay(a, b, missing, int(gains[j]))
                q = np.quantile(gains / d.den, [0.025, 0.5, 0.975])
                random.append(
                    dict(
                        **base,
                        first=a,
                        second=b,
                        kind=kind,
                        draws=draws,
                        nonpositive=int(sum(gains <= 0)),
                        lowest=gains.min() / d.den,
                        p025=q[0],
                        median=q[1],
                        p975=q[2],
                    )
                )
    for k, r in [
        ("all_models", ranking),
        ("regret", regrets),
        ("run_threshold", front),
        ("random", random),
    ]:
        write(out / (k + ".csv"), r)


if __name__ == "__main__":
    extra(*map(Path, sys.argv[1:]))
