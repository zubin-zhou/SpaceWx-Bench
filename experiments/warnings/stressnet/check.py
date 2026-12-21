"""Offline witnesses and numerical checks. Full reruns use run.py and joint.py."""

from replay import *
from grid import data, archive
from losses import inventory, menu, Problem, SCALE
from itertools import combinations
from bridge_gaps import calendar
from collections import Counter


def close(a, b, eps=2e-10):
    check(abs(float(a) - float(b)) <= eps, (a, b))


def tiny():
    rng = np.random.default_rng(61217)
    total = 0
    for n in (5, 7, 9):
        names = tuple(map(str, range(n)))
        for trial in range(6):
            problems = []
            for j in range(3):
                terms = {
                    z: int(rng.integers(-35, 36))
                    for length in (1, 2, 3, 4)
                    for z in combinations(range(n), length)
                    if z[-1] - z[0] <= 3
                }
                problems.append(Problem(names, int(rng.integers(1, 22)) * (-1) ** j, terms))
            caps = list(range(1, 5))
            counts, best, extrema = enumerate_two(problems, 4)
            brute = Counter()
            masks = [z for r in range(5) for z in combinations(range(n), r)]
            for z in masks:
                if z and runs(z) <= 2:
                    pattern = sum((p.value(z) * p.gain < 0) << j for j, p in enumerate(problems))
                    brute[len(z), pattern] += 1
            check(counts == brute, "Interval enumeration")
            for i, p in enumerate(problems):
                for cuts in ((), (2,)):
                    a = bounds(p, caps, cuts=cuts)
                    b = bounds(negative(p), caps, cuts=cuts)
                    for k, limit in a:
                        values = [
                            p.value(m)
                            for m in masks
                            if len(m) <= k and (limit == "free" or runs(m, cuts) <= limit)
                        ]
                        check(
                            (min(values), max(values)) == (a[k, limit][0], -b[k, limit][0]),
                            "Small DP",
                        )
                        if limit == 2 and k == 4 and not cuts:
                            check(extrema[i] == [min(values), max(values)], "Extrema")
                        total += 1
    print("Exact fixture comparisons", total)


def counts():
    patterns = read_result("patterns")
    cases = read_result("simultaneous")
    joint = read_result("joint")
    check(len(cases) == 60 and len(patterns) == 480 and len(joint) == 14, "Panel count")
    for t in ["2025", "2026"]:
        (r,) = [
            v
            for v in cases
            if (v["period"], v["mode"], v["strategy"], v["budget"], v["order"])
            == (t, "primary", "full", "6", "eligible")
        ]
        for pat in range(8):
            q = [int(v["lists"]) for v in patterns if v["period"] == t and int(v["pattern"]) == pat]
            check(sum(q) == int(r["pattern_" + str(pat)]), "Independent counts")
        for v in joint:
            if v["period"] != t:
                continue
            goal = sum(1 << ORDER.index(k) for k in v["required"].split("+"))
            sizes = Counter()
            for z in patterns:
                if z["period"] == t and int(z["pattern"]) & goal == goal and int(z["lists"]):
                    sizes[int(z["missing"])] += int(z["lists"])
            check(
                int(v["qualifying"]) == sum(sizes.values())
                and int(v["minimum"] or 0) == min(sizes, default=0),
                "Joint minima",
            )
    for q in cases:
        check(
            q["certain"] == q["possible"] == q["joint"] == q["pattern_7"],
            "Rounding-sensitive simultaneous classification",
        )
        check(sum(int(q[f"pattern_{i}"]) for i in range(8)) == int(q["total"]), "All masks")
    br = read_result("bridges")
    check(
        len(br) == 28 == len({r["indices"] for r in br}) and min(int(r["slots"]) for r in br) == 22,
        "Bridging",
    )
    print(
        "Two independent enumerations",
        sum(int(q["total_lists"]) for q in joint if q["required"] == "KP+D4+D5"),
    )


def verify():
    v = read_result("validation")
    choices = read_result("choices")
    detail = read_result("ranges")
    check(len(v) == 96 and len(choices) == 144 and len(detail) == 616, "Unexpected dimensions")
    cache = json.loads((RESULT / "masks.json").read_bytes())
    n = 0
    for k in TASKS:
        panel = Panel(k, "val", HERE / "bank")
        scores = {}
        for r in v:
            if r["task"] != k:
                continue
            m = r["candidate"]
            scores[m] = r
            mask = list(map(int, r["validation_mask"].split()))
            check(len(mask) <= panel.n * 5 // 100 and runs(mask) <= 2, "Validation cap")
            z = panel.intloss[m]
            close(r["full"], z[panel.start].sum() / SCALE)
            close(r["recent"], panel.last @ panel.loss[m][panel.start])
            close(r["stress"], z[panel.indices(mask)].sum() / SCALE)
        for r in choices:
            if r["task"] != k:
                continue
            options = menu(
                ("ridge", "boost") if r["family"] == "classic" else ("mlp", "resnet"),
                int(r["seed"]),
                int(r["budget"]),
            )
            win = min(options, key=lambda m: float(scores[m][r["strategy"]]))
            check(win == r["model"], "Not validation selection")
            close(scores[win][r["strategy"]], r["value"])
        for t in periods(k)[1:]:
            tables = {
                False: Panel(k, t, HERE / "bank"),
                True: Panel(k, t, HERE / "bank", "alternative"),
            }
            d = tables[False]
            check(cache[k]["rosters"][t] == [[f, d.slots[f]] for f in d.names], "Roster")
            for r in detail:
                if r["task"] != k or r["period"] != t:
                    continue
                d = tables[r["mode"] in ("own_fallback", "recover_prior")]
                c, m = picked(r)
                if r["mode"] == "primary":
                    sel = [
                        a["model"]
                        for a in choices
                        if (a["task"], a["strategy"], a["budget"])
                        == (k, r["strategy"], r["budget"])
                    ]
                    check(tuple(sel) == c + m, "Models")
                raw = d.response(m) - len(m) * d.response(c)
                close(r["nominal"], raw[d.start].sum() / (len(m) * SCALE))
                check(
                    r["status"] == status(*[float(r[k]) for k in ("nominal", "low", "high")]),
                    "Edge status",
                )
                for e in ("low", "high"):
                    period, lost = cache[k]["masks"][r[e + "_id"]]
                    check(
                        t == period
                        and len(set(lost)) == len(lost) == int(r[e + "_count"]) <= int(r["cap"]),
                        "List",
                    )
                    limit = r["runs"]
                    check(
                        limit == "free"
                        or runs(lost, d.cuts if r["mode"] == "calendar_gaps" else ()) <= int(limit),
                        "Run count",
                    )
                    close(r[e], raw[d.indices(lost)].sum() / (len(m) * SCALE))
                    close(r[e + "_classic"], d.measure(c, lost))
                    close(r[e + "_neural"], d.measure(m, lost))
                    n += 1
            if t == "2026":
                d = tables[False]
                for case in read_result("bridges"):
                    lost = list(map(int, case["indices"].split()))
                    check(
                        calendar(d, lost) == (int(case["strict_runs"]), int(case["slots"])),
                        "Gap accounting",
                    )
                    c, m = primary(k, t)
                    out = d.measure(m, lost) - d.measure(c, lost)
                    close(out, case[k], len(d.y) * 1.1 / SCALE)
                    check(out * float(pick(k, t, "full", 6)["nominal"]) < 0, "Unrounded joint sign")
        print(k, "validated", flush=True)
    print("Replayed", n, "endpoints")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--quick", action="store_true")
    args = p.parse_args()
    counts()
    tiny()
    if not args.quick:
        verify()
