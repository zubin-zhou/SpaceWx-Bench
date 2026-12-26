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
    print("Table 23 | initial 87 entries, open contrasts", totals, sum(totals), "of 585")
    for task in ["D" + str(i) for i in range(1, 8)]:
        row = read("exploratory_leaders", TABLES, task=task)[0]
        primary = one("primary", TABLES, task=task)
        gap = float(primary[row["reference"]]) - float(primary[row["leader"]])
        same(gap, row["advantage"])
        print("Figure 3 | fixed |", task, row["leader"], primary[row["leader"]], "gap / MDE %.2f" %
              (gap / float(row["mde80_gain"])))
    events = read("kevents", src="Q")
    require(len({z["onset"] for z in events}) == len(events) == 104, "Storm calendar")
    covered = [{r["onset"] for r in events if int(r[i]) >= 12} for i in "BH"]
    require(list(map(len, covered)) == [29, 26] and len(set.intersection(*covered)) == 21, "LSTM events")
    score = read("kscores", src="Q", pct=5, seed="ensemble")
    hours = [sum(int(x["false"]) for x in score if x["arm"] == i) for i in "BH"]
    require(hours == [1074, 738], hours)
    print("Table 7 | attention LSTM 29 and 26 storms, 21 shared | false hours", hours)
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
        print("Table 21 |", win, "tree then ridge (level, change, gap)", " ".join("%.3f" % x for x in vals))
    for key in ("dsummary", "tsummary"):
        for row in read(key, slice="full"):
            if row["individual"]:
                same(mean(map(float, row["individual"].split("|"))), row["rmse"])
    for year in ("2025", "2026"):
        for arm in "BH":
            cases = read("r1events", year=year, src="NCEI")
            same(sum(int(x[arm]) >= 12 for x in cases), one("r1stats", year=year, src="NCEI", arm=arm)["hits"])
    print("Appendix G | seed means, endpoints and historical hits verified")


def grouped_intervals():
    """Table 6C. Use the same daily draws as the unmerged storm analysis."""
    from datetime import datetime, timedelta
    import numpy as np

    directory = HERE.parent / "decisions"
    episodes = read("coverage/episodes", directory)
    models = ("bulletin", "history")
    storms = {(x["onset"], x["model"]): x for x in read("storms", directory)}
    counts = {}
    previous_end = None
    for episode in episodes:
        t = episode["onset"]
        onset = datetime.fromisoformat(t)
        if previous_end is None or onset - previous_end >= timedelta(hours=24):
            first = t
            counts[first] = np.zeros(2, dtype=int)
        require(episode["group_start"] == first, "Incorrect group boundary")
        offset = (onset - datetime.fromisoformat(first)).total_seconds() / 3600
        for j, model in enumerate(models):
            notice = int(storms[t, model]["notice_h"]) - offset
            counts[first][j] = max(counts[first][j], notice)
        previous_end = onset + timedelta(hours=3 * int(storms[t, models[0]]["length_bins"]))

    for row in episodes:
        expected = [int(row["group_b"]), int(row["group_h"])]
        observed = counts[row["group_start"]]
        np.testing.assert_array_equal(np.where(observed >= 12, observed, 0), expected)
    hits = np.array(list(counts.values())) >= 12
    require(len(counts) == 59 and hits.sum(0).tolist() == [22, 24], "Group totals")
    by_day = {}
    for first, (b, h) in counts.items():
        date = first[:10]
        by_day[date] = by_day.get(date, 0) + int(h >= 12) - int(b >= 12)
    samples = np.zeros(3000, dtype=int)
    for year in (2025, 2026):
        days = [r["date"] for r in read("daily", directory, model="bulletin")
                if r["date"].startswith(str(year))]
        delta = np.array([by_day.get(d, 0) for d in days])
        n = len(days)
        starts = np.random.default_rng(20261219 + year).integers(n, size=(3000, (n+26)//27))
        indices = ((starts[:, :, None] + np.arange(27)) % n).reshape(3000, -1)[:, :n]
        samples += delta[indices].sum(1)
    interval = np.quantile(samples, [.025, .975]).tolist()
    require(interval == [-3.0, 8.0], "Group interval")
    print("Table 6C | 24 h quiet gap | 59 groups | 22 -> 24 | paired 95% interval", interval)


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
        print("Table 21 | %s 95%% interval [%.3f, %.3f]" % (win, *ci))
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
    import sys
    if "--annual" not in sys.argv:
        sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
        import wxbench
        sys.exit(wxbench.main(["paper", *sys.argv[1:]]))
    sys.argv.remove("--annual")
    print("Annual-update sensitivity analysis")
    verify()
    if "--resample" in sys.argv:
        resample()
        grouped_intervals()
