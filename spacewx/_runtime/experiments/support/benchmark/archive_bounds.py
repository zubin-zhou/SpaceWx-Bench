"""Exact, budgeted ordering checks for one or two scores sharing an incomplete archive.

All clocks and quantities are integers. An absent file can be recovered once.
Its cells have separate value ranges but one delivery time. A target uses the
latest scheduled eligible file at each decision. Work with unnormalized integer
loss sums until the final conversion to each task's own physical scale.
"""

import argparse
from collections import defaultdict
from itertools import groupby, product
import json
from math import prod
from pathlib import Path
import sys

ABSENT = -1


def need(v, why):
    if not v:
        raise ValueError(why)


def integer(v):
    return type(v) is int


def unique(pairs):
    data = dict(pairs)
    need(len(data) == len(pairs), "Duplicate JSON key")
    return data


def read(path):
    need(path.stat().st_size < 64 * 1024**2, "Input above 64 MiB")
    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def validate(doc):
    need(
        type(doc) is dict and set(doc) == {"tasks", "files", "targets"},
        "Specify tasks, files and targets",
    )
    tasks, files = doc["tasks"], doc["files"]
    need(
        type(tasks) is dict and 1 <= len(tasks) <= 2 and type(files) is dict,
        "One or two tasks required",
    )
    for name, metric in tasks.items():
        need(
            name
            and set(metric) == {"loss", "scale"}
            and metric["loss"] in ("absolute", "squared")
            and integer(metric["scale"])
            and metric["scale"] > 0,
            "Task loss or integer scale",
        )
    for name, v in files.items():
        need(
            name
            and type(v) is list
            and len(v) == 2
            and integer(v[0])
            and v[0] >= 0
            and (v[1] is None or (integer(v[1]) and v[1] >= v[0])),
            "File schedule and delivery",
        )
    targets = doc["targets"]
    need(type(targets) is list and targets, "No targets")
    counts = {k: 0 for k in tasks}
    keys = set()
    for z in targets:
        need(
            set(z) == {"id", "task", "early", "late", "at", "y", "backup", "versions"},
            "Target schema",
        )
        name = z["id"]
        need(
            type(name) is str and name and name not in keys and z["task"] in tasks,
            "Repeated or invalid target",
        )
        keys.add(name)
        counts[z["task"]] += 1
        need(
            all(integer(z[k]) for k in ["early", "late", "at", "y", "backup"])
            and 0 <= z["early"] < z["late"] < z["at"],
            "Invalid decision clock or outcome",
        )
        seen = set()
        need(type(z["versions"]) is dict, "Versions")
        for f, v in z["versions"].items():
            need(f in files, "Unrecognized source")
            start, delivery = files[f]
            need(start not in seen and start < z["at"], "Tied slot or post-target nominal time")
            seen.add(start)
            if delivery is None:
                need(
                    type(v) is list and len(v) == 2 and all(map(integer, v)) and v[0] <= v[1],
                    "Missing cell needs an integer range",
                )
            else:
                need(integer(v), "Retained cell needs a known value")
    need(min(counts.values()) > 0, "Task without targets")
    return {
        k: n * tasks[k]["scale"] ** (1 + (tasks[k]["loss"] == "squared")) for k, n in counts.items()
    }


def pick_range(y, x):
    """A closest and a farthest feasible value. Break ties toward the lower endpoint."""
    if integer(x):
        return x, x
    a, b = x
    return min(b, max(a, y)), (a if abs(y - a) >= abs(y - b) else b)


def solve_row(y, early, late, options, times, quad, reconstruct=0):
    """Source is either an immutable time or a position in the times tuple."""
    prev = curr = None
    for name, slot, known, idx, minimum, maximum in options:
        t = known if idx is None else times[idx]
        if t == ABSENT or t > late:
            continue
        if curr is None:
            curr = (name, minimum, maximum)
        if t <= early:
            prev = (name, minimum, maximum)
            break
    if reconstruct:
        return (
            {prev[0]: prev[1], curr[0]: curr[2]}
            if reconstruct > 0
            else {prev[0]: prev[2], curr[0]: curr[1]}
        )
    if prev[0] == curr[0]:
        return 0, 0

    def loss(x):
        return (x - y) ** 2 if quad else abs(x - y)

    return loss(curr[1]) - loss(prev[2]), loss(curr[2]) - loss(prev[1])


