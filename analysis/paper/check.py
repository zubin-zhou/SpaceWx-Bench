"""Recompute paper statistics from non-observational loss summaries."""
from pathlib import Path
from statistics import mean
import csv
import math
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
TABLES = HERE.parent / "primary" / "results"


def read(name, folder=DATA, **keys):
    with (folder / (name + ".csv")).open(encoding="utf-8-sig", newline="") as stream:
        return [row for row in csv.DictReader(stream)
                if all(row[key] == str(value) for key, value in keys.items())]


def one(*args, **kwargs):
    row, = read(*args, **kwargs)
    return row


def require(ok, label):
    if not ok:
        raise ValueError(label)


def same(x, y, label="score"):
    require(math.isclose(float(x), float(y), rel_tol=0, abs_tol=1e-8), (label, x, y))


def verify():
    panels = read("panels", TABLES)
    for row in read("seeddirections"):
        score = mean(map(float, row["seeds"].split("|")))
        same(score, row["loss"])
        matches = [r for r in panels if r["task"] == row["task"]
                   and (row["task"] != "D3" or r["panel"].startswith(row["panel"]))]
        panel, = matches
        same(score, panel[row["model"]])
    totals = []
    for row in read("comparisons", group="open"):
        task = row["task"]
        if task in ("D1", "D2", "D3"):
            pairs = read("seedpairs", group="open", task=task, span=0 if task == "D3" else 28)
            value = 0
            for i, z in enumerate(sorted(pairs, key=lambda r: float(r["p"]))):
                value = max(value, min(1, float(z["p"]) * (len(pairs) - i)))
                same(value, z["holm"])
            same(sum(float(z["holm"]) < .05 for z in pairs), row["sig"])
        totals.append(int(row["sig"]))
    require(totals == [38, 115, 30, 12, 3, 64, 2], totals)
    print("Tables 2, 10 | open contrasts", totals, sum(totals), "of 585")
    for task in ["D" + str(i) for i in range(1, 8)]:
        row = read("exploratory_leaders", TABLES, task=task)[0]
        primary = one("primary", TABLES, task=task)
        gap = float(primary[row["reference"]]) - float(primary[row["leader"]])
        same(gap, row["advantage"])
        print("Figure 3 |", task, row["leader"], primary[row["leader"]], "gap / MDE %.2f" %
              (gap / float(row["mde80_gain"])))
    events = read("kevents", src="Q")
    require(len({z["onset"] for z in events}) == len(events) == 104, "Storm calendar")
    covered = [{r["onset"] for r in events if int(r[i]) >= 12} for i in "BH"]
    require(list(map(len, covered)) == [29, 29] and len(set.intersection(*covered)) == 24, "LSTM events")
    score = read("kscores", src="Q", pct=5, seed="ensemble")
    hours = [sum(int(x["false"]) for x in score if x["arm"] == i) for i in "BH"]
    require(hours == [1089, 834], hours)
    print("Table 6 | attention LSTM 29 and 29 storms, 24 shared | false hours", hours)
    for row in read("kbounds"):
        for key, side in [("low", "min"), ("high", "max")]:
            limits = read("kendpoints", src=row["feed"], metric=row["metric"], runs=row["runs"], side=side)
            same(sum(int(x["H"]) - int(x["B"]) for x in limits), row[key])
    daily = read("solar_daily")
    require(len({x["day"] for x in daily}) == len(daily) == 1004, "Flux calendar")
    for win in ("base", "equal", "peak", "long"):
        vals = []
        for model in ("lgb", "ridge"):
            scores = [float(one("solar_scores", window=win, model=model, target=m, group="all")["mae"])
                      for m in ("level", "delta")]
            diff = mean(float(x[win + "_" + model + "_pick_gap"]) for x in daily)
            same(diff, scores[0] - scores[1])
            if model == "lgb":
                for y, m in zip(scores, ("level", "delta")):
                    same(y, mean(float(x[win + "_lgb_pick_" + m]) for x in daily))
            vals.extend(scores + [diff])
        print("Table 23 |", win, "tree then ridge (level, change, gap)", " ".join("%.3f" % x for x in vals))
    for key in ("dsummary", "tsummary"):
        for row in read(key, slice="full"):
            if row["individual"]:
                same(mean(map(float, row["individual"].split("|"))), row["rmse"])
    for year in ("2025", "2026"):
        for arm in "BH":
            cases = read("r1events", year=year, src="NCEI")
            same(sum(int(x[arm]) >= 12 for x in cases), one("r1stats", year=year, src="NCEI", arm=arm)["hits"])
    print("Appendix G | seed means, endpoints and historical hits verified")


