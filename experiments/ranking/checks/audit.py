"""Rebuild the 300 decisions from published inputs. No dependency on a working cache."""

import json
import sys
import time
import tracemalloc
from collections import Counter
from pathlib import Path

here = Path(__file__).resolve().parent
root = here.parents[1]
ep = here.parent / "episodes"
sys.path[:0] = [str(ep), str(here.parent / "linked")]
from feeds import install, issue, rows, save, table
from outages import chain, combine, constrained, need, runs, solve
from panels import instances, measures


def greedy(p, k, b):
    # Keep exact marginal damages up to date using only terms touching the addition.
    remaining = [[] for i in range(p.n)]
    for term, c in p.terms.items():
        if len(term) > 1:
            for i in term:
                remaining[i].append((term, c))
    gain = p.gain
    best = (gain, ())
    costs = p.singles()
    used = set()
    count = 0
    for _ in range(k):
        top = None
        for i, w in enumerate(costs):
            if i in used:
                continue
            after = count + 1 - (i - 1 in used) - (i + 1 in used)
            if after <= b and (top is None or w > top[0]):
                top = (w, i, after)
        if not top:
            break
        cost, i, count = top
        gain -= cost
        used.add(i)
        for term, c in remaining[i]:
            left = [u for u in term if u not in used]
            if len(left) == 1:
                costs[left[0]] += c
        if gain < best[0]:
            best = gain, tuple(sorted(used))
    return best


def exact(p, k, b):
    return solve(p, [k])[k] if b >= k else constrained(p, [k], [b])[k, b]


def verify(p, r, idx):
    z = r["segments"]
    k = int(r["cap"])
    b = k if z == "free" else int(z)
    x, l, h, a = [
        int(r[t + "_num"]) for t in ["shared", "separate", "replay_additive", "additive"]
    ]
    den = int(r["denominator"])
    witness = idx[r["key"]]
    need(p.value(witness[0]) == x and p.value(witness[1]) == h, "published replay")
    g, mask = greedy(p, k, b)
    need(len(mask) <= k and runs(mask) <= b and p.value(mask) == g and x <= g, "greedy replay")
    screen = "pass" if l > 0 else "fail" if h <= 0 else "open"
    final = "fail" if g <= 0 else screen
    if final == "open" and r["policy"] == "direct":
        need(x == a and p.width == 0, "linear")
        final = "linear"
    return dict(
        key=r["key"],
        task=r["task"],
        period=r["period"],
        clock=r["clock"],
        policy=r["policy"],
        rate=r["rate"],
        segments=z,
        cap=k,
        screen=screen,
        refined=final,
        truth="pass" if x > 0 else "fail",
        separate_error=int((l > 0) != (x > 0)),
        additive_error=int((a > 0) != (x > 0)),
        greedy_fail=int(g <= 0),
        optimal=int(g == x),
        gap="%.9f" % ((g - x) / den),
        score="%.9f" % (g / den),
        exact="%.9f" % (x / den),
        indices=" ".join(map(str, mask)),
    )


def test_identity():
    # Same schedule and per-lead rows. A fixed reference scores 1 on each use.
    # A good option scores 0. An exhausted service scores 1. Budget one, total gain.
    def score(order1, order2):
        return solve(
            chain(("a", "b"), [(order1, [1] * len(order1), 0), (order2, [1] * len(order2), 0)]),
            [1],
        )[1][0]

    assert score([0], [0]) == 0 and score([0], [1]) == 1
    # The two alternatives share time evidence and prediction values across archives.
    # Both primaries give +1; two backups differ in merit. Swapping backup rank changes the minimum.
    assert [
        solve(chain(("a", "b", "c"), [(o, [v[i] for i in o], 0)]), [1])[1][0]
        for o, v in [([0, 1, 2], [1, 1, -1]), ([0, 2, 1], [1, 1, -1])]
    ] == [1, -1]


def main(out, source, profile=False):
    test_identity()
    data = source / "data"
    if not data.exists():
        source.mkdir(parents=True, exist_ok=True)
        install(root / "kits/SpaceWx-Bench-Decisions.zip", data)
        issue(data, source)
    out.mkdir(parents=True)
    idx = json.loads((ep / "results/grid/witnesses.json").read_bytes())["indices"]
    curves = list(rows(ep / "results/grid/curves.csv"))
    checks = []
    measurements = []
    roster = {}
    for key, parts, counts, gaps in instances(data, source):
        task, sample, period, clock, policy = key
        if sample != "scheduled":
            continue
        weights, den = measures(task, counts, [1] * len(parts))
        p = combine(parts, weights)
        roster["/".join([task, period, clock])] = p.reports
        grid = [
            r
            for r in curves
            if tuple(r[t] for t in ("task", "sample", "period", "clock", "policy")) == key
            and r["adjacency"] == "eligible"
            and r["rate"] in ("1", "5", "10")
        ]
        assert len(grid) == 15
        for r in grid:
            assert int(r["denominator"]) == den and int(r["nominal_num"]) == p.gain
            checks.append(verify(p, r, idx))
        if profile:
            # Separate one batch per method on the same compiled input. Include witness checks.
            caps = sorted({int(r["cap"]) for r in grid})
            for mode in ["greedy", "exact"]:

                def batch():
                    if mode == "exact":
                        bound = constrained(p, caps)
                        free = solve(p, caps)
                    for row in grid:
                        k = int(row["cap"])
                        b = row["segments"]
                        if mode == "greedy":
                            v, m = greedy(p, k, k if b == "free" else int(b))
                        else:
                            v, m = free[k] if b == "free" else bound[k, int(b)]
                            assert v == int(row["shared_num"])
                        assert p.value(m) == v

                start = time.perf_counter()
                batch()
                dt = time.perf_counter() - start
                tracemalloc.start()
                batch()
                peak = tracemalloc.get_traced_memory()[1]
                tracemalloc.stop()
                measurements.append(
                    dict(panel="/".join(key), method=mode, seconds=dt, peak_bytes=peak)
                )
    assert len(checks) == 300
    table(out / "greedy.csv", checks)
    save(out / "rosters.json", roster)
    if measurements:
        table(out / "timing.csv", measurements)
    for task in ("Kp", "D6"):
        group = [r for r in checks if r["task"] == task]
        print(
            task,
            Counter((r["screen"], r["refined"], r["truth"]) for r in group),
            [sum(r[k] for r in group) for k in ("separate_error", "additive_error", "optimal")],
            flush=True,
        )
    import stress

    stress.run(data, source, out, curves)


if __name__ == "__main__":
    if not __debug__:
        raise ValueError("Enable assertions")
    main(Path(sys.argv[1]), Path(sys.argv[2]), "--profile" in sys.argv)
