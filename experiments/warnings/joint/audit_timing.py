"""Separate cost audit. Uses direct signed margins and sorted gains, no LP prices."""

import json
from itertools import product
from math import gcd

from independent import LEADS, UNIT, date_at, midnight, ok, read, sec, unique


def powers(names):
    ids = sorted(names)
    for flags in product([0, 1], repeat=len(ids)):
        yield tuple(f for f, z in zip(ids, flags) if z)


def weather(v, cap):
    cols = [
        (k, h)
        for k in ("H", "P", "G", "Q", "f", "half")
        for h in LEADS
        if not (h == 69 and k in ("P", "Q"))
    ]
    tags = [s + str(h) for s, h in cols]
    table = {}
    seen = set()
    first = midnight(v.test[0]) - 259200
    history = set()
    for day in range(first, midnight(v.test[-1]), 86400):
        stop = day + 82800
        files = {name for stamp, level, name in v.copies.values() if stop - cap < stamp <= stop}
        ok(files.isdisjoint(seen), "Coupled days")
        seen.update(files)
        choices = {}
        for late in powers(files):
            scores = {}
            for h in LEADS:
                t = date_at(stop + h * 3600)
                if t not in v.y or t < v.test[0] or t > v.test[-1]:
                    continue
                raw = v.views[t, h]
                changed = v.at(t, h, late)
                if changed[1] == "":
                    # All entries are the same as the baseline under fallback.
                    scores[h] = dict.fromkeys(("H", "P", "G", "Q", "f", "half"), 0)
                    continue
                active = v.predictions[t, h]
                if changed[-1] != raw[-1]:
                    ok(len(late) == 1, "Unidentified history")
                    active = v.older[t, h, late[0]]
                    history.add((t, h))
                y = UNIT * v.y[t]
                row = {}
                for a in ("H", "P", "G", "Q"):
                    row[a] = abs(active[a + "_plus"] - y) - abs(active[a] - y)
                for a in ("f", "half"):
                    row[a] = abs(active[a] - y) - abs(active["x"] - y)
                scores[h] = row
            choices[late] = tuple(scores[h][k] if h in scores else 0 for k, h in cols)
        table[date_at(day)] = choices
    ok(len(history) == (3 if cap == 10800 else 0) and len(table) == 1006, "Historical reports")
    return table, tags


