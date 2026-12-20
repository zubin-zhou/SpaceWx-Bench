"""Shift every measurement window while preserving call times and bulletin versions."""
import csv
import hashlib
import json
from types import SimpleNamespace as Obj
import warnings

import numpy as np
import sklearn
from sklearn.ensemble import HistGradientBoostingClassifier
from build import inputs, logistic, log_odds, ridge, ROOT
from wx_metrics import require


def annual(source, c, measurements, index, references):
    # The upstream models retain their original training. Only their feeds change.
    require((np.__version__, sklearn.__version__) == ("2.2.6", "1.7.2"), "Use the reference environment")
    files = ROOT / "analysis/history/data"
    with (files / "input_manifest.csv").open(encoding="utf-8") as f:
        manifest = {r["file"]: r["sha"] for r in csv.DictReader(f)}
    params = json.loads((files / "annual_model.json").read_bytes())
    parts = []
    for y in range(2011, 2026):
        path = source / f"omni2_{y}.dat"
        require(hashlib.sha256(path.read_bytes()).hexdigest() == manifest[path.name], "OMNI2 edition")
        a = np.loadtxt(path, usecols=(40, 24, 23, 16, 8, 38))
        x = a[:, :5]
        x[x == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
        parts.append(a)
    data = np.vstack(parts)
    origin = np.datetime64("2011-01-01T00", "h")

    def offset(d):
        return int((np.datetime64(d, "h") - origin).astype(int))

    prob = {lag: np.full(len(index), np.nan) for lag in (2, 3, 4, 6)}
    for year in range(2023, 2027):
        end = offset(f"{year-1}-12-05")
        for lead in (24, 48):
            issue = np.arange(offset(f"{year-11}-01-01"), end - lead - 4, 3)
            use = (c.issue.astype("U4") == str(year)) & (c.h == lead)
            require(issue[-1] + lead + 4 < end < offset(min(c.issue[use])[:13]), "Annual clock")
            idx = issue[:, None] - np.arange(2, 26)
            train = data[idx, :5].transpose(0, 2, 1).copy().reshape(len(issue), 120)
            ok = np.isfinite(train).all(1)
            y = data[issue[ok] + lead, 5]
            require(np.all((y >= 0) & (y <= 90)), "Annual label")
            model = HistGradientBoostingClassifier(**params).fit(train[ok], (y >= 50).astype(int))
            for lag in prob:
                ix = index[use, None] - np.arange(lag, lag + 24)
                require(ix.min() >= 0 and ix.max() < len(measurements), "Incomplete archive")
                batch = measurements[ix].transpose(0, 2, 1).copy().reshape(use.sum(), 120)
                prob[lag][use] = model.predict_proba(batch)[:, 1]
            print("annual", year, lead, int(ok.sum()), int(use.sum()), flush=True)
    require(all(np.all(np.isfinite(x)) for x in prob.values()), "Unfilled forecast")
    for lag, expected in references.items():
        np.testing.assert_allclose(prob[lag], expected, rtol=0, atol=1e-12)
    return prob


def history(measurements, index, lag):
    # An hour denotes its start. Shift the entire 24-hour record back in time.
    slots = index[:, None] - np.arange(lag + 23, lag - 1, -1)
    require(slots.min() >= 0 and slots.max() < len(measurements), "Observation clock")
    x = measurements[slots]
    bs = np.maximum(-x[:, :, 3], 0)
    speed, density = x[:, :, 1], x[:, :, 2]
    channels = np.dstack([x, bs, bs * speed / 1000, density * (speed / 400) ** 2])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        return np.column_stack([
            channels[:, -1], np.nanmean(channels[:, -6:], 1), np.nanmean(channels, 1),
            np.nanmin(channels, 1), np.nanmax(channels, 1), np.isnan(channels).mean(1)
        ])


def lagged(study, source, panels, z):
    c, proxy, original = inputs(study)
    with np.load(study / "hourly.npz") as f:
        index = (c.issue.astype("U13").astype("datetime64[h]") - f["t0"]).astype(int)
        raw = f["Q"]
        probs = annual(source, c, raw, index, {2: proxy, 3: f["nQ1"]})
    features = {l: np.c_[c.b, c.h, history(raw, index, l)] for l in (2, 4, 6)}
    np.testing.assert_array_equal(features[2][:, 2:], original)
    tr, va = c.code == 0, c.code == 1
    require((tr.sum(), va.sum()) == (5816, 5312), "D7 calendar")
    for p in panels:
        require(np.array_equal(c.target[p.ix], np.tile(p.t, 2)), "Target pairing")
        require(np.array_equal(c.h[p.ix], np.repeat([24, 48], len(p.t))), "Lead order")
        require(np.array_equal(np.isnan(c.b[p.ix]), p.loc[:, 0] < 0), "Bulletin availability")

    def fit(lag):
        a = features[lag]
        train = Obj(x=a[tr], mask=np.isfinite(a[tr]), y=c.train, weight=np.full(tr.sum(), 1 / tr.sum()))
        grid = (0.001, 0.1, 1.0)
        fits = [ridge(train, k, True) for k in grid]
        losses = [np.mean((fn(Obj(x=a[va])) - c.valid) ** 2) for fn in fits]
        best = int(np.argmin(losses))
        print("History training lag", lag, "alpha", grid[best], "validation", list(map(float, losses)))
        return fits[best]

    fitted = {l: fit(l) for l in features}

    def predict(lag, training_lag):
        forecast = fitted[training_lag](Obj(x=features[lag]))
        fallback = np.empty(len(index))
        for lead in (24, 48):
            use = c.h == lead
            pick = tr & use & (c.target >= "2023-01-03")
            require(pick.sum() == 2904, "Fallback training calendar")
            x = log_odds(probs[training_lag][pick])[:, None]
            query = log_odds(probs[lag][use])[:, None]
            fallback[use] = logistic(x, c.train[pick[tr]], query)[0]
        runs = {"Bulletin": [], "History": []}
        for p in panels:
            i, loc = p.ix, p.loc[:, 0]
            ok = loc >= 0
            if lag == 2:
                np.testing.assert_allclose(fallback[i], z["fallback"][i], rtol=0, atol=1e-12)
                np.testing.assert_allclose(forecast[i[ok]], z["History"][loc[ok]], rtol=0, atol=1e-12)
            for k in runs:
                v = fallback[i].copy()
                v[ok] = forecast[i[ok]] if k == "History" else z[k][loc[ok]]
                runs[k].append(v.reshape(2, -1))
        return runs

    origin = predict(2, 2)
    for model in origin:
        for p, test in zip(panels, origin[model]):
            track = np.where(p.loc[:, 0] >= 0, z[model][p.loc[:, 0]], z["fallback"][p.ix])
            np.testing.assert_array_equal(track, test.flatten())
    print("Annual 2h and 3h controls and both 2h services reproduced", flush=True)
    for lag in (4, 6):
        for kind, base in (("fixed", 2), ("adapted", lag)):
            yield lag, kind, predict(lag, base)
