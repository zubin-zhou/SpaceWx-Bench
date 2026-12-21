"""Reconstruct timing comparisons independently of matched.py and the search code.

Use the second historical parser and direct maximization of projected integer
margins. No solver calls or original pricing certificates enter the bound here.
"""

import argparse
from collections import defaultdict
from fractions import Fraction
import json
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "joint"))
from independent import Replica, date_at, midnight, raw, read, sec, unique, ok
from audit_timing import terrestrial, weather, table_of_margins, validate


def schedules(v):
    for cap in (3541, 3542, 10800):
        table, tags = weather(v, cap)
        first, current = {}, set()
        for origin, (stamp, _, name) in v.copies.items():
            d = date_at(stamp)
            lag = midnight(d) + 82801 - stamp
            if d in table and 0 < lag <= cap:
                first[name] = lag
                if origin == d:
                    current.add(name)
        for group in ("all10", "H", "P", "G", "Q", "f", "half"):
            ix = [
                j for j, c in enumerate(tags) if (j < 10 if group == "all10" else c[:-2] == group)
            ]
            yield f"radio_{cap}_{group}", cap, table, ix, [tags[j] for j in ix], first, current
    for src in ("iem", "ncei"):
        for period in ("2023-25", "2026"):
            table, tags = terrestrial(v, src, period)
            first, current = {}, set()
            for q in v.z["messages"]:
                if q["archive"] != src or q["status"] != (
                    "retained" if src == "ncei" else "chosen"
                ):
                    continue
                scheduled = sec(q["scheduled_utc"])
                published = max(
                    sec(q["issued_utc"]) + 59, sec(q["stamp_utc"]) + 59 * (src == "iem")
                )
                name = q["sha256"]
                deadline = midnight(date_at(published)) + 45300
                if (
                    not 0 <= deadline - published < 10800
                    or not 0 <= deadline - 300 - scheduled <= 129600
                ):
                    continue
                if date_at(deadline + 41100) not in table:
                    continue
                first[name] = deadline - published + 1
                if scheduled == deadline - 300:
                    current.add(name)
            yield f"{src}_{period}", 10800, table, [0, 1], tags, first, current


def temporal(table, idx, nominal, first, rows, audit):
    names = list(table)
    columns = np.array(idx, dtype=int)
    opt = [max(q, key=len) for q in table.values()]
    ids = set().union(*opt)
    ok(ids == set(first) and sum(map(len, opt)) == len(ids), "File set")
    nominal_rows = np.array([q[()] for q in table.values()], dtype=np.int64)[:, columns]
    late = np.array([q[s] for q, s in zip(table.values(), opt)], dtype=np.int64)[:, columns]
    initial = nominal_rows.sum(axis=0)
    ok(list(initial) == list(nominal), "Sign")
    # Avoid silent integer overflow in the range scan.
    safe = sum(max(abs(x) for x in row) for row in nominal_rows.tolist() + late.tolist())
    ok(12 * safe < 2**63, "Unsafe sums")
    # Track an individual file's first miss by timestamp, never by array position.
    now = list(nominal)
    hit = defaultdict(list)
    for d, files in zip(names, opt):
        for f in files:
            hit[first[f]].append((d, f))
    stack = defaultdict(set)
    active = [0] + sorted(hit)
    ok(len(rows) == len(active), "Delay scan")
    trajectory = []
    total = 0
    for t, row in zip(active, rows):
        for d, f in hit[t]:
            old = table[d][tuple(sorted(stack[d]))]
            stack[d].add(f)
            new = table[d][tuple(sorted(stack[d]))]
            now = [s + new[j] - old[j] for j, s in zip(idx, now)]
            total += 1
        score = max(Fraction(s, m) for s, m in zip(now, nominal))
        ok(
            int(row["seconds"]) == t
            and int(row["misses"]) == total
            and list(map(int, row["sums"].split())) == now
            and row["worst_ratio"] == str(score)
            and int(row["ties"]) == now.count(0),
            "Delay sums",
        )
        trajectory.append((score, t, total, now.count(0)))
    closest = min(trajectory)
    # Scan from each right endpoint using backward cumulative sums.
    n = len(table)
    effects = (late - nominal_rows) * np.sign(initial)
    fees = np.array(list(map(len, opt)))
    counted = [0, 0, 0]
    cheap = [None, None, None]
    short = [None, None, None]
    for b in range(n):
        sums = 2 * (abs(initial) + np.cumsum(effects[b::-1], axis=0))
        money = np.cumsum(fees[b::-1])
        for r in range(3):
            mask = np.flatnonzero((sums < -r * abs(initial)).all(axis=1))
            counted[r] += len(mask)
            if len(mask):
                index = int(mask[0])
                k = int(money[index])
                cheap[r] = k if cheap[r] is None else min(k, cheap[r])
                mark = (index + 1, k, names[b - index])
                short[r] = mark if short[r] is None else min(short[r], mark)
    for r in range(3):
        row = audit[r]
        expect = [len(active), *closest[1:], int(2 * closest[0] < -r)]
        ok(
            expect
            == [
                int(row[k])
                for k in (
                    "uniform_states",
                    "uniform_best_sec",
                    "uniform_best_files",
                    "uniform_best_ties",
                    "uniform_reversal",
                )
            ],
            "Closest common latency",
        )
        ok(
            int(row["successful"]) == counted[r]
            and int(row["ranges"]) == n * (n + 1) // 2
            and row["range_files"] == (str(cheap[r]) if short[r] else "")
            and row["range_days"] == (str(short[r][0]) if short[r] else "")
            and row["range_start"] == (short[r][-1] if short[r] else ""),
            "Interruption",
        )
    return n * (n + 1) // 2, len(active)


