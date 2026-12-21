"""One new observation stream across four tasks. Standard library only.

Each dated input contains only earlier validation sums. Fit or implement a policy
on one such object at a time. Keep the outcome table away from inference code.
"""

import argparse
import csv
from datetime import datetime, timedelta
import hashlib
import itertools
import json
import math
from pathlib import Path

HERE = Path(__file__).resolve().parent
PLAN = "d6e4324bd0af40d6742ba1966617f84250848440a2453e2bd0766ed83c538663"
BASE = "b0058133b43d2f49324a45a9b89ea6480a9b8f48760379addd2f70354fc6fdb7"
FIELDS = "year old new complete block early n learner task base D W B".split()
PAIRS = [(72, 48), (48, 24), (72, 24)]
MODELS = ["tree", "linear", "attention"]
TASKS = ["Dst", "Kp", "entry", "occupancy"]
KEY = "year old new learner complete".split()
DETAIL = KEY + ["through_utc", "support", "fallback", "pooled", "state", *TASKS, "A", "B", "regret"]
DATES = "%Y-%m-%dT%H:%M:%SZ"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def save(path, obj):
    with path.open("x", encoding="ascii", newline="\n") as f:
        json.dump(obj, f, allow_nan=False, indent=2, sort_keys=True)
        f.write("\n")


def validation_end(y):
    return datetime(y - 1, 12, 5)


