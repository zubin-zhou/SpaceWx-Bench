"""Bounds for decisions inside a minute, and recovery of concealed seconds.

Python 3.11 standard library. --seal-only reads the forecast-only version
table and uses minute timestamps throughout. In the full run the verifying
observations enter after sealing, the fine timestamps after finding bounds.
"""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import timedelta
from hashlib import sha256
from itertools import accumulate, combinations
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "reproduce"))
import bulletins as b

DESIGN = "80e7d6c834df78041a942236092bc3b03e443c2463307949aeeec105d42c9cde"
DATA = "434f21c5cb2a3c648c80f9a054fa2591671dde2f590a42666ed8888d7f5a273e"
EDGES = tuple(combinations(range(4), 2))
MODES = ("total", "scheduled")
NAMES = [f"{m}_{i}{j}" for i, j in EDGES for m in MODES]


def source():
    yield from b.rows(b.locked(HERE / "messages.csv", DATA))


def ledger():
    versions = {}
    for item in source():
        if item["status"] not in ("retained", "chosen"):
            continue
        # Discard the second fields before comparing times or assembling routes.
        minute = max(item["stamp_utc"][:16], item["issued_utc"][:16])
        key = item["archive"], item["scheduled_utc"]
        payload = {k: int(v) for k, v in item.items() if k.startswith(("d1_", "d2_")) and v}
        b.need(key not in versions, "More than one message for this slot")
        versions[key] = (minute, payload)
    return versions


def assemble(table, archive, task, period):
    grace = timedelta(minutes=int(archive == "iem"))
    base = 6 if task == "D4" else 5
    groups = []
    signature = sha256()
    ties = set()
    for stamp, slots, _ in b.schedule(task, period):
        col = "kp" + stamp[11:13] if task == "D4" else "r3"
        issues = [table.get((archive, s)) for s in slots]
        choices = []
        for j, s in enumerate(slots):
            due = b.stamp(b.utc(s) + grace)[:16]
            tie = None
            options = [base]
            for k in range(j + 1):
                last = issues[k]
                eligible = last is not None and last[0] <= due
                if eligible and last[0] == due:
                    b.need(j == k, "An older cycle also falls in this minute")
                    tie = s
                    ties.add(s)
                options.append(last[1][f"d{2 - k // 2}_{col}"] if eligible else options[-1])
            # options[i+1] uses only cycles 0 through i at decision j.
            choices.append((tie, options))
        signature.update((stamp + " " + json.dumps(choices, separators=(",", ":")) + "\n").encode())
        groups.append(choices)
    return groups, dict(
        archive=archive,
        task=task,
        period=period,
        targets=len(groups),
        ties=len(ties),
        sha256=signature.hexdigest(),
    )


def preflight():
    b.locked(HERE / "precision.md", DESIGN)
    table = ledger()
    panels = []
    plans = {}
    for name in ("iem", "ncei"):
        for task in ("D4", "D5"):
            for period in b.PANELS:
                cells, meta = assemble(table, name, task, period)
                plans[name, task, period] = cells
                panels.append(meta)
    obj = dict(source_sha256=DATA, protocol=DESIGN, minute_only=True, panels=panels)
    return plans, (json.dumps(obj, indent=2) + "\n").encode()


def prefixes(values):
    return list(accumulate(sorted(values), initial=0))


def minimum(start, prefix, direction):
    return next((k for k, v in enumerate(prefix) if direction * (start + v) > 0), None)


def losses(task, period):
    obs = b.table(task, period, True)
    if task == "D4":
        label = {z["target_utc"]: int(z["kp_thirds"]) for z in b.rows(obs)}
    else:
        label = {z["target_utc"]: int(z["flux"]) * 100 for z in b.rows(obs)}
    return [label[t] for t, _, _ in b.schedule(task, period)]


