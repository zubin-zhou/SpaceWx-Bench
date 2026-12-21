"""Joint file delay sensitivity. Each score has its own adversarial schedule."""
from collections import defaultdict
from itertools import combinations
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from flow import HERE, CAP, LOCK, SOURCES, argparse, csv, digest, json, rows, save, require

MENU = "4b0aa6ee2a10ae375a6b5e29a7c87efb7d4cf3ffa0f1c35fe83d74b033ccff60"
TRUTH = {
    "kp/data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    "kp/data-2026/observations.csv": "b013ac067e6c6f30f8597d05fcf3bc60eebf04676e1aca54a4b4eb42043c34cf",
    "flare/data/days.csv": "1564140e678fccc09e3d3b0745525ac9525179cb1b3853c85d9602405f1c6478",
    "radio/data/daily.csv": "acd31ae683b325a811f10122215a919ac7c49ebbd2be418f86b222089c9ee05b",
}
GRID = (0, 60, 180, 300, 900, 1800, 3600, 10800)
SCALE = dict(D4=3, D5=10000, D6=2, **{"D6-half": 2})


def open_inputs(root, folder):
    menu = folder / "menu.jsonl"
    s = json.loads((folder / "seal.json").read_bytes())
    require(digest(menu) == s["sha256"] == MENU and digest(HERE / "protocol.md") == s["plan"]
            == LOCK and s["source"] == SOURCES and s["n"] == 9583, "Freeze")
    for f, h in SOURCES.items():
        require(digest(root / f) == h, "Unmatched source")
    panel = defaultdict(list)
    for line in menu.read_bytes().splitlines():
        rec = json.loads(line)
        panel[rec["clock"]].append((rec["target"], rec["items"]))
    truth = defaultdict(dict)
    for name in TRUTH:
        for r in rows(root, name, TRUTH):
            if "kp_thirds" in r:
                t = r["target_utc"]
                d = truth[t[:10]]
                a = d.setdefault("D4", [])
                require(t[10:] == f"T{3*len(a):02d}:00:00Z", "Kp target")
                a.append(int(r["kp_thirds"]))
            elif "date" in r:
                if r["date"] >= "2023":
                    require(r["primary"] == "1" and int(r["flux"]) > 0, "Flux")
                    truth[r["date"]]["D6"] = int(r["flux"])
            else:
                require(r["flux"] in ("0", "1"), "X1 day")
                truth[r["target_utc"][:10]]["D5"] = 100 * int(r["flux"])
    require(len(truth) == 1369 and all(len(d["D4"]) == 8 and len(d) == 3 for d in truth.values()),
            "Incomplete verification")
    return panel, truth


def evaluate(task, obs, slots, off):
    """Loss vector in integer units, count changed predictions and issued pairs."""
    if not slots[0] or slots[0][1] < 0 or 0 in off:
        return ((0,) * (8 if task == "D4" else 1), 0, 0)
    new = slots[0][2]
    if task.startswith("D6"):
        f, v = new
        point = (f + v) if task.endswith("half") else 2*f
        return ((abs(point - 2*obs) - 2*abs(v - obs),), int(f != v), 1)
    old = next((x[2] for i, x in enumerate(slots[1:], 1)
                if x and x[1] >= 0 and i not in off), [6]*8 + [5])
    if task == "D5":
        return (((new[-1]-obs)**2 - (old[-1]-obs)**2,), int(new[-1] != old[-1]), 1)
    return (tuple(abs(p-y)-abs(q-y) for p, q, y in zip(new, old, obs)),
            sum(p != q for p, q, _ in zip(new, old, obs)), 1)


def choices(task, obs, slots):
    uncertain = {i: x[1]+1 for i, x in enumerate(slots) if x and 0 <= x[1] < CAP}
    options = {}
    for k in range(len(uncertain)+1):
        for off in combinations(uncertain, k):
            vec, changed, issued = evaluate(task, obs, slots, off)
            options[off] = max((uncertain[i] for i in off), default=0), vec
            if not k:
                base = (sum(vec), changed, issued)
    switches = {}
    for b in sorted({0, *uncertain.values()}):
        eligible = tuple(i for i, at in uncertain.items() if at <= b)
        values = [v for first, v in options.values() if first <= b]
        totals = list(map(sum, values))
        switches[b] = (sum(options[eligible][1]), min(totals), max(totals),
                       sum(map(min, zip(*values))), sum(map(max, zip(*values))), len(eligible))
    return base, switches, [(len(off), sum(v)) for off, (_, v) in options.items()]


def min_cost(sets, sign, threshold):
    # Ignore moves that fail to improve on zero cost. Keep the best for each cost.
    dp = np.array([0], dtype=np.int64)
    for opts in sets:
        gains = {0: 0}
        for k, v in opts:
            gain = sign * (opts[0][1] - v)
            if gain > gains.get(k, 0):
                gains[k] = gain
        if len(gains) == 1:
            continue
        cand = np.full(len(dp)+max(gains), -(1 << 60), dtype=np.int64)
        for k, a in gains.items():
            cand[k:k+len(dp)] = np.maximum(cand[k:k+len(dp)], dp+a)
        dp = cand
    return tuple(next((i for i, x in enumerate(dp) if x >= h), "")
                 for h in (threshold, threshold+1))


