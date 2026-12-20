"""Make daily false-hour totals and event notices for the fixed validation path.

Only the two compact change tables are distributed. This script needs a
private study. For the delay checks see lag_inputs.py.
"""
import argparse
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "analysis/warnings"))
from matched import load, score_options, read, recount, require, save
from wx_metrics import detect

MODELS = ("Bulletin", "History")
CAPS = tuple(range(25, 256))
BASE = 127


def cutoffs(p, val, limits):
    """Take the first prefix reaching each union size. No test data."""
    neg = np.flatnonzero(p.y == 0)
    require(len(neg) == 2559, "Validation calendar")
    order = [neg[np.lexsort((-z[neg], -a[neg]))] for a, z in zip(val, p.ties)]
    counts = [0, 0]
    q = [(2.0, 0), (2.0, 0)]
    targets = set()
    found = {}
    for j in range(2 * len(neg)):
        h = j % 2
        idx = order[h][counts[h]]
        counts[h] += 1
        q[h] = (val[h, idx], p.ties[h, idx])
        targets.add(idx)
        cap = len(targets)
        if cap not in limits or cap in found:
            continue
        use = recount.alert(val, p.ties, q)[:, neg]
        require(use.any(0).sum() == cap and list(use.sum(1)) == counts, "Validation use")
        found[cap] = tuple(q)
        if len(found) == len(limits):
            break
    require(list(found) == list(limits), "Missing thresholds")
    for pct in (1, 2, 5, 10):
        n = len(neg) * pct // 100
        if n in found:
            require(list(found[n]) == recount.calibrate(val, p.ties, neg, pct), "Reference cutoff")
    return found


def scheduled(panels, z):
    return {
        name: [score_options(p, z[name], z["fallback"])[:, 0].reshape(2, -1)
               for p in panels] for name in MODELS
    }


def calibrate(panels, prob, caps=CAPS):
    return {name: cutoffs(panels[0], prob[name][0], caps) for name in MODELS}


def score(panels, prob, limits, design, lag, caps, out):
    truth = {r["target_utc"]: int(r["gfz"]) for r in read("KP", "verify")}
    notices, false, summary = [], [], []
    for window, p in enumerate(panels[1:], 1):
        y = np.array([truth[k] for k in p.t])
        dates, day = np.unique(p.t.astype("U10"), return_inverse=True)
        require(len(dates) * 8 == len(y), "Expected whole UTC days")
        for name in MODELS:
            values = prob[name][window]
            require(np.isfinite(values).all() and values.shape == (2, len(y)), "Missing forecasts")
            loss = float(((values - y) ** 2).mean())
            old_f, old_n = np.zeros(len(dates), int), np.full(len(p.t), -1, int)
            for cap in caps:
                flags = recount.alert(values, p.ties, limits[name][cap])
                e = detect(p.t, y, flags)
                daily = np.bincount(day, weights=e.false, minlength=len(dates)).astype(int)
                require((daily >= old_f).all(), "False hours decreased")
                idx = e.onset[e.hours[e.onset] != old_n[e.onset]]
                require((e.hours[idx] > old_n[idx]).all(), "Notice decreased")
                key = dict(design=design, lag=lag, model=name, cap=cap)
                notices.extend(dict(**key, onset=p.t[k], notice=int(e.hours[k])) for k in idx)
                false.extend(dict(**key, date=dates[k], hours=int(daily[k]))
                             for k in np.flatnonzero((daily != old_f) | (cap == caps[0])))
                summary.append(dict(**key, year=p.year, H=int(e.hit.sum()), F=int(daily.sum()),
                                    H24=int((e.hours >= 24).sum()), H48=int((e.hours == 48).sum()),
                                    brier=loss, events=len(e.onset)))
                old_f, old_n = daily, e.hours
    for group, rows in zip(out, (notices, false, summary)):
        group.extend(rows)


def write_tables(dest, out):
    dest.mkdir(exist_ok=False, parents=True)
    for name, part in zip(("notices", "daily", "audit"), out):
        save(dest / (name + ".csv"), part)
        print(name, len(part))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    g = parser.add_mutually_exclusive_group(required=True)
    g.add_argument("--study", type=Path)
    g.add_argument("--archive", type=Path)
    parser.add_argument("--source", type=Path, help="Original OMNI2 files for the annual models")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if not __debug__ or (args.archive and args.source):
        parser.error("Use normal Python. Delay checks need --study and --source together.")
    z, _, _, _, panels, _ = load(path=args.archive, study=args.study)
    base = scheduled(panels, z)
    locked = calibrate(panels, base)
    out = [[], [], []]
    score(panels, base, locked, "base", 2, CAPS, out)
    if args.source:
        from lag_inputs import lagged
        for lag, kind, prob in lagged(args.study, args.source, panels, z):
            limits = locked if kind == "fixed" else calibrate(panels, prob, [BASE])
            score(panels, prob, limits, kind, lag, [BASE], out)
    write_tables(args.out, out)


if __name__ == "__main__":
    main()