def terrestrial(v, source, period):
    records = {}
    for r in v.z["messages"]:
        if r["archive"] != source or r["status"] != ("retained" if source == "ncei" else "chosen"):
            continue
        key = sec(r["scheduled_utc"])
        release = max(sec(r["issued_utc"]) + 59, sec(r["stamp_utc"]) + 59 * (source == "iem"))
        records[key] = (r["sha256"], release, r)
    kp = {sec(r["target_utc"]): int(r["kp_thirds"]) for r in v.z["kp"] + v.z["kp26"]}
    flare = {r["target_utc"][:10]: int(r["flux"]) for r in v.z["flare"]}
    out, seen = {}, set()
    for t in v.days:
        if (period == "2026") != (t[:4] == "2026"):
            continue
        day = midnight(t)
        stop = day - 41100
        slot = day - 41400
        offered = [k for k in sorted(records) if 0 <= slot - k <= 129600 and records[k][1] <= stop]
        relevant = {records[k][0] for k in offered if records[k][1] > stop - 10800}
        ok(not relevant.intersection(seen), "Coupled bulletins")
        seen.update(relevant)
        row = {}
        for late in powers(relevant):
            eligible = [s for s in offered if records[s][0] not in late]

            def error(exclude):
                valid = [d for d in eligible if d != exclude]
                if valid:
                    last = valid[-1]
                    pre = "d" + str((day - last + 86399) // 86400) + "_"
                    q = records[last][2]
                    bins = [int(q[pre + f"kp{j * 3:02}"]) for j in range(8)]
                    chance = int(q[pre + "r3"])
                else:
                    bins, chance = [6] * 8, 5
                return sum(abs(z - kp[day + j * 10800]) for j, z in enumerate(bins)), (
                    chance - 100 * flare[t]
                ) ** 2

            full = error(None)
            base = error(slot)
            row[late] = (full[0] - base[0], full[1] - base[1])
        out[t] = row
    return out, ["D4", "D5"]


def table_of_margins(events, idx, protect):
    # Desired sign is always positive, relative to the zero crossing.
    raw = tuple(sum(z[()][i] for z in events.values()) for i in idx)
    directions = [1 if z > 0 else -1 for z in raw]

    def orient(r):
        return tuple(q * r[i] for q, i in zip(directions, idx))

    result = {}
    for name, opts in events.items():
        if protect:
            # Test every remaining scenario separately for every sign.
            def worst(keep):
                possible = [orient(r) for miss, r in opts.items() if not set(keep) & set(miss)]
                return tuple(map(min, zip(*possible)))

            result[name] = {keep: worst(keep) for keep in opts}
        else:
            result[name] = {miss: tuple(-x for x in orient(s)) for miss, s in opts.items()}
    return result, raw


def max_scalar(rows, w, ceiling=None):
    """All best incremental scores by cost. Sort single actions, DP over coupled ones."""
    extra = {0: 0}
    direct = []
    base = 0
    for choices in rows:

        def value(x):
            return sum(a * b for a, b in zip(w, x))

        ref = value(choices[()])
        base += ref
        if len(choices) == 2:
            direct.append(max(value(x) for x in choices.values()) - ref)
        elif len(choices) > 2:
            prev, extra = extra, {}
            for files, z in choices.items():
                gain = value(z) - ref
                for n, total in prev.items():
                    k = n + len(files)
                    extra[k] = max(extra.get(k, total + gain), total + gain)
    direct.sort(reverse=True)
    if ceiling is not None:
        return base + max(
            adjust + sum(direct[: ceiling - n]) for n, adjust in extra.items() if n <= ceiling
        )
    subtotal = base
    limit = None
    for k, x in enumerate([0] + direct):
        subtotal += x
        for n, y in extra.items():
            if subtotal + y > 0 and (limit is None or k + n < limit):
                limit = k + n
    return limit


def exclusion(rows, residual, cap, proof):
    if cap < 0:
        ok(proof == "over", "Over budget")
        return 1
    if "cases" in proof:
        next_rows = dict(rows)
        options = next_rows.pop(proof["branch"])
        ok(len(proof["cases"]) == len(options), "Incomplete proof tree")
        count = 0
        for missing, subtree in zip(sorted(options), proof["cases"]):
            new = [x + y for x, y in zip(options[missing], residual)]
            count += exclusion(next_rows, new, cap - len(missing), subtree)
        return count
    # The price in the supplied proof is ignored. Maximize the scalarization exactly.
    weights = proof["weights"]
    ok(len(weights) == len(residual) and min(weights) >= 0 and max(weights) > 0, "Multipliers")
    bound = max_scalar(rows.values(), weights, cap) + sum(w * r for w, r in zip(weights, residual))
    if bound >= sum(weights):
        # A strictly positive total in column j has a known residue modulo its gain gcd.
        steps = [0] * len(residual)
        start = list(residual)
        for states in rows.values():
            for j, u in enumerate(states[()]):
                start[j] += u
            for x in states.values():
                for j, (a, b) in enumerate(zip(x, states[()])):
                    steps[j] = gcd(steps[j], a - b)
        minimum = sum(w * (1 + (base - 1) % (g or 1)) for w, base, g in zip(weights, start, steps))
        ok(bound < minimum, ("Not excluded", bound, minimum))
    return 1


def validate(proof, rows, numbers):
    chosen = proof["witness"]
    basis = [tuple(int(i == j) for i in range(len(numbers))) for j in range(len(numbers))]
    individual = [max_scalar(rows.values(), w) for w in basis]
    all_files = set()
    for options in rows.values():
        all_files.update(max(options, key=len))
    if chosen is None:
        cap, totals = len(all_files), None
    else:
        use = set(chosen)
        ok(len(use) == len(chosen) and use <= all_files, "Witness roster")
        parts = []
        for options in rows.values():
            subset = tuple(f for f in max(options, key=len) if f in use)
            parts.append(options[subset])
        totals = tuple(map(sum, zip(*parts)))
        ok(min(totals) > 0, "Failed reversal")
        cap = len(chosen) - 1
    leaves = exclusion(rows, [0] * len(numbers), cap, proof["exclude"])
    return individual, totals, leaves, len(all_files)


def outages(events, out):
    import numpy as np

    names = list(events)
    nominal = np.array([r[()] for r in events.values()], dtype=np.int64)
    late = np.array([r[max(r, key=len)] for r in events.values()], dtype=np.int64)
    cost = np.array([max(map(len, r)) for r in events.values()], dtype=np.int64)
    sums = nominal.sum(0)
    gaps = (late - nominal) * -np.sign(sums)
    labels = {
        "all10": range(10),
        "H": range(3),
        "P": (3, 4),
        "G": (5, 6, 7),
        "Q": (8, 9),
        "f": range(10, 13),
        "half": range(13, 16),
    }
    tab = unique(read(out / "outages.csv"), lambda r: r["group"])
    best = {}
    n = 0
    for i in range(len(names)):
        signs = np.cumsum(gaps[i:], axis=0) > np.abs(sums)
        n += len(signs)
        for k, idx in labels.items():
            found = np.flatnonzero(signs[:, list(idx)].all(1))
            if len(found):
                z = int(found[0]) + 1
                best[k] = min(best.get(k, (len(names) + 1, 0)), (z, i))
    for k in labels:
        r = tab[k]
        if k in best:
            width, start = best[k]
            ok(
                r["first"] == names[start]
                and r["last"] == names[start + width - 1]
                and width == int(r["days"])
                and int(r["reports"]) == cost[start : start + width].sum(),
                k,
            )
        else:
            ok(r["days"] == r["first"] == r["last"] == r["reports"] == "", k)
    return n


def audit(v, proof_path, out):
    certs = json.loads(proof_path.read_bytes())
    tests = unique(read(out / "joint.csv"), lambda r: r["scenario"])
    margins = unique(read(out / "margins.csv"), lambda r: (r["scenario"], r["comparison"]))
    single = unique(
        read(out / "marginal.csv"),
        lambda r: (r["archive"], r["cap_or_period"], r["mode"], r["comparison"]),
    )
    ok(len(tests) == 32 and set(tests) == set(certs), "Proof list")
    cache, visited = {}, set()
    leaves = 0
    for case, proof in sorted(certs.items()):
        system, period, goal, group = case.split("_")
        if (system, period) not in cache:
            cache[system, period] = (
                weather(v, int(period)) if system == "radio" else terrestrial(v, system, period)
            )
        events, tags = cache[system, period]
        which = [
            i
            for i, s in enumerate(tags)
            if group == "pair" or (group == "all10" and i < 10) or s[:-2] == group
        ]
        pin = goal == "protect"
        rows, nominal = table_of_margins(events, which, pin)
        mc, totals, count, m = validate(proof, rows, nominal)
        leaves += count
        expected = tests[case]
        size = "" if proof["witness"] is None else str(len(proof["witness"]))
        ok(
            size == expected["minimum"]
            and count == int(expected["leaves"])
            and len(which) == int(expected["comparisons"])
            and int(expected["eligible"]) == m,
            case,
        )
        ok(expected["max_separate"] == ("" if None in mc else str(max(mc))), (case, "marginal"))
        for j, i in enumerate(which):
            key = system, period, goal, tags[i]
            r = single[key]
            visited.add(key)
            ok(
                nominal[j] == int(r["sum"])
                and r["minimum"] == ("" if mc[j] is None else str(mc[j])),
                key,
            )
            if totals is not None:
                s = margins.pop((case, tags[i]))
                sign = (1 if nominal[j] > 0 else -1) * (1 if pin else -1)
                ok(int(s["signed_total"]) == sign * totals[j], "Witness margin")
    ok(not margins and visited == set(single), "Missing coverage")
    windows = outages(cache["radio", "3542"][0], out)
    return dict(proofs=len(certs), leaves=leaves, single=len(visited), windows=windows)
