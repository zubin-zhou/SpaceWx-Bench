"""Observation-only alternatives to shrinking the radio forecast halfway."""
import argparse
from datetime import date, timedelta
from fractions import Fraction as Q
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from flow import HERE, digest, require, save, rows
from bounds import MENU, TRUTH, write
from audit import load

DESIGN = "2cda24a42595706e0e25dd8fe1315d4bad1ed926ec111b5ea838cae9baf98a28"
LABELS = ["obs", "forecast", "mean7", "mean27", "half7", "half27", "rotate",
          "half_rotate", "trend"]
LEADS = (21, 45, 69)


def origins(menu):
    issued, roster = {}, []
    for r in map(json.loads, menu.read_bytes().splitlines()):
        if not r["clock"].startswith("rsga-"):
            continue
        when, target = date.fromisoformat(r["decision"][:10]), date.fromisoformat(r["target"])
        h = int(r["clock"][5:])
        require((target-when).days*24-3 == h and r["decision"][10:] == "T23:00:00Z", "Horizon")
        value = r["items"][0]
        if value and value[1] >= 0:
            pair = value[2]
            require(issued.setdefault(when, (pair[1], value[0])) == (pair[1], value[0]), "Origin")
        else:
            pair = None
        roster.append((target, h, when, pair))
    require(len(roster) == len(set((d, h) for d, h, _, _ in roster)) == 1369*3, "Schedule")
    return issued, roster


def build(menu, out):
    require(digest(menu) == MENU and digest(HERE/"controls.md") == DESIGN, "Freeze")
    issued, roster = origins(menu)
    plan = []
    for target, h, origin, pair in roster:
        row = {"target": str(target), "lead": h, "issued": int(bool(pair))}
        if pair:
            f, x = map(Q, pair)
            def earlier(ago):
                when = origin-timedelta(days=ago)
                require(ago > 0 and when < origin, "Time")
                return issued.get(when, (None,))[0]
            def avg(length):
                obs = [x] + [v for i in range(1, length) if (v := earlier(i)) is not None]
                return sum(obs)/len(obs), len(obs)
            h_days = (target-origin).days
            a, m = avg(7)
            b, n = avg(27)
            p = earlier(27-h_days)
            q = earlier(h_days)
            row.update(n7=m, n27=n, rotate_missing=int(p is None), trend_missing=int(q is None))
            v = Q(p) if p else x
            t = x+(x-q)/2 if q else x
            values = [(x+f)/2, x, f, a, b, (a+x)/2, (b+x)/2, v, (v+x)/2, t]
            row.update(zip(["candidate"]+LABELS, map(str, values), strict=True))
        plan.append(row)
    save(out, dict(design=DESIGN, menu=MENU, rows=plan))
    print(len(plan), "scheduled", digest(out))


def run(path, pin, root, reference, dest):
    require(digest(path) == pin, "Forecast menu")
    plan = json.loads(path.read_bytes())
    require(plan["menu"] == MENU and plan["design"] == DESIGN == digest(HERE/"controls.md"), "Plan")
    y = {r["date"]:int(r["flux"]) for r in rows(root, "radio/data/daily.csv", TRUTH)
         if r["primary"] == "1"}
    dates = sorted(set(r["target"] for r in plan["rows"]))
    index = {(r["target"], r["lead"]):r for r in plan["rows"]}
    require(len(dates) == 1369 and len(index) == 1369*3, "Dates")
    keys = [(h, x) for h in LEADS for x in LABELS]
    losses = np.zeros((len(dates), len(keys), 2))
    for i, d in enumerate(dates):
        for j, (h, label) in enumerate(keys):
            r = index[d, h]
            if r["issued"]:
                losses[i, j] = [float(abs(Q(r[s])-y[d])) for s in ("candidate", label)]
    ref = {(int(r["clock"][5:]), r["period"]):float(r["delta"]) for r in load(reference)
           if r["task"] == "D6-half"}
    z = losses[:, :, 0] - losses[:, :, 1]
    summary, intervals, coverage = [], [], []
    for p in ("2023", "2024", "2025", "2023-25", "2026"):
        keep = [i for i, d in enumerate(dates) if (d < "2026" if p == "2023-25" else d[:4] == p)]
        for h in LEADS:
            available = [index[dates[i], h] for i in keep if index[dates[i], h]["issued"]]
            coverage.append(dict(period=p, lead=h, days=len(keep), issued=len(available),
                                 missed7=sum(r["n7"] < 2 for r in available),
                                 missed27=sum(r["n27"] < 2 for r in available),
                                 missed_rotate=sum(r["rotate_missing"] for r in available),
                                 missed_trend=sum(r["trend_missing"] for r in available)))
        for j, (h, label) in enumerate(keys):
            n = next(r["issued"] for r in coverage if r["period"] == p and r["lead"] == h)
            delta = z[keep, j].mean()
            if label == "obs":
                require(abs(delta-ref[h, p]) < 1e-10, "Carry comparison")
            ae = losses[keep, j].sum(axis=0)
            summary.append(dict(period=p, lead=h, control=label, days=len(keep), issued=n,
                                candidate_mae_issued=ae[0]/n, control_mae_issued=ae[1]/n,
                                delta_scheduled=delta, delta_issued=(ae[0]-ae[1])/n))
    for span in (28, 56):
        rng = np.random.default_rng(141462)
        sims, centers = [], []
        for boundaries in ((0, 365, 731, 1096), (1096, 1369)):
            totals = np.zeros((10000, len(keys)+1))
            for start, end in zip(boundaries, boundaries[1:]):
                blocks = [z[k:min(k+span, end)] for k in range(start, end, span)]
                sums = np.array([[len(u), *u.sum(0)] for u in blocks])
                for _ in blocks:
                    totals += sums[rng.integers(len(blocks), size=len(totals))]
            sims.append(totals[:, 1:]/totals[:, :1])
            centers.extend(z[boundaries[0]:boundaries[-1]].mean(axis=0))
        draws = np.hstack(sims)
        sd = draws.std(0, ddof=1)
        require(np.all(sd > 0) and draws.shape == (10000, 54), "Deviations")
        q = np.quantile(np.max(np.abs((draws-centers)/sd), axis=1), .95)
        for j, center in enumerate(centers):
            h, label = keys[j % len(keys)]
            a, b = np.quantile(draws[:, j], [.025, .975])
            intervals.append(dict(period="2023-25" if j < len(keys) else "2026",
                                  lead=h, control=label, span=span, delta=center, low=a, high=b,
                                  critical=q, sd=sd[j], joint_low=center-q*sd[j],
                                  joint_high=center+q*sd[j]))
    dest.mkdir(parents=True, exist_ok=False)
    write(dest, "coverage.csv", coverage)
    write(dest, "paired.csv", summary)
    write(dest, "simultaneous.csv", intervals)
    save(dest/"proof.json", dict(design=DESIGN, issued=pin, verified=15, files={
        f.name:digest(f) for f in dest.glob("*.csv")}))
    print(len(summary), len(intervals))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cmd = cli.add_subparsers(required=True, dest="command")
    p = cmd.add_parser("predict")
    p.add_argument("menu", type=Path)
    p.add_argument("file", type=Path)
    q = cmd.add_parser("score")
    q.add_argument("file", type=Path)
    q.add_argument("pin")
    q.add_argument("summary", type=Path)
    q.add_argument("out", type=Path)
    q.add_argument("--root", type=Path, default=HERE.parent)
    a = cli.parse_args()
    if a.command == "predict":
        build(a.menu, a.file)
    else:
        run(a.file, a.pin, a.root, a.summary, a.out)
