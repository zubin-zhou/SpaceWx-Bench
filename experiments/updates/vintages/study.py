"""Replay all four archive policies and evaluate both scheduled tasks.

No optional dependencies. Supply a new output directory. Use --reference
with the root of the downloaded update companion for an exact table check.
"""

import argparse
from math import fsum
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan import aliases, write, generate, PERIODS, TASKS, DENOM, db
from extract import HERE, need, dump, digest

sys.path.insert(0, str(HERE.parents[1] / "reproduce"))
import bulletins as b

SEALED = "1014bf23651f20e19f596c17d9b1213db9014a232324dcee7c8bf6a614302abc"
COMPARISONS = [("dual", "first"), ("dual", "ncei"), ("latest", "first")]


def flat(task, result):
    i = 0 if task == "D4" else 1
    alerts = result["alerts"][i] if result["n"] else {}
    return {k: result.get(k) for k in ("n", "positive", "score")} | {
        k: alerts.get(k) for k in ("hits", "false_alarms")
    }


def summarize(task, data, targets, cycle, info):
    counts = {}
    for name, test in (
        ("direct", lambda j: j == cycle),
        ("older", lambda j: 0 <= j < cycle),
        ("backup", lambda j: j < 0),
    ):
        counts[name] = sum(test(j) for _, j, _ in data)
    counts["ncei"] = sum(bool(i) and info[i]["archive"] == "ncei" for i, _, _ in data)
    counts["iem"] = len(data) - counts["ncei"] - counts["backup"]
    counts["later_iem"] = sum(bool(i) and info[i]["status"] == "revision" for i, _, _ in data)
    for field in ("direct", "complete"):
        vals = [
            (x / DENOM[task], y)
            for (_, j, x), (y, _) in zip(data, targets, strict=True)
            if field == "complete" or j == cycle
        ]
        values = flat(task, b.stats(task, vals))
        counts.update({field + "_" + k: v for k, v in values.items()})
    return counts


def contrast(task, grid, targets, samples, cycle, info, a, bdata, support):
    left, right = [], []
    diff = {
        k: 0
        for k in (
            "object",
            "archive",
            "cycle",
            "value",
            "gain_direct",
            "lose_direct",
            "from_backup",
            "to_backup",
            "from_older_to_direct",
            "same_cycle_value",
        )
    }
    for (i, s, x), (j, t, y) in zip(a, bdata, strict=True):
        if support == "paired_direct" and (s != cycle or t != cycle):
            left.append(None)
            right.append(None)
            continue
        left.append(x / DENOM[task])
        right.append(y / DENOM[task])
        diff["object"] += i != j
        diff["archive"] += bool(i and j) and info[i]["archive"] != info[j]["archive"]
        diff["cycle"] += s != t
        diff["value"] += x != y
        diff["gain_direct"] += s == cycle and t != cycle
        diff["lose_direct"] += t == cycle and s != cycle
        diff["from_backup"] += s >= 0 and t < 0
        diff["to_backup"] += t >= 0 and s < 0
        diff["from_older_to_direct"] += s == cycle and 0 <= t < cycle
        diff["same_cycle_value"] += s == t and x != y
    d = b.compare(task, grid, targets, left, right, samples)
    need(diff["value"] == d["changed"], "Changed number")
    obj = {"changed_" + k: v for k, v in diff.items()}
    for side in "ab":
        row = flat(task, d[side])
        for k in ("score", "hits", "false_alarms"):
            obj[side + "_" + k] = row[k]
    used = [0] * len(samples[0])
    errors = [[] for _ in used]
    for x, y, (v, _), (_, _, j) in zip(left, right, targets, grid, strict=True):
        if x is not None:
            used[j] += 1
            errors[j].append(b.loss(task, x, v) - b.loss(task, y, v))
    n = sum(used)
    need(n == d["n"], "Support")
    nonempty = sum(any(k and v for k, v in zip(draw, used)) for draw in samples) if n else 0
    totals = [fsum(g) for g in errors]
    delete = [(fsum(totals) - s) / (n - m) for s, m in zip(totals, used) if n > m]
    if d["active_blocks"] >= 2:
        need((d["delete_min"], d["delete_max"]) == (min(delete), max(delete)), "Deletion")

    def change(k):
        return obj["a_" + k] - obj["b_" + k] if n else None

    bounds = d.get("catalog_bounds", {})
    return dict(
        n=n,
        events=d["a"].get("positive"),
        **obj,
        hits_delta=change("hits"),
        false_alarms_delta=change("false_alarms"),
        delta=d.get("delta"),
        active_blocks=d["active_blocks"],
        net_loss_blocks=d["net_loss_blocks"],
        nonempty=nonempty,
        low=d.get("low"),
        high=d.get("high"),
        delete_min=min(delete, default=None),
        delete_max=max(delete, default=None),
        uncertain_active=bounds.get("active"),
        minimum=bounds.get("minimum"),
        maximum=bounds.get("maximum"),
    )


def run(out, ref):
    plan = generate(out)
    need(digest(out / "before-labels.json") == SEALED, "Unexpected decision stream")
    info = aliases()
    scores, pairs = [], []
    locks = {}
    for task in TASKS:
        for period in PERIODS:
            grid = list(b.schedule(task, period))
            targets, h = b.labels(task, period, grid)
            locks[task + "-" + period] = h
            mult = b.draws(task, period)
            for minutes in db.DELAYS:
                for j in range(4):
                    base = dict(task=task, period=period, minutes=minutes, cycle=j)
                    data = {name: plan[name, minutes, task, period, j] for name in db.POLICIES}
                    for policy, d in data.items():
                        scores.append(
                            dict(
                                **base,
                                policy=policy,
                                scheduled=len(grid),
                                **summarize(task, d, targets, j, info),
                            )
                        )
                    for a, c in COMPARISONS:
                        for support in ("paired_direct", "complete"):
                            pairs.append(
                                dict(
                                    **base,
                                    a=a,
                                    b=c,
                                    support=support,
                                    **contrast(
                                        task,
                                        grid,
                                        targets,
                                        mult,
                                        j,
                                        info,
                                        data[a],
                                        data[c],
                                        support,
                                    ),
                                )
                            )
    need((len(scores), len(pairs)) == (256, 384), "Factorial design")
    write(out / "policies.csv", scores)
    write(out / "contrasts.csv", pairs)
    hashes = {}
    for name in ("availability.csv", "policies.csv", "contrasts.csv"):
        hashes[name] = digest(out / name)
        if ref:
            need(
                digest(ref / "outputs/vintages" / name) == hashes[name], "Changed reference " + name
            )
    obj = dict(
        before=SEALED,
        targets=locks,
        draws=b.DRAWS,
        hashes=hashes,
        policies=len(scores),
        contrasts=len(pairs),
    )
    print(obj["hashes"])
    dump(out / "summary.json", obj)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--reference", type=Path)
    args = p.parse_args()
    run(args.out, args.reference)