def mechanism(table, current, kind):
    if kind == "all":
        return table
    result = {}
    for day, choices in table.items():
        selected = {(): choices[()]}
        if kind == "current":
            selected.update({k: v for k, v in choices.items() if set(k).issubset(current)})
        elif len(choices) > 1:
            selected[(min(set().union(*choices)),)] = tuple(0 for _ in choices[()])
        result[day] = selected
    return result


def check(inputs, folder, certificates, output):
    v = Replica(raw(inputs))
    forecasts, difference = v.ridge()
    tests = unique(
        read(folder / "comparison.csv"), lambda d: (d["panel"], int(2 * float(d["ratio"])))
    )
    details = unique(read(folder / "columns.csv"), lambda d: (d["key"], d["column"]))
    uniform = defaultdict(list)
    for q in read(folder / "uniform.csv"):
        uniform[q["panel"]].append(q)
    total_ranges = total_delays = leaves = keys = 0
    examined = len(details)
    tested = set()
    for name, cap, table, idx, tags, first, current in schedules(v):
        audit = [tests.pop((name, r)) for r in range(3)]
        _, nominal = table_of_margins(table, idx, False)
        ranges, ticks = temporal(table, idx, nominal, first, uniform.pop(name), audit)
        total_ranges += ranges
        total_delays += ticks
        tied = [
            sum(rec[()][i] == 0 and len({z[i] for z in rec.values()}) > 1 for rec in table.values())
            for i in idx
        ]
        for row in audit:
            ok(
                row["columns"].split() == tags
                and int(row["exposed"]) == len(first)
                and int(row["current_exposed"]) == len(current)
                and int(row["cap"]) == cap
                and int(row["decisions"]) == len(table)
                and list(map(int, row["ties_changed"].split())) == tied,
                "Panel metadata",
            )
        for kind in ("all", "current", "zero"):
            margins, numbers = table_of_margins(mechanism(table, current, kind), idx, False)
            ok(numbers == nominal, "Unequal nominal conditions")
            for r, row in enumerate(audit):
                key = f"{name}_r{r}_{kind}"
                tested.add(key)
                # Reduce the margins of a single episode by the requested effect,
                # regardless of its state. A positive total is the strict test.
                rows = dict(margins)
                head = next(iter(rows))
                change = [r * abs(n) // 2 for n in numbers]
                rows[head] = {
                    f: tuple(x - y for x, y in zip(z, change)) for f, z in rows[head].items()
                }
                cert = certificates[key]
                separate, totals, size, _ = validate(cert, rows, numbers)
                leaves += size
                joint = None if totals is None else len(cert["witness"])
                lower = None if None in separate else max(separate)
                ok(
                    row[kind + "_joint"] == ("" if joint is None else str(joint))
                    and row[kind + "_lower"] == ("" if lower is None else str(lower)),
                    key,
                )
                for i, col in enumerate(tags):
                    item = details.pop((key, col))
                    scale = (
                        1004 * 10**10 if name.startswith("radio") else (24, 10000)[i] * len(table)
                    )
                    ok(
                        int(item["divisor"]) == scale
                        and int(item["sum"]) == numbers[i]
                        and abs(float(item["gap"]) - numbers[i] / scale) <= 5.1e-11
                        and item["single"] == ("" if separate[i] is None else str(separate[i]))
                        and item["joint"] == row[kind + "_joint"],
                        (key, col),
                    )
                    if totals is not None:
                        rev = (-1 if numbers[i] > 0 else 1) * (totals[i] + change[i])
                        ok(
                            int(item["witness_sum"]) == rev
                            and abs(float(item["witness_gap"]) - rev / scale) <= 5.1e-11,
                            "Witness",
                        )
                    else:
                        ok(item["witness_sum"] == item["witness_gap"] == "", key)
        keys += 1
    ok(
        keys == 25 and not tests and not details and not uniform and tested == certificates.keys(),
        "Incomplete reconstruction",
    )
    result = dict(
        checked=len(tested),
        panels=keys,
        leaf_bounds=leaves,
        column_checks=examined,
        reconstructed_ridge_values=forecasts,
        ridge_error_below_5_1e_11=difference <= 5.1e-11,
        interruption_ranges_including_overlapping_panels=total_ranges,
        uniform_states_including_overlapping_panels=total_delays,
    )
    output.write_bytes((json.dumps(result, sort_keys=True, indent=2) + "\n").encode())
    print(result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "folder", "proofs", "output"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    if a.proofs.is_dir():
        cert = {q.stem: json.loads(q.read_bytes()) for q in a.proofs.glob("*.json")}
    else:
        cert = json.loads(a.proofs.read_bytes())
    ok(not a.output.exists(), "Use a new report path")
    check(a.inputs, a.folder, cert, a.output)