def prepare(doc, relax):
    names = list(doc["tasks"])
    files = doc["files"]
    delivery = defaultdict(lambda: defaultdict(set))
    rows = []
    for z in sorted(doc["targets"], key=lambda q: q["at"]):
        t = names.index(z["task"])
        candidates = []
        uncertain = []
        for f, x in sorted(z["versions"].items(), key=lambda item: files[item[0]][0], reverse=True):
            slot, ready = files[f]
            if slot > z["late"]:
                continue
            if ready is None:
                uncertain.append(f)
                for limit in (z["early"], z["late"]):
                    if slot <= limit:
                        delivery[f][t].add(limit)
            candidates.append((f, slot, ready, *pick_range(z["y"], x)))
        candidates.append((None, -1, 0, z["backup"], z["backup"]))
        order = tuple(sorted(uncertain))
        opts = [
            (f, s, r, (order.index(f) if r is None else None), a, b) for f, s, r, a, b in candidates
        ]
        packed = (z["y"], z["early"], z["late"], opts, doc["tasks"][z["task"]]["loss"] == "squared")
        rows.append((order, t, z, packed))
    choices = {}
    for f, deadlines in delivery.items():
        empty = (ABSENT,) * len(names)
        if relax:
            options = [[ABSENT] + sorted(deadlines[t]) for t in range(len(names))]
            need(prod(map(len, options)) <= 50000, "Too many release options")
            options = tuple(product(*options))
        else:
            union = sorted(set().union(*deadlines.values()))
            options = (empty,) + tuple((x,) * len(names) for x in union)
        choices[f] = options
    return rows, choices


def frontier(points):
    # Points contain one or two oriented integer loss sums and a sparse witness.
    if not points:
        return []
    if len(points[0][0]) == 1:
        return [max(points, key=lambda v: v[0])]
    result = []
    for point in sorted(points, key=lambda v: v[0], reverse=True):
        if not result or point[0][1] > result[-1][0][1]:
            result.append(point)
    return result


def local_effect(entries, ntasks):
    """Solve each task's schedule once even when clocks can be chosen separately."""
    parts = [[] for _ in range(ntasks)]
    cache = [{} for _ in range(ntasks)]
    for _, i, _, data in entries:
        parts[i].append(data)

    def evaluate(times):
        bounds = []
        for k, terms in enumerate(parts):
            pattern = tuple(row[k] for row in times)
            if pattern not in cache[k]:
                lo = hi = 0
                for y, a, b, options, quad in terms:
                    lower, upper = solve_row(y, a, b, options, pattern, quad)
                    lo += lower
                    hi += upper
                cache[k][pattern] = (lo, hi)
            bounds.append(cache[k][pattern])
        return tuple(bounds)

    return evaluate


def future_queries(groups):
    """Each unprocessed row asks twice which of the assigned files is newest.

    Known files and later assignments can only supersede that answer. Two
    partial schedules with the same answers are interchangeable, even if
    their past timestamps differed. Keep an actual witness for each sum.
    """
    first = {}
    future = defaultdict(set)
    for i, (active, entries) in enumerate(groups):
        for f in active:
            first.setdefault(f, i)
        for _, k, z, (_, a, b, options, _) in entries:
            for deadline in (a, b):
                unknown = []
                for f, slot, ready, idx, _, _ in options:
                    if slot > deadline:
                        continue
                    if ready is None:
                        unknown.append(f)
                    elif ready <= deadline:
                        break
                if unknown:
                    future[k, deadline, tuple(unknown)].add(i)
    by_step = defaultdict(list)
    for (k, deadline, order), uses in future.items():
        for i in range(min(first[f] for f in order), max(uses)):
            assigned = tuple(f for f in order if first[f] <= i)
            by_step[i].append((k, deadline, assigned))
    return by_step


