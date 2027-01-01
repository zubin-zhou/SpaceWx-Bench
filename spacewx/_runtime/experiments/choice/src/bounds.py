"""Independent suffix dynamic program for worst losses, regret and sensitivity to dispersion."""

import argparse
import time
from pathlib import Path

from common import PRIMARY, load, need, np, read, sha, write
from compile_scores import compiled
from dp_adapter import Problem, bounds, negative
from metrics import components, outcomes, panel, scores


def problem(d, c, metric, i, j):
    # Loss(i) minus loss(j), with a zero comparator when j=None.
    def get(z):
        if metric == "brier":
            return z[0]
        if metric == "miss":
            return z[1]
        if metric == "false":
            return z[2]
        if metric == "hours":
            return z[3] * 3
        if metric == "cost3":
            return z[1] * 3 + z[2]
        raise KeyError(metric)

    def val(z):
        a = get(z)
        return int(a[i]) - (int(a[j]) if j is not None else 0)

    return Problem(
        tuple(map(str, d.files)), val(c.base), {k: -val(v) for k, v in c.terms.items() if k}
    )


def run(d, c, q, setting, extra, full=True):
    cuts = list(map(int, np.flatnonzero(d.cuts)))
    limits = [2, "free"] if full else [2]
    if setting == "order":
        cuts = []
    den = c.den
    metrics = ["brier", "cost3"] if q is not None else ["brier"]
    if extra:
        metrics += ["miss", "false", "hours"]
    rows = []
    store0 = {}

    def actual(mask, metric):
        key = tuple(mask)
        if key not in store0:
            if q is None:
                a, den0, _ = scores(d, mask, c.keep)
                need(den0 == den, "denominator")
                data = {"brier": a}
            else:
                a = components(d, mask, q)
                data = dict(
                    brier=a[0], cost3=3 * a[1] + a[2], miss=a[1], false=a[2], hours=3 * a[3]
                )
            store0[key] = data
        return store0[key][metric]

    for metric in metrics:
        scale = den if metric == "brier" else 1
        pair = metric in ("brier", "cost3")
        for i, a in enumerate(d.models):
            for j in [None] + (list(range(d.m)) if pair else []):
                if i == j:
                    continue
                p = problem(d, c, metric, i, j)
                top = bounds(negative(p), [d.cap], limits=limits, cuts=cuts)
                for r in limits:
                    val, mask = top[d.cap, r]
                    z = actual(mask, metric)
                    need(int(z[i]) - (int(z[j]) if j is not None else 0) == -val, "DP witness")
                    rows.append(
                        dict(
                            panel=d.name,
                            view=setting,
                            score=metric,
                            runs=r,
                            method=a,
                            rival=d.models[j] if j is not None else "",
                            nominal=p.gain / scale,
                            upper=-val / scale,
                            removed=len(mask),
                            indices=" ".join(map(str, mask)),
                        )
                    )
        if pair:
            continue
        for i, m in enumerate(d.models):
            p = problem(d, c, metric, i, None)
            bot = bounds(p, [d.cap], limits=limits, cuts=cuts)
            for r in limits:
                val, mask = bot[d.cap, r]
                need(actual(mask, metric)[i] == val, "lower witness")
                rows.append(
                    dict(
                        panel=d.name,
                        view=setting,
                        score=metric + "_min",
                        runs=r,
                        method=m,
                        rival="",
                        nominal=p.gain,
                        upper=val,
                        removed=len(mask),
                        indices=" ".join(map(str, mask)),
                    )
                )
    return rows


def compute(args, name):
    d = outcomes(panel(args.bank, name))
    q = None if d.legacy else np.array(args.frozen[name.split("-")[0]]["thresholds"]["5"])
    extended = name in PRIMARY
    before = time.perf_counter()
    c = compiled(d, q)
    c.keep = None
    ledger = run(d, c, q, "both", extended, extended or d.legacy)
    for r in args.front:
        if r["panel"] != name or r["clock_rule"] != "strict" or r["roster"] != "6":
            continue
        scope = [
            z
            for z in ledger
            if z["method"] == r["model"] and z["runs"] == 2 and z["score"] == r["score"]
        ]
        worst = next(z["upper"] for z in scope if not z["rival"])
        regret = max([0] + [z["upper"] for z in scope if z["rival"]])
        need(
            abs(worst - float(r["worst"])) < 1.0e-10 and abs(regret - float(r["regret"])) < 1.0e-10,
            "DP differs from enumeration",
        )
    if extended:
        for h in [24, 48]:
            keep = d.lead == h
            c = compiled(d, keep=keep)
            c.keep = keep
            ledger.extend(run(d, c, None, str(h), False))
    print(name, len(ledger), round(time.perf_counter() - before, 3), flush=True)
    return ledger


def summarize(rows):
    out = []
    from itertools import groupby

    key0 = lambda r: (r["panel"], r["view"], r["score"], str(r["runs"]), r["method"])
    for key, group in groupby(
        sorted([r for r in rows if r["score"] in ("brier", "cost3")], key=key0), key=key0
    ):
        panel, view, score, runs, method = key
        g = list(group)
        r = next(z for z in g if not z["rival"])
        regret = max([z for z in g if z["rival"]], key=lambda z: z["upper"])
        out.append(
            dict(
                panel=panel,
                view=view,
                score=score,
                runs=runs,
                method=method,
                nominal=r["nominal"],
                worst=r["upper"],
                regret=max(regret["upper"], 0),
                rival=regret["rival"],
                signed=regret["upper"],
                indices=regret["indices"],
            )
        )
    return out


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bank", type=Path)
    p.add_argument("validation", type=Path)
    p.add_argument("test", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--jobs", type=int, default=1)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    args.front = read(args.validation / "front.csv") + read(args.test / "front.csv")
    args.frozen = load(args.validation / "seal.json")
    need(sha(args.bank / "pins.json") == args.frozen["pins"], "forecast identity")
    names = [k[:-4] for k in load(args.bank / "pins.json")]
    if args.jobs > 1:
        import itertools
        from concurrent.futures import ProcessPoolExecutor

        with ProcessPoolExecutor(args.jobs) as pool:
            ledger = sum(pool.map(compute, itertools.repeat(args), names), [])
    else:
        ledger = sum([compute(args, n) for n in names], [])
    write(args.out / "bounds.csv", ledger)
    write(args.out / "regret.csv", summarize(ledger))
