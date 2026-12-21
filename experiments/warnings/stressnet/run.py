"""Run fixed model selection, exact paired tests and matched outage scenarios."""

import os

for key_ in ["OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[key_] = "1"
import argparse, json, csv, time, sys
from collections import defaultdict
from functools import lru_cache
import numpy as np
from losses import Panel, bounds, negative, runs, SCALE, SEEDS, STRATEGIES, BUDGETS, select, menu
from grid import HERE, TASKS, periods, Path, check, digest
from spacewx.core import write


def delta(panel, pair):
    c, n = pair
    check(len(c) == 1, "One classical selection")
    loss = panel.response(n) - len(n) * panel.response(c)
    return loss, panel.compile(loss), SCALE * len(n)


def status(v, lo, hi):
    if v == 0:
        return "nominal_tie"
    edge = lo if v > 0 else -hi
    return "reversal" if edge < 0 else "tie" if edge == 0 else "preserved"


def masks(panel):
    n = panel.n
    cap = n * 5 // 100
    rng = np.random.default_rng(20261217)
    x = np.zeros((n - cap + 1 + 2000, n), bool)
    for i in range(n - cap + 1):
        x[i, i : i + cap] = True
    for i in range(n - cap + 1, len(x)):
        x[i, rng.choice(n, cap, replace=False)] = True
    return x


def mechanisms(d, winners):
    x = masks(d)
    hits = np.stack([x[:, t].all(1) for t in d.terms], axis=1).astype(np.int64)
    rows = []
    for (strategy, budget), pair in winners.items():
        raw, p, den = delta(d, pair)
        scores = p.gain - hits @ np.array([p.terms.get(t, 0) for t in d.terms], dtype=np.int64)
        for i in (0, len(scores) - 2001, len(scores) - 2000, len(scores) - 1):
            d.replay(raw, np.flatnonzero(x[i]).tolist(), scores[i])
        for tag, v in zip(["window", "uniform"], [scores[:-2000], scores[-2000:]]):
            rows.append(
                dict(
                    task=d.k,
                    period=d.t,
                    strategy=strategy,
                    budget=budget,
                    mechanism=tag,
                    cap=d.n * 5 // 100,
                    samples=len(v),
                    nominal=p.gain / den,
                    mean=float(v.mean() / den),
                    low=v.min() / den,
                    high=v.max() / den,
                    reversed=int((np.sign(v) * np.sign(p.gain) < 0).sum()),
                    ties=int((v == 0).sum()),
                )
            )
    return rows


def band(panel, pair):
    c, n = pair
    idx = panel.start
    row = np.mean([panel.loss[m][idx] for m in n], axis=0) - panel.loss[c[0]][idx]
    times = np.array([t[:10] for t in panel.g.target], dtype="datetime64[D]")
    block = (times - times.min()).astype(int) // 28
    count = int(block.max()) + 1
    gen = np.random.default_rng(20261217)
    draws = gen.multinomial(count, np.full(count, 1 / count), size=2000)
    estimates = []
    for group in sorted(set(panel.g.group)):
        valid = (panel.g.group == group) & (panel.w > 0)
        size = np.bincount(block[valid], minlength=count)
        numerator = np.bincount(block[valid], weights=row[valid], minlength=count)
        check((draws @ size > 0).all(), "Empty bootstrap")
        estimates.append((draws @ numerator) / (draws @ size))
    a, b = np.quantile(np.mean(estimates, axis=0), [0.025, 0.975])
    return dict(
        task=panel.k, period=panel.t, blocks=count, nominal=float(panel.w @ row), lo=a, hi=b
    )


def run_task(k, folder, bank):
    started = time.perf_counter()
    out = folder / k
    out.mkdir(parents=True)
    validation = []
    choices = []
    val = Panel(k, "val", bank)
    winners = select(val, validation, choices)
    write(out / "validation.csv", validation)
    write(out / "choices.csv", choices)
    print(k, "validation fixed", flush=True)
    results = []
    modes = []
    bands = []
    thresholds = []
    papers = []
    traces = {}
    rosters = {}
    fixed = {}
    for m in ("ridge", "boost"):
        options = [v for v in validation if v["candidate"].startswith(m + "_")]
        fixed[m] = (min(options, key=lambda v: v["full"])["candidate"],)
    for t in periods(k)[1:]:
        d = Panel(k, t, bank)
        print(k, d.labels(), flush=True)
        meta = d.labels()
        caps = [d.n * r // 100 for r in (1, 5, 10)]
        rosters[t] = [[f, d.slots[f]] for f in d.names]
        primary = winners["full", 6]
        modes.extend(mechanisms(d, winners))
        bands.append(band(d, primary))
        cache = {}

        def save_trace(panel, mask, score, raw, cap, lim, cuts):
            check(len(mask) <= cap and (lim == "free" or runs(mask, cuts) <= lim), "Budget")
            panel.replay(raw, mask, score)
            obj = [t, list(mask)]
            token = digest(json.dumps(obj).encode())[:24]
            check(traces.setdefault(token, obj) == obj, "Hash collision")
            return token

        def evaluate(panel, pair, mode, strategy="full", budget=6, cuts=()):
            c, n = pair
            raw, p, den = delta(panel, pair)
            first = mode == "primary" and (strategy, budget) == ("full", 6)
            key = (pair, tuple(cuts), panel is d)
            if key not in cache:
                sizes = (
                    list(range(caps[-1] + 1)) if first else caps if mode == "primary" else [caps[1]]
                )
                limits = (1, 2, "free") if mode == "primary" else (2,)
                cache[key] = (
                    bounds(p, sizes, limits, cuts),
                    bounds(negative(p), sizes, limits, cuts),
                )
            low, high = cache[key]
            if first:
                for lim in (1, 2, "free"):
                    for kind in ["tie_or_flip", "flip"]:
                        found = ""
                        for step in range(caps[-1] + 1):
                            margin = low[step, lim][0] if p.gain > 0 else high[step, lim][0]
                            if margin < 0 or (margin == 0 and kind == "tie_or_flip"):
                                found = step
                                break
                        thresholds.append(
                            dict(
                                task=k,
                                period=t,
                                runs=lim,
                                criterion=kind,
                                cap=found,
                                through=caps[-1],
                                nominal=p.gain / den,
                            )
                        )

            def measures(mask):
                classic = panel.measure(c, mask)
                neural = panel.measure(n, mask)
                check(
                    abs((neural - classic) - p.value(mask) / den) < len(panel.y) * 1.1 / SCALE,
                    "Raw loss replay",
                )
                return classic, neural

            a, b = measures(())
            combos = (
                [(i, j) for i in (0, 1, 2) for j in (1, 2, "free")]
                if mode == "primary"
                else [(1, 2)]
            )
            for i, lim in combos:
                cap = caps[i]
                lo, L = low[cap, lim]
                minus_hi, H = high[cap, lim]
                hi = -minus_hi
                check(lo <= p.gain <= hi, "Missing nominal solution")
                x, y = measures(L)
                u, v = measures(H)
                results.append(
                    dict(
                        **meta,
                        strategy=strategy,
                        budget=budget,
                        mode=mode,
                        classic=c[0],
                        neural="|".join(n),
                        percent=(1, 5, 10)[i],
                        cap=cap,
                        runs=lim,
                        baseline_classic=a,
                        baseline_neural=b,
                        nominal=p.gain / den,
                        low=lo / den,
                        high=hi / den,
                        low_classic=x,
                        low_neural=y,
                        high_classic=u,
                        high_neural=v,
                        status=status(p.gain, lo, hi),
                        low_count=len(L),
                        high_count=len(H),
                        low_id=save_trace(panel, L, lo, raw, cap, lim, cuts),
                        high_id=save_trace(panel, H, hi, raw, cap, lim, cuts),
                    )
                )

        evaluate(d, primary, "primary")
        for (s, b), pair in winners.items():
            if (s, b) != ("full", 6):
                evaluate(d, pair, "primary", s, b)
        for seed, m in zip(SEEDS, primary[1]):
            evaluate(d, (primary[0], (m,)), "seed_" + str(seed))
        for m in fixed:
            evaluate(d, (fixed[m], primary[1]), "fixed_" + m)
        evaluate(d, primary, "calendar_gaps", cuts=tuple(d.cuts))
        alt = Panel(k, t, bank, "alternative")
        evaluate(alt, primary, "recover_prior" if k == "D6" else "own_fallback")
        print(k, t, len(results), "settings", round(time.perf_counter() - started, 2), flush=True)
    for name, records in [
        ("ranges", results),
        ("scenarios", modes),
        ("bands", bands),
        ("thresholds", thresholds),
    ]:
        write(out / (name + ".csv"), records)
    (out / "masks.json").write_text(
        json.dumps(dict(rosters=rosters, masks=traces), sort_keys=True, separators=(",", ":")),
        encoding="utf8",
    )
    print(k, "done", len(traces), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("tasks", nargs="+", choices=TASKS)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--bank", type=Path, default=HERE / "bank")
    args = p.parse_args()
    for k in args.tasks:
        run_task(k, args.out, args.bank)