def interval(years, outcomes, div):
    rng = np.random.default_rng(141461)
    sums = np.zeros((10000, 2), dtype=np.int64)
    active = 0
    for year in sorted(set(years)):
        arr = [r for r, z in zip(outcomes, years) if z == year]
        blocks = [arr[i:i+28] for i in range(0, len(arr), 28)]
        active += sum(any(x[1] for x in a) for a in blocks)
        stats = np.array([[sum(r[0] for r in a), len(a)] for a in blocks])
        sums += stats[rng.integers(len(stats), size=(10000, len(stats)))].sum(1)
    if active < 2:
        return active, "", ""
    return active, *np.quantile(sums[:, 0] / (sums[:, 1]*div), [.025, .975])


def curve(key, daily, calendar):
    div = SCALE[key["task"]]
    cells = 8 if key["task"] == "D4" else 1
    count = len(daily) * cells
    stats, schedules, options = zip(*daily)
    changes = defaultdict(lambda: np.zeros(6, dtype=np.int64))
    for switches in schedules:
        prior = np.zeros(6, dtype=np.int64)
        for b, now in switches.items():
            changes[b] += now - prior
            prior = np.array(now)
    total = sum(x[0] for x in stats)
    issued = sum(x[2] for x in stats)
    sign = int(total > 0) - int(total < 0)
    path = []
    common_low, common_high = total, total
    a = np.zeros(6, dtype=np.int64)
    best = {p + q: "" for p in ("file", "common") for q in ("_tie_or_flip", "_flip")}
    for b in sorted(set(changes).union(GRID)):
        a += changes[b]
        fixed, lo, hi, left, right, n = a
        common_low, common_high = min(common_low, fixed), max(common_high, fixed)
        require(left <= lo <= common_low <= total <= common_high <= hi <= right, "Envelope")
        path.append(dict(**key, seconds=b, denominator=div*count, fixed=fixed, common_min=common_low,
                         common_max=common_high, file_min=lo, file_max=hi,
                         relaxed_min=left, relaxed_max=right, ambiguous=n))
        for p, x, z in (("common", common_low, common_high), ("file", lo, hi)):
            side = x if sign > 0 else -z if sign < 0 else -max(abs(x), abs(z))
            for q, hit in (("_tie_or_flip", side <= 0 if sign else side < 0), ("_flip", side < 0)):
                if hit and best[p+q] == "":
                    best[p+q] = b
    costs = min_cost(options, sign, abs(total)) if sign else ("", "")
    vals = [r[0] for r in stats]
    active, low, high = interval([k[:4] for k in calendar], stats, cells*div)
    desc = dict(**key, days=len(daily), missing=sum(v[0] is None for v in calendar.values()),
                issued=issued, changed=sum(x[1] for x in stats), cells=count, scale=div,
                numerator=total, delta=total/(div*count),
                conditional=total/(div*issued*cells) if issued else "", active=active, low=low, high=high,
                delete_min=(total-max(vals))/(div*(count-cells)),
                delete_max=(total-min(vals))/(div*(count-cells)), **best,
                min_files=costs[0], reverse_files=costs[1])
    return desc, path


def write(folder, name, seq):
    with (folder / name).open("x", newline="", encoding="ascii") as f:
        out = csv.DictWriter(f, list(seq[0]), lineterminator="\n")
        out.writeheader()
        for r in seq:
            out.writerow({k: format(x, ".12g") if isinstance(x, (float, np.floating)) else x
                          for k, x in r.items()})


def run(root, folder, out):
    panel, truth = open_inputs(root, folder)
    out.mkdir(parents=True, exist_ok=False)
    summary, paths = [], []
    for clock, cases in panel.items():
        for task in (("D6", "D6-half") if clock.startswith("rsga") else ("D4", "D5")):
            scores = {d: choices(task, truth[d][task[:2]], slots) for d, slots in cases}
            for period in ("2023", "2024", "2025", "2023-25", "2026"):
                keys = {d: x for d, x in cases if (d < "2026" if period == "2023-25"
                                                     else d.startswith(period))}
                key = dict(task=task, clock=clock, period=period)
                desc, path = curve(key, [scores[k] for k in keys], keys)
                summary.append(desc)
                paths.extend(path)
    write(out, "summary.csv", summary)
    write(out, "curve.csv", paths)
    write(out, "grid.csv", [r for r in paths if r["seconds"] in GRID])
    save(out / "result.json", dict(plan=LOCK, menu=MENU, targets=TRUTH, n=len(paths),
                                   tables={p.name: digest(p) for p in out.glob("*.csv")}))
    print(len(summary), "contrasts", len(paths), "curve points")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("freeze", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--root", type=Path, default=HERE.parent)
    a = p.parse_args()
    run(a.root, a.freeze, a.out)