def transitions(rows, choices, names, budget, limit):
    groups = [(active, list(entries)) for active, entries in groupby(rows, key=lambda z: z[0])]
    last = {f: i for i, (active, _) in enumerate(groups) for f in active}
    queries = future_queries(groups)
    previous = ()
    live = {(): 0}
    for i, (active, entries) in enumerate(groups):
        new = tuple(f for f in active if f not in previous)
        union = previous + new
        remain = tuple(f for f in union if last[f] > i)
        need(
            len(live) * prod(len(choices[f]) for f in new) <= limit,
            "Too many simultaneous file choices",
        )
        later = {}
        added = []
        for options in product(*(choices[f] for f in new)):
            picked = tuple((f, x) for f, x in zip(new, options) if any(v != ABSENT for v in x))
            if len(picked) <= budget:
                added.append((options, picked))
        evaluate = local_effect(entries, len(names))
        tests = [(k, d, tuple(remain.index(f) for f in order)) for k, d, order in queries[i]]
        sides = [union.index(f) for f in remain]
        used = [union.index(f) for f in active]
        canonical = {}
        classes = {}
        edges = {}
        for state in sorted(live):
            for options, picked in added:
                cost = live[state] + len(picked)
                if cost > budget:
                    continue
                work = state + options
                raw = tuple(work[h] for h in sides)
                if raw not in canonical:
                    profile = tuple(
                        next((h for h in order if 0 <= raw[h][k] <= d), -1) for k, d, order in tests
                    )
                    canonical[raw] = classes.setdefault(profile, raw)
                reduced = canonical[raw]
                bounds = evaluate(tuple(work[h] for h in used))
                key = state, reduced, bounds
                if key not in edges or len(picked) < len(edges[key]):
                    edges[key] = picked
                later[reduced] = min(later.get(reduced, cost), cost)
        yield [(a, b, v, q) for (a, b, q), v in edges.items()]
        previous, live = remain, later
    need(set(live) == {()}, "Incomplete release sweep")


def solve(doc, budget, relax=False, limit=200000, *, directions=None):
    """Return all undominated signed-sum vectors for each cumulative file budget.

    Each task has its own terms. No selected forecast cell can constrain two
    different targets. Passing relax=True separates clocks but still charges
    once for the union of restored files. This is only an outer bound.
    """
    validate(doc)
    need(integer(budget) and 0 <= budget <= 1024, "Choose a nonnegative budget up to 1024")
    names = list(doc["tasks"])
    rows, choices = prepare(doc, relax)
    signs = list(product((-1, 1), repeat=len(names)))
    if directions is not None:
        need(directions and all(s in signs for s in directions), "Invalid directions")
        signs = list(dict.fromkeys(directions))
    zeros = (0,) * len(names)
    prev = {direction: {(): {0: [(zeros, ())]}} for direction in signs}
    for edges in transitions(rows, choices, names, budget, limit):
        update = {}
        for direction in signs:
            buf = defaultdict(lambda: defaultdict(list))
            for old, new, picked, bounds in edges:
                source = prev[direction].get(old)
                if not source:
                    continue
                delta = tuple(b if v == 1 else -a for v, (a, b) in zip(direction, bounds))
                for count, points in source.items():
                    cost = count + len(picked)
                    if cost > budget:
                        continue
                    dest = buf[new][cost]
                    for values, witness in points:
                        nxt = tuple(x + y for x, y in zip(values, delta))
                        dest.append((nxt, witness + picked))
            update[direction] = {
                s: {k: frontier(v) for k, v in layer.items()} for s, layer in buf.items()
            }
        prev = update
    result = {}
    for direction in signs:
        earlier = []
        by_budget = []
        for k in range(budget + 1):
            earlier = frontier(earlier + prev[direction][()].get(k, []))
            by_budget.append(earlier)
        result[direction] = by_budget
    return result


