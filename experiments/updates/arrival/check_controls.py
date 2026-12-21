"""Compare every radio prediction with an independent dated-report reconstruction."""
import argparse
from datetime import date, timedelta
from pathlib import Path
from fractions import Fraction
import hashlib
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from audit import ok, load
import numpy as np


def run(root, forecasts, out, receipt):
    a = root/"radio"/"data"
    history = {date.fromisoformat(s["date"]):int(s["flux"]) for s in load(a/"report.csv")
               if s["status"] == "ready" and s["release"] <= s["date"]+"T23:00:00Z"}
    first = date(2022, 12, 29)
    archive = load(a/"values.csv")
    claims = {s["doc"]:date.fromisoformat(s["date"]) for s in load(a/"report.csv")
              if s["status"] == "ready" and s["release"] <= s["date"]+"T23:00:00Z"}
    direct = {(claims[s["doc"]], date.fromisoformat(s["date"])):int(s["flux"])
              for s in archive if s["doc"] in claims and int(s["flux"] or 0)}
    anchors = {o for (o, d) in direct if o >= first and date(2023, 1, 1) <= d <= date(2026, 9, 30)}
    records = {}
    for row in json.loads(forecasts.read_bytes())["rows"]:
        d = date.fromisoformat(row["target"])
        h = row["lead"]
        o = d-timedelta(hours=h+3)
        if (o, d) not in direct:
            ok(row["issued"] == 0, "Missing")
            continue
        x, f = history[o], direct[o, d]
        pool = {t:v for t,v in history.items() if t in anchors and t <= o}
        def mean(n):
            z = [v for t,v in pool.items() if (o-t).days < n]
            return sum(z)/len(z)
        r = pool.get(d-timedelta(days=27), x)
        q = pool.get(o-(d-o), x)
        ref = dict(candidate=(x+f)*.5, obs=x, forecast=f, mean7=mean(7), mean27=mean(27),
                   half7=(x+mean(7))*.5, half27=(x+mean(27))*.5, rotate=r, half_rotate=(x+r)*.5,
                   trend=1.5*x-.5*q)
        ok(all(abs(float(Fraction(row[k]))-v) < 1e-10 for k,v in ref.items()), (o, d))
        records[d, h] = ref
    obs = {date.fromisoformat(s["date"]):int(s["flux"]) for s in load(a/"daily.csv") if s["primary"]=="1"}
    names = tuple(x for x in ref if x != "candidate")
    dates = [date(2023,1,1)+timedelta(days=i) for i in range(1369)]
    def gap(d, h, key):
        pred = records.get((d,h))
        return abs(obs[d]-pred["candidate"])-abs(obs[d]-pred[key]) if pred else 0
    vals = np.array([[gap(d,h,k) for h in (21,45,69) for k in names] for d in dates])
    for s in load(out/"paired.csv"):
        p = s["period"]
        mask = [str(d.year)==p or (p=="2023-25" and d.year<2026) for d in dates]
        j = (int(s["lead"])//24)*9 + names.index(s["control"])
        ok(abs(float(s["delta_scheduled"])-vals[mask,j].mean())<1e-9, "Mean")
    for span in (28, 56):
        rng = np.random.default_rng(141462)
        draws = []
        for years in ((2023,2024,2025), (2026,)):
            sample = np.zeros((10000, 28))
            for year in years:
                z = vals[[d.year == year for d in dates]]
                idx = np.arange(0, len(z), span)
                v = np.add.reduceat(np.column_stack((z, np.ones(len(z)))), idx, axis=0)
                draws_y = rng.integers(len(v), size=(len(v), 10000))
                weights = np.column_stack([(draws_y == k).sum(axis=0) for k in range(len(v))])
                sample += weights@v
            draws.append(sample[:, :27]/sample[:, -1:])
        total = np.hstack(draws)
        point = np.r_[vals[:1096].mean(0), vals[1096:].mean(0)]
        width = total.std(0, ddof=1)
        t = np.percentile((np.abs(total-point)/width).max(axis=1), 95)
        for j, row in enumerate(s for s in load(out/"simultaneous.csv") if s["span"]==str(span)):
            for field, x in zip(("joint_low", "joint_high", "low", "high"),
                              [point[j]-t*width[j], point[j]+t*width[j],
                               *np.percentile(total[:,j], [2.5,97.5])]):
                ok(abs(x-float(row[field]))<1e-9, field)
    results = dict(issued=len(records), paired=135, endpoints=432,
                   target_rows=len(dates), plan=hashlib.sha256(forecasts.read_bytes()).hexdigest())
    with receipt.open("x", encoding="ascii", newline="\n") as f:
        f.write(json.dumps(results, sort_keys=True, indent=2)+"\n")
    print(results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("file", "out", "receipt"):
        p.add_argument(k, type=Path)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    a = p.parse_args()
    run(a.root, a.file, a.out, a.receipt)