def resample():
    """Aggregate per-seed squared errors before means over seeds and directions."""
    import numpy as np
    rows = read("solar_daily")
    days = np.array([r["day"] for r in rows], dtype="datetime64[D]")
    years = days.astype("datetime64[Y]")
    bins = years.astype(int)*400 + (days-years.astype("datetime64[D]")).astype(int)//28
    blocks, index = np.unique(bins, return_inverse=True)
    rng = np.random.default_rng(20261221)
    w = np.column_stack([rng.multinomial(n, np.ones(n)/n, size=20000)
                         for n in np.unique(blocks//400, return_counts=True)[1]])
    size = w @ np.bincount(index)
    for win in ("base", "equal", "peak", "long"):
        error = [float(r[win + "_lgb_pick_gap"]) for r in rows]
        values = (w @ np.bincount(index, weights=error)) / size
        ci = np.quantile(values, [.025, .975])
        result = one("solar_contrasts", model="lgb", selection="pick", group="all", comparison=win+"_gap")
        for k, value in zip(("low", "high"), ci):
            same(result[k], value)
        print("Table 23 | %s 95%% interval [%.3f, %.3f]" % (win, *ci))
    for task in ("D1", "D2", "D3"):
        span = 0 if task == "D3" else 28
        panels = read(task, span=span)
        fields = list(panels[0])[4:]
        models = dict.fromkeys(f.split("@")[0] for f in fields)
        for seed in [20261219 + 100 * int(task[-1]) + span]:
            rng = np.random.default_rng(seed)
            draws = []
            for part in sorted({x["panel"] for x in panels}):
                rows = [x for x in panels if x["panel"] == part]
                sums = np.array([[float(x[f]) for f in fields] for x in rows])
                n = np.array([int(x["n"]) for x in rows])
                if task == "D3":
                    sums /= n[:, None]
                    n = np.ones(len(n))
                groups = np.array([int(x["stratum"]) for x in rows])
                weights = np.ones((20001, len(rows)))
                for group in np.unique(groups):
                    ix = np.flatnonzero(groups == group)
                    weights[1:, ix] = rng.multinomial(len(ix), np.full(len(ix), 1 / len(ix)), size=20000)
                draws.append(np.sqrt(weights @ sums / (weights @ n)[:, None]))
            x = np.mean(draws, axis=0)
            loss = {m: x[:, [f.startswith(m + "@") for f in fields]].mean(1) for m in models}
            primary = one("primary", TABLES, task=task)
            for model in loss:
                same(loss[model][0], primary[model], model)
            if seed == 20261519:
                q = loss["mlp"] - loss["DLinear"]
                z = q[1:] - q[1:].mean()
                low, high = np.quantile(z, [.025, .975])
                values = np.sort(z)
                shifts = np.nextafter(high - values[::-1], np.inf)
                rejected = (np.searchsorted(values, low-shifts, side="left") + len(z)
                            - np.searchsorted(values, high-shifts, side="right"))
                mde = shifts[np.flatnonzero((shifts >= 0) & (rejected >= .8*len(z)))[0]]
                same(mde, read("exploratory_leaders", TABLES, task=task)[0]["mde80_gain"])
                print("D3 leader gap %.6f, detectable gap %.6f" % (q[0], mde))
            pairs = read("seedpairs", group="open", task=task, span=span)
            same(len(pairs), len(models)*(len(models)-1)//2)
            for row in pairs:
                delta = loss[row["other"]] - loss[row["better"]]
                z = delta[1:] - delta[1:].mean()
                same(delta[0], row["margin"])
                prob = min(1, 2*(1+min((z <= delta[0]).sum(), (z >= delta[0]).sum()))/20001)
                same(prob, row["p"], (task, row["better"], row["other"]))
            print(task, "recomputed", len(pairs), "paired tests from block losses")


if __name__ == "__main__":
    verify()
    if "--resample" in sys.argv:
        resample()
