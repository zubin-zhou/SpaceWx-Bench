"""Reconstruct decisions by routing from old to new and verify all envelopes."""
import argparse
import csv
from datetime import date, datetime, timedelta
import hashlib
from itertools import product
import json
from pathlib import Path
import sys

import numpy as np


def ok(a, msg):
    if not a:
        raise ArithmeticError(msg)


def load(f):
    with f.open(encoding="utf8", newline="") as z:
        return list(csv.DictReader(z, strict=True))


def data(root, menu):
    def seconds(t):
        return round(datetime.fromisoformat(t).timestamp())
    office = {(x["archive"], seconds(x["scheduled_utc"])): x
              for x in load(root/"vintages/messages.csv") if x["status"] in ("chosen", "retained")}
    ready = {x["doc"]: x for x in load(root/"radio/data/report.csv") if x["status"] == "ready"}
    docs = {x["doc"]: x for x in load(root/"radio/data/documents.csv") if x["status"] == "ready"}
    daily = {}
    for v in load(root/"radio/data/values.csv"):
        s = v["doc"]
        if s not in ready or s not in docs or not int(v["flux"] or 0):
            continue
        src = docs[s]
        stop = max(seconds(src["issued_utc"])+59, seconds(src["archive_utc"]))
        offset = (date.fromisoformat(v["date"])-date.fromisoformat(src["origin"])).days
        ok(1 <= offset <= 3 and offset == int(v["position"]), "Slot index")
        daily[v["date"], offset] = (s, stop, int(v["flux"]), int(ready[s]["flux"]))
    kp = {x["target_utc"]: int(x["kp_thirds"])
          for a in ("data", "data-2026") for x in load(root/"kp"/a/"observations.csv")}
    xr = {x["target_utc"][:10]: int(x["flux"]) for x in load(root/"flare/data/days.csv")}
    radio = {x["date"]: int(x["flux"]) for x in load(root/"radio/data/daily.csv") if x["primary"] == "1"}
    recs, seen = {}, set()
    for raw in menu.read_bytes().splitlines():
        x = json.loads(raw)
        k, d = x["clock"], x["target"]
        start = seconds(d+"T00:00:00Z")
        if k.startswith("rsga"):
            lead = int(k[-2:])
            end = start + (20-lead)*3600
            item = daily.get((d, (lead+3)//24))
            slots = [None if item is None else [item[0], end-item[1], list(item[2:])]]
            obs = [radio[d]]
        else:
            end = start-41100
            archive, convention = k.split("-")
            slots = []
            for i in (0, 1, 2, 3):
                r = office.get((archive, end-300-i*43200))
                if r is None:
                    slots.append(None)
                    continue
                pad = 59 * int(convention == "end")
                lag = min(end-seconds(r["issued_utc"])-pad,
                          end-seconds(r["stamp_utc"])-pad*int(archive == "iem"))
                values = list(r.values())[8+9*(i//2):17+9*(i//2)]
                slots.append([r["sha256"], lag, list(map(int, values))])
            obs = [kp[d+f"T{h:02d}:00:00Z"] for h in range(0, 24, 3)]+[100*xr[d]]
        ok(slots == x["items"] and seconds(x["decision"]) == end and (k, d) not in recs, (k, d))
        for item in slots:
            if item and item[1] in range(10800):
                ok((k, item[0]) not in seen, "Shared file")
                seen.add((k, item[0]))
        recs[k, d] = slots, obs
    ok(len(recs) == 9583, "Missing cases")
    return recs, len(seen)


def score(task, slots, obs, delays):
    fallback = [6]*8+[5]
    chosen = fallback
    for i in reversed(range(len(slots))):
        v = slots[i]
        if i == 0:
            old = chosen
        if v and v[1] >= delays[i]:
            chosen = v[2]
    use = int(chosen is not old)
    if task == "D4":
        pred, base = chosen[:8], old[:8]
    elif task == "D5":
        pred, base, obs = chosen[8:], old[8:], obs[8:]
    elif not use:
        return (0,), 0, 0
    else:
        f, x = chosen
        base, obs = [2*x], [2*obs[0]]
        pred = [2*f if task == "D6" else f+x]
    def loss(x, y):
        return (x-y)**2 if task == "D5" else abs(x-y)
    return (tuple(loss(a, y)-loss(b, y) for a, b, y in zip(pred, base, obs)),
            sum(a != b for a, b in zip(pred, base)), use)


def alternatives(task, slots, obs, b):
    axes = [(0, b) if v and 0 <= v[1] < b else (0,) for v in slots]
    return [(score(task, slots, obs, delays)[0], sum(x > 0 for x in delays))
            for delays in product(*axes)]


def verify(row, subset, cases):
    k, task, p = (row[x] for x in ("clock", "task", "period"))
    keys = sorted(d for a, d in cases if a == k and (d < "2026" if "-" in p else d[:4] == p))
    items = [cases[k, d] for d in keys]
    vals = [score(task, r, y, [0]*4) for r, y in items]
    n = len(keys)
    num = sum(sum(v) for v, _, _ in vals)
    issued = sum(v[2] for v in vals)
    changed = sum(v[1] for v in vals)
    size = len(vals[0][0])
    scale = {"D4":3, "D5":10000}.get(task, 2)
    for field, value in dict(cells=size*n, issued=issued, numerator=num, scale=scale, days=n,
                             changed=changed, missing=sum(not r[0] for r, _ in items)).items():
        ok(int(row[field]) == value, (k, task, p, field))
    ok(abs(float(row["delta"])-num/(scale*size*n)) < 1e-10, "Mean")
    events = {0, 60, 180, 300, 900, 1800, 3600, 10800}
    events.update(v[1]+1 for r, _ in items for v in r if 0 <= (v[1] if v else -1) < 10800)
    ok(sorted(events) == [int(r["seconds"]) for r in subset], "Knots")
    all_values = []
    other = {"file": [], "common": []}
    for r in subset:
        b = int(r["seconds"])
        fixed = sum(sum(score(task, a, y, [b]*4)[0]) for a, y in items)
        all_values.append(fixed)
        extremes = [0, 0, 0, 0]
        moves = []
        count = 0
        for (slots, obs), (v, _, _) in zip(items, vals):
            opts = alternatives(task, slots, obs, b)
            count += max(c for _, c in opts)
            for j, fn in enumerate((min, max)):
                extremes[j] += fn(sum(vec) for vec, _ in opts)
                extremes[2+j] += sum(fn(a) for a in zip(*(vec for vec, _ in opts)))
            if b == 10800:
                grid = [(sum(v)-sum(w))*(1 if num > 0 else -1) for w, _ in opts]
                # Empirical property only. Check before using the greedy certificate.
                ok(max(grid) == max(g for g, (_, c) in zip(grid, opts) if c <= 1), "Cost geometry")
                moves.append(max(grid))
        a, z, l, h = extremes
        compare = dict(fixed=fixed, common_min=min(all_values), common_max=max(all_values),
                       file_min=a, file_max=z, relaxed_min=l, relaxed_max=h, ambiguous=count,
                       denominator=scale*size*n)
        ok(all(int(r[x]) == value for x, value in compare.items()), (k, task, p, b))
        for which, pair in (("file", (a, z)), ("common", (min(all_values), max(all_values)))):
            adverse = pair[0] if num > 0 else -pair[1] if num < 0 else -max(map(abs, pair))
            other[which].append((b, adverse))
    for which, path in other.items():
        for name, weak in [("_tie_or_flip", bool(num)), ("_flip", False)]:
            ok(row[which+name] == next((str(b) for b, v in path if v < int(weak)), ""), "Radius")
    if num:
        cum = np.cumsum(sorted(moves, reverse=True))
        for field, side in [("min_files", "left"), ("reverse_files", "right")]:
            a = cum.searchsorted(abs(num), side=side)
            ok(row[field] == (str(a+1) if a < len(cum) else ""), "File count")


def tiny():
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from bounds import choices, min_cost
    obs = [2, 8, 3, 6, 1, 3, 7, 6, 100]
    old = [[str(i), j, [i+4]*8 + [10*i]] for i, j in enumerate([2, 1, 1, 4])]
    later = [None, None] + [[a, b+86400, c] for a, b, c in old[:2]]
    count = 0
    for task in ("D4", "D5"):
        _, path, _ = choices(task, obs[:8] if task == "D4" else obs[-1], old)
        for b in range(6):
            scores = []
            for delays in product(range(b+1), repeat=4):
                value = score(task, old, obs, delays)[0]
                future = score(task, later, obs, (0, 0)+delays[:2])[0]
                scores.append(sum(value)+sum(future))
                count += 1
            ok(path[max(t for t in path if t <= b)][1:3] == (min(scores), max(scores)), "Toy")
    ok(min_cost([[(0, 5), (1, 0), (2, -1)]], 1, 5) == (1, 2), "Tie")
    return count


def run(root, freeze, out, proof):
    recs, amb = data(root, freeze/"menu.jsonl")
    curve = load(out/"curve.csv")
    summary = load(out/"summary.csv")
    ok(len(summary) == 70 and load(out/"grid.csv") ==
       [r for r in curve if int(r["seconds"]) in (0, 60, 180, 300, 900, 1800, 3600, 10800)], "Grid")
    def key(r):
        return r["task"], r["clock"], r["period"]
    index = {key(r):r for r in summary}
    ok(len(index) == 70 and {key(r) for r in curve} == set(index), "Roster")
    for x, row in index.items():
        verify(row, [r for r in curve if key(r) == x], recs)
    previous = [(741, 368, .00387773722628), (268, 216, -.00671550671551),
                (560, 272, .00376368613139), (272, 216, -.00961538461538),
                (741, 112, -.000105291970803), (268, 39, -.00277326007326),
                (560, 79, -.000182664233577), (272, 39, -.00277326007326)]
    for x, (m, n, d) in zip(product(("D4", "D5"), ("iem-start", "ncei-start"), ("2023-25", "2026")),
                            previous, strict=True):
        r = index[x]
        ok(int(r["issued"]) == m and int(r["changed"]) == n and abs(float(r["delta"])-d) < 1e-12, x)
    obj = dict(contrasts=len(index), curve=len(curve), prior=len(previous), cases=len(recs),
               ambiguous=amb, synthetic=tiny(), result=hashlib.sha256((out/"result.json").read_bytes()).hexdigest())
    with proof.open("x", encoding="ascii", newline="\n") as f:
        f.write(json.dumps(obj, sort_keys=True, indent=2)+"\n")
    print(obj)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for x in ("freeze", "scores", "proof"):
        p.add_argument(x, type=Path)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    a = p.parse_args()
    run(a.root, a.freeze, a.scores, a.proof)