def bounds(plans):
    limits = []
    effects = []
    lookup = {}
    for (archive, task, period), choices in plans.items():
        y = losses(task, period)
        factor = 3 if task == "D4" else 10000
        total = len(y) * factor
        power = 1 if task == "D4" else 2
        ledger = defaultdict(dict)
        for i, j in EDGES:
            for mode in MODES:
                by_file = Counter()
                cells = []
                start = 0
                name = f"{mode}_{i}{j}"
                for series, label in zip(choices, y, strict=True):
                    for step, sign in ((j, 1), (i, -1)):
                        idx = j if mode == "scheduled" else step
                        tied, opt = series[idx]
                        first = abs(opt[step + 1] - label) ** power
                        start += sign * first
                        if tied and idx == step:
                            late = abs(opt[step] - label) ** power
                            shift = sign * (late - first)
                            by_file[tied] += shift
                            cells.append(shift)
                for s, v in by_file.items():
                    ledger[s][name] = v
                lo = prefixes(by_file.values())
                hi = [-x for x in prefixes(-u for u in by_file.values())]
                scale = lambda n: format(n / total, ".12g")
                lower = start + min(lo)
                upper = start + max(hi)
                relaxed_low = start + sum(min(z, 0) for z in cells)
                relaxed_high = start + sum(max(z, 0) for z in cells)
                b.need(relaxed_low <= lower <= start <= upper <= relaxed_high, "Non-nested bounds")
                key = dict(archive=archive, task=task, period=period, old=i, new=j, mode=mode)
                record = dict(
                    **key,
                    n=len(y),
                    denominator=total,
                    files=len(by_file),
                    active=sum(v != 0 for v in by_file.values()),
                    cells=len(cells),
                    early_sum=start,
                    late_sum=start + lo[-1],
                    lower_sum=lower,
                    upper_sum=upper,
                    cells_lower_sum=relaxed_low,
                    cells_upper_sum=relaxed_high,
                    early=scale(start),
                    late=scale(start + lo[-1]),
                    lower=scale(lower),
                    upper=scale(upper),
                    min_negative=minimum(start, lo, -1),
                    min_positive=minimum(start, hi, 1),
                )
                limits.append(record)
                lookup[archive, task, period, i, j, mode] = key, start, total, by_file, lo, hi
        for s, effect in sorted(ledger.items()):
            effects.append(
                dict(
                    archive=archive,
                    task=task,
                    period=period,
                    slot=s,
                    **{n: effect.get(n) for n in NAMES},
                )
            )
    return limits, effects, lookup


def recover(lookup):
    # This is the first use of NCEI's second within the recorded minute.
    times = {
        z["scheduled_utc"]: int(max(z["issued_utc"], z["stamp_utc"])[17:19])
        for z in source()
        if z["archive"] == "ncei" and z["status"] == "retained"
    }
    results = []
    for (archive, _, _, _, _, _), (key, start, total, by_file, lo, hi) in lookup.items():
        if archive != "ncei":
            continue
        for s in range(60):
            after = [d for slot, d in by_file.items() if times[slot] > s]
            n = len(after)
            recovered = start + sum(after)
            b.need(start + lo[n] <= recovered <= start + hi[n], "Second outside exact budget")
            b.need(s < 59 or (n == 0 and recovered == start), "End of minute")
            results.append(
                dict(
                    **key,
                    second=s,
                    delayed=n,
                    recovered_sum=recovered,
                    budget_lower_sum=start + lo[n],
                    budget_upper_sum=start + hi[n],
                    denominator=total,
                    recovered=format(recovered / total, ".12g"),
                )
            )
    return results


def export(out, rows, reference):
    with out.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    if reference:
        b.need(
            (reference / "outputs/precision" / out.name).read_bytes() == out.read_bytes(),
            "Comparison",
        )
    print(out.name, len(rows), b.digest(out.read_bytes()))


def run(a):
    a.out.mkdir(exist_ok=False, parents=True)
    plans, seal = preflight()
    (a.out / "before-labels.json").write_bytes(seal)
    print("Coarsened times", b.digest(seal), flush=True)
    if a.seal:
        b.need(a.seal.read_bytes() == seal, "Clock plan changed")
    if a.reference:
        b.need(
            (a.reference / "checks/precision-seal.json").read_bytes() == seal, "Reference routes"
        )
    if a.seal_only:
        return
    limits, effects, lookup = bounds(plans)
    export(a.out / "bounds.csv", limits, a.reference)
    export(a.out / "files.csv", effects, a.reference)
    export(a.out / "seconds.csv", recover(lookup), a.reference)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--seal-only", action="store_true")
    p.add_argument("--seal", type=Path)
    p.add_argument("--reference", type=Path)
    run(p.parse_args())