def certificate(doc, signs, winner, relax=False):
    """Explicit hypothetical contents for restored cells. Never observational data."""
    totals, choices = winner
    inserted = dict(choices)
    names = list(doc["tasks"])
    need(len(signs) == len(names), "Sign dimension")
    values = {}
    for order, k, z, (y, a, b, ops, quad) in prepare(doc, relax)[0]:
        if not any(f in inserted for f in z["versions"]):
            continue
        times = tuple(inserted[f][k] if f in inserted else ABSENT for f in order)
        earlier = solve_row(y, a, b, ops, times, quad, signs[k])
        recovered = {f: earlier.get(f, x[0]) for f, x in z["versions"].items() if f in inserted}
        values[z["id"]] = recovered
    return dict(
        synthetic=True,
        relaxed=relax,
        task_order=names,
        signs=list(signs),
        file_count=len(inserted),
        arrivals={k: list(v) if relax else v[0] for k, v in inserted.items()},
        values=values,
        loss_sums={name: s * v for name, s, v in zip(names, signs, totals)},
    )


def verify(doc, proof):
    """Re-evaluate a certificate with literal deliveries and values, bypassing the solver."""
    validate(doc)
    names = list(doc["tasks"])
    need(proof["synthetic"] is True and proof["task_order"] == names, "Certificate scope")
    arrivals = proof["arrivals"]
    need(len(arrivals) == proof["file_count"], "File count")
    for k, ready in arrivals.items():
        stamp, fixed = doc["files"][k]
        times = ready if proof["relaxed"] else [ready] * len(names)
        need(
            fixed is None
            and len(times) == len(names)
            and any(t >= stamp for t in times)
            and all(
                integer(t) and (t >= stamp or (proof["relaxed"] and t == ABSENT)) for t in times
            ),
            "Invalid restoration",
        )
    sums = {name: 0 for name in names}
    expected = {}
    for z in doc["targets"]:
        name = z["task"]
        task = names.index(name)
        chosen = [(-1, z["backup"]), (-1, z["backup"])]
        for f, x in z["versions"].items():
            stamp, t = doc["files"][f]
            if t is None:
                if f not in arrivals:
                    continue
                value = proof["values"][z["id"]][f]
                need(
                    integer(value) and x[0] <= value <= x[1],
                    "Hypothetical value outside allowed range",
                )
                expected.setdefault(z["id"], {})[f] = value
                t = arrivals[f][task] if proof["relaxed"] else arrivals[f]
                if t == ABSENT:
                    continue
            else:
                value = x
            for i, limit in enumerate((z["early"], z["late"])):
                if t <= limit and stamp > chosen[i][0]:
                    chosen[i] = (stamp, value)
        power = 1 + (doc["tasks"][name]["loss"] == "squared")
        losses = [abs(v - z["y"]) ** power for _, v in chosen]
        sums[name] += losses[1] - losses[0]
    need(expected == proof["values"] and sums == proof["loss_sums"], "Inconsistent proof")
    need(
        len(proof["signs"]) == len(names) and all(s in (-1, 1) for s in proof["signs"]),
        "Sign convention",
    )
    need(
        all(s * sums[name] > 0 for name, s in zip(names, proof["signs"])),
        "No strict joint comparison",
    )
    return sums


def summarize(doc, cap, relax=False):
    scale = validate(doc)
    fronts = solve(doc, cap, relax)
    output = []
    for direction, series in fronts.items():
        proof = None
        for k, values in enumerate(series):
            good = next((v for v in values if min(v[0]) > 0), None)
            if good:
                proof = certificate(doc, direction, good, relax)
                need(proof["file_count"] == k, "Earliest witness")
                verify(doc, proof)
                break
        output.append(
            dict(
                signs=list(direction),
                minimum=proof["file_count"] if proof else None,
                attainable=[any(min(q[0]) > 0 for q in v) for v in series],
                certificate=proof,
            )
        )
    return dict(
        tasks=list(doc["tasks"]),
        denominators=scale,
        maximum_budget=cap,
        interpretation="A null minimum excludes only budgets through maximum_budget.",
        shared_delivery=not relax,
        comparisons=output,
    )


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--budget", type=int, default=2)
    p.add_argument("--separate-clocks", action="store_true")
    a = p.parse_args()
    result = summarize(read(a.input), a.budget, a.separate_clocks)
    with a.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(result, f, allow_nan=False, indent=2)
        f.write("\n")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, IndexError, OSError) as err:
        print(err, file=sys.stderr)
        sys.exit(2)
