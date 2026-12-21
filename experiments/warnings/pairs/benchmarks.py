"""Time full 15-cell panels, including run precomputation and reconstruction."""

import sys, time, tracemalloc, math, itertools as it
from pathlib import Path
import numpy as np
from run import HERE, ROOT, issue, Panel, bounds, runs, write

sys.path.insert(0, str(HERE.parent / "checks"))
from audit import greedy, rows
from whole import intervals, segments, heuristic


def exact(p, caps):
    # f[b,k,i] best damage on first i. b=5 denotes no run cap.
    n = p.n
    c = max(caps)
    val = intervals(p, c)
    f = np.zeros((6, c + 1, n + 1), np.int64)
    ix = np.arange(n)[None, :]
    m = np.arange(1, c + 1)[:, None]
    prev = (ix - m).clip(0)
    for b in range(1, 6):
        parent = b - 1 if b < 5 else b
        for k in range(1, c + 1):
            # zero cost in invalid prefix columns can only propagate a zero.
            d = f[parent, k - m[:k], prev[:k]] + val[1 : k + 1]
            np.maximum.accumulate(np.maximum(0, d.max(axis=0)), out=f[b, k, 1:])
    out = {}
    for cap, limit in it.product(caps, (1, 2, 3, 4, "free")):
        i = n
        k = cap
        b = 5 if limit == "free" else limit
        score = int(f[b, k, i])
        lost = []
        while f[b, k, i] > 0:
            if f[b, k, i - 1] == f[b, k, i]:
                i -= 1
                continue
            parent = b - 1 if b < 5 else b
            size = next(
                j
                for j in range(1, min(i, k) + 1)
                if f[parent, k - j, max(0, i - j - 1)] + val[j, i - 1] == f[b, k, i]
            )
            lost.extend(range(i - size, i))
            i = max(0, i - size - 1)
            k -= size
            b = parent
        out[cap, limit] = p.gain - score, tuple(sorted(lost))
    return out


def solve_panel(p, caps, mode):
    if mode == "generic":
        return bounds(p, caps, (1, 2, 3, 4, "free"))
    if mode == "interval":
        return exact(p, caps)
    data = segments(p, max(caps)) if mode != "greedy" else None
    out = {}
    for k, t in it.product(caps, (1, 2, 3, 4, "free")):
        b = k if t == "free" else t
        out[k, t] = (
            greedy(p, k, b)
            if mode == "greedy"
            else heuristic(p, data, k, b, mode.startswith("balanced"), mode.endswith("swap"))
        )
    return out


def benchmark(out):
    out.mkdir(parents=True)
    old = [r for r in rows(HERE.parent / "checks/results/greedy.csv") if r["task"] == "Kp"]
    methods = ["generic", "interval", "greedy", "whole", "whole_swap", "balanced", "balanced_swap"]
    profile = []
    valid = []
    t = time.perf_counter()
    for clock, h in it.product(["header", "modified", "wmo"], [24, 48]):
        from spacewx.paired.models import fit

        fit(clock, h)
    print("Shared fit/setup s", time.perf_counter() - t, flush=True)
    for pos, (year, clock, policy) in enumerate(
        it.product(["2025", "2026"], ["header", "modified", "wmo"], ["direct", "previous", "chain"])
    ):
        meta = dict(period=year, clock=clock, policy=policy)

        def compile_panel():
            d = Panel(
                "KP", issue("KP", year, clock, depth=dict(direct=1, previous=2, chain=0)[policy])
            )
            return d, d.problem("joint", "matched")[0]

        t = time.perf_counter()
        panel, p = compile_panel()
        prep = time.perf_counter() - t
        tracemalloc.start()
        temp = compile_panel()
        space = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
        del temp
        caps = [p.n * r // 100 for r in (1, 5, 10)]
        grid = [r for r in old if all(r[k] == v for k, v in meta.items())]
        assert len(grid) == 15
        ref = solve_panel(p, caps, "generic")
        print(pos, meta, flush=True)
        order = methods[pos % len(methods) :] + methods[: pos % len(methods)]
        for method in order:
            test = lambda: solve_panel(p, caps, method)
            answer = test()
            durations = []
            for _ in range(3):
                t = time.perf_counter()
                test()
                durations.append(time.perf_counter() - t)
            tracemalloc.start()
            test()
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            end_to_end = []
            for _ in range(3):
                t = time.perf_counter()
                tmp, parsed = compile_panel()
                solve_panel(parsed, caps, method)
                end_to_end.append(time.perf_counter() - t)
                del tmp, parsed
            tracemalloc.start()
            tmp, parsed = compile_panel()
            solve_panel(parsed, caps, method)
            combined = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            del tmp, parsed
            total = float(np.median(end_to_end))
            median = float(np.median(durations))
            profile.append(
                dict(
                    **meta,
                    method=method,
                    prep=prep,
                    prep_peak=space,
                    median=median,
                    peak=peak,
                    total=total,
                    combined=combined,
                    in_2s=int(total <= 2),
                    open_pass=sum(r["refined"] == "open" and r["truth"] == "pass" for r in grid),
                )
            )
            for r in grid:
                k = int(r["cap"])
                l = r["segments"]
                b = int(l) if l != "free" else l
                base = ref[k, b][0]
                v, mask = answer[k, b]
                assert abs(base / panel.den - float(r["exact"])) < 1.0e-8
                assert (
                    len(mask) <= k
                    and runs(mask) <= (k if l == "free" else b)
                    and p.value(mask) == v >= base
                )
                assert method not in ("generic", "interval") or v == base
                assert method != "greedy" or abs(v / panel.den - float(r["score"])) < 1.0e-8
                panel.replay("joint", "matched", mask, v)
                valid.append(
                    dict(
                        key=r["key"],
                        method=method,
                        **meta,
                        cap=k,
                        segments=l,
                        refined=r["refined"],
                        truth=r["truth"],
                        score=v / panel.den,
                        exact=base / panel.den,
                        gap=(v - base) / panel.den,
                        optimal=int(v == base),
                        failure=int(v <= 0),
                        mask=" ".join(map(str, mask)),
                    )
                )
    write(out / "comparison.csv", valid)
    write(out / "profile.csv", profile)


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Enable assertions")
    benchmark(Path(sys.argv[1]))