def slots(y):
    start = datetime(y, 1, 1)
    end = datetime(y, 10, 1) if y == 2026 else datetime(y + 1, 1, 1)
    result = {}
    v = start + timedelta(days=3)
    while v < end:
        stamp = v + timedelta(hours=4)
        tag = ((v - start).days // 28, int(stamp < validation_end(y + 1)))
        n, _ = result.get(tag, (0, None))
        result[tag] = (n + 1, stamp.strftime(DATES))
        v += timedelta(hours=3)
    return result


def keys(y):
    return [(y, o, n, m, s) for (o, n), m, s in itertools.product(PAIRS, MODELS, [0, 1])]


def load_cells(folder):
    meta = read(folder / "summary.json")
    need(
        meta["protocol"] == BASE == sha(HERE / "protocol.md")
        and meta["choice"] == PLAN == sha(HERE / "choice.md"),
        "Design",
    )
    need(
        meta["cells"] == sha(folder / "cells.csv")
        and meta["start"] == 1975
        and meta["stop"] in (2025, 2026),
        "Panel",
    )
    expected = {y: slots(y) for y in range(1975, meta["stop"] + 1)}
    sums = {y: {} for y in expected}
    counts = {}
    with (folder / "cells.csv").open(encoding="ascii", newline="") as f:
        rows = csv.reader(f, strict=True)
        need(next(rows, None) == FIELDS, "Cell header")
        for row in rows:
            y, old, new, c, b, t, n = (int(k) for k in row[:7])
            model, task = row[7:9]
            need(
                (old, new) in PAIRS and c in (0, 1) and model in MODELS and task in TASKS and n > 0,
                "Invalid row",
            )
            need(y in expected and (b, t) in expected[y], "Block")
            loss = tuple(float(k) for k in row[9:])
            need(len(loss) == 4 and all(math.isfinite(v) and v >= 0 for v in loss), "Square sums")
            key = (old, new, model, c, b, t, task)
            need(key not in sums[y], "Repeated cell")
            sums[y][key] = (n, *loss)
            match = (y, old, c, b, t)
            need(counts.setdefault(match, n) == n, "Status depends on task or model")
    total = 0
    for y, blocks in expected.items():
        seen = 0
        for (b, t), (n, _) in blocks.items():
            total += n
            for old, new in PAIRS:
                both = 0
                for c in (0, 1):
                    n0 = counts.get((y, old, c, b, t), 0)
                    both += n0
                    if n0:
                        for m, j in itertools.product(MODELS, TASKS):
                            need(
                                sums[y].get((old, new, m, c, b, t, j), (0,))[0] == n0,
                                "Task missing",
                            )
                            seen += 1
                need(both == n, "Calendar missing or duplicated")
        need(seen == len(sums[y]), "Inventory")
    need(total == meta["keys"], "Calendar length")
    return sums, expected


def released(sums, periods, y):
    # No cell of decision year y or any later year is indexed.
    result = []
    end = validation_end(y)
    for prev in range(y - 5, y):
        blockset = {k: v for k, v in periods[prev].items() if v[1] < end.strftime(DATES)}
        need(blockset, "No previous blocks")
        for o, h, m, c, b, t, j in sorted(sums[prev]):
            if (b, t) not in blockset:
                continue
            n, L0, LD, LW, _ = sums[prev][o, h, m, c, b, t, j]
            result.append([prev, o, h, m, c, b, t, j, n, L0, LD, LW])
    return dict(
        year=y,
        cutoff=end.strftime(DATES),
        through_utc=max(p[1] for p in blockset.values()),
        columns="previous_year old new learner complete block early task n base D W".split(),
        rows=result,
    )


def opt(by_task):
    if min(q[0] for q in by_task.values()) <= 0:
        return None
    contrasts = [(d - w) / prev for prev, d, w in by_task.values()]
    pos = max([0.0, *contrasts])
    neg = max([0.0, *[-x for x in contrasts]])
    p = neg / (pos + neg) if pos + neg else 0.5
    own = [1.0 if v < 0 else 0.0 if v > 0 else 0.5 for v in contrasts]
    return p, own, pos, neg, p * pos


def decisions(valid):
    y = valid["year"]
    cut = validation_end(y).strftime(DATES)
    need(valid["through_utc"] < cut == valid["cutoff"], "Training release")
    grouped = {}
    for prev, o, h, m, c, b, t, j, n, L0, LD, LW in valid["rows"]:
        need(y - 5 <= prev < y and (prev < y - 1 or t == 1), "Late cell")
        grouped.setdefault((o, h, m, c, j), []).append((n, L0, LD, LW))

    def sample(o, h, m, status):
        sums = {}
        sizes = []
        for j in TASKS:
            vals = [r for c in status for r in grouped.get((o, h, m, c, j), [])]
            sizes.append(sum(a[0] for a in vals))
            sums[j] = [math.fsum(a[i] for a in vals) for i in range(1, 4)]
        need(len(set(sizes)) == 1, "Validation supports")
        return sizes[0], opt(sums)

    for item in keys(y):
        _, o, h, m, c = item
        _, all_status = sample(o, h, m, [0, 1])
        n, state = sample(o, h, m, [c])
        if all_status is None:
            yield [*item, valid["through_utc"], n, "equal", 0.5, 0.5, *[0.5] * 4, "", "", ""]
        else:
            p, own, a, b, regret = state or all_status
            yield [
                *item,
                valid["through_utc"],
                n,
                "pool" if state is None else "none",
                all_status[0],
                p,
                *own,
                a,
                b,
                regret,
            ]


def emit(data, out, train):
    sums, periods = load_cells(data)
    out.mkdir(parents=True, exist_ok=False)
    features = {}
    rows = []
    for y in range(1980, max(periods) + 1):
        train_only = released(sums, periods, y)
        code = hashlib.sha256(
            json.dumps(train_only, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        features[y] = code
        if train:
            rows.extend(decisions(train_only))
        else:
            save(out / (str(y) + ".json"), train_only)
    save(out / "views.json", features)
    if train:
        with (out / "choices.csv").open("x", encoding="ascii", newline="") as f:
            wr = csv.writer(f, lineterminator="\n")
            wr.writerow(DETAIL)
            wr.writerows(rows)
        save(
            out / "policy.json",
            dict(
                first=1980,
                last=max(periods),
                decisions=len(rows),
                protocol=PLAN,
                rule=sha(HERE / "acquire.py"),
                choices=sha(out / "choices.csv"),
                inputs=sha(out / "views.json"),
            ),
        )
    print(len(features), "prior windows", len(rows), "decisions")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("training", "fit"))
    p.add_argument("data", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    emit(a.data, a.out, a.mode == "fit")
