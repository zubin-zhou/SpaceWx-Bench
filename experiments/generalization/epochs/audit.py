"""Reconstruct the rolling study without importing its model, joining or scoring code.

Inputs are pinned annual files, the released predictions and the aggregate tables.
The checker verifies data membership and arithmetic. It does not fit a model.
"""

import argparse
import json
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
ORIGIN = datetime(1970, 1, 1)
H = timedelta(hours=1)
PERIODS = {
    "early": (1963, 1975, 1984),
    "historical": (1985, 1997, 2009),
    "recent": (2011, 2023, 2025),
}
SCORES = 0


def need(ok, why):
    if not ok:
        raise ValueError(why)


def tab(p):
    return pd.read_csv(p, float_precision="round_trip")


def number(a, b):
    global SCORES
    need(np.isclose(float(a), float(b), rtol=2.0e-9, atol=2.0e-10), f"Expected {a}, found {b}")
    SCORES += 1


def hour(y, m=1, d=1):
    return (datetime(y, m, d) - ORIGIN) // H


def iso(t):
    return (ORIGIN + int(t) * H).isoformat() + "Z"


def digest(x, kind="<f8"):
    return sha256(np.asarray(x, dtype=kind).tobytes()).hexdigest()


def histories(x, t):
    # Extract lags separately by column. Never use a matrix indexed past issue - 2.
    sha = sha256()
    count = []
    for start in range(0, len(t), 4096):
        ix = t[start : start + 4096, None] - np.arange(2, 26)
        need(ix.min() >= 0 and ix.max() < len(x), "Lag support")
        z = np.column_stack([col[ix] for col in x.T])
        count.extend(np.isnan(z).sum(1))
        sha.update(z.astype("<f8", copy=False).tobytes())
    return sha.hexdigest(), np.array(count)


def raw(source, manifest, first, last):
    rows = []
    for year in range(first, last + 1):
        file = source / f"omni2_{year}.dat"
        buf = file.read_bytes()
        need(sha256(buf).hexdigest() == manifest[str(year)]["sha256"], "Raw bytes " + file.name)
        lines = buf.splitlines()
        need(len(lines) == hour(year + 1) - hour(year), "Annual size")
        for i, line in enumerate(lines):
            d = line.split()
            need((int(d[0]), int(d[1]), int(d[2])) == (year, 1 + i // 24, i % 24), "Hour")
            rows.append([float(d[j]) for j in [40, 24, 23, 16, 8, 38]])
    mat = np.asarray(rows)
    x = mat[:, :5].copy()
    x[x == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
    need(np.isfinite(x[:, 0]).all(), "Missing Dst")
    kp = np.full(len(x), np.nan)
    for k in range(28):
        kp[mat[:, 5] == round(k * 10 / 3)] = k / 3
    need(np.isfinite(kp).all() and np.all(kp == np.repeat(kp[::3], 3)), "Kp bins")
    hits = np.flatnonzero(x[:, 0] <= -50)
    entry = hits[(np.diff(hits, prepend=-24) > 24) & (hits >= 24)]
    return x, kp, entry


def labels(task, k, t, dst, kp, entry):
    if task == "Dst":
        return dst[t + k]
    if task == "Kp":
        return kp[t + k]
    return np.searchsorted(entry, t + k) - np.searchsorted(entry, t + k - 24)


def ap(y, p):
    if not np.any(y):
        return np.nan
    order = np.argsort(-p)
    ends = np.r_[np.flatnonzero(np.diff(p[order])), len(order) - 1]
    ntp = y[order].cumsum()[ends]
    return np.dot(np.diff(ntp, prepend=0), ntp / (1 + ends)) / ntp[-1]


def metric(row, y, p, prob):
    mask = np.isfinite(p)
    number(mask.sum(), row.n)
    if not mask.any():
        return
    y, p = y[mask], p[mask]
    diff = p - y
    if prob:
        need(np.all((0 <= p) & (p <= 1)), "Probability domain")
        number(np.dot(diff, diff) / len(p), row.brier)
        number(y.sum(), row.positive)
        number(y.mean(), row.base_rate)
        number(p.mean(), row.mean_probability)
        q = p.clip(1.0e-6, 1 - 1.0e-6)
        number(-np.log(np.where(y == 1, q, 1 - q)).mean(), row.log_loss)
        if y.sum():
            number(ap(y, p), row.average_precision)
    else:
        number(np.linalg.norm(diff) / np.sqrt(len(p)), row.rmse)
        number(np.linalg.norm(diff, ord=1) / len(p), row.mae)


def check_folds(receipts, era, files, data):
    first, start, end = PERIODS[era]
    origin = hour(first)
    finish = hour(end + 1)
    x, kp, ent = data
    for year in range(start, end + 1):
        limit = hour(year - 1, 12, 5)
        for task, after in [("Dst", 2), ("Kp", 4), ("entry", 1)]:
            for k in [24, 48, 72]:
                row = receipts.pop((era, year, task, k))
                train = np.arange(hour(year - 11), limit, 1 if task == "Dst" else 3, dtype=np.int64)
                train = train[train + k + after < limit]
                issued = np.arange(hour(year), hour(year + 1), 3, dtype=np.int64)
                issued = issued[issued + k + after - 1 <= finish]
                need(
                    train[-1] + k + after < limit
                    and limit < issued[0]
                    and row["last_available"] == iso(train[-1] + k + after)
                    and row["cutoff"] == iso(limit)
                    and row["first_issue"] == iso(issued[0])
                    and row["last_issue"] == iso(issued[-1]),
                    "Temporal guard",
                )
                stamp, missing = histories(x, train - origin)
                z, count = histories(x, issued - origin)
                y = labels(task, k, train - origin, x[:, 0], kp, ent)
                need(
                    row["x"] == stamp and row["z"] == z and row["y"] == digest(y),
                    "Lag or label digest",
                )
                need(
                    row["times"] == digest(train, "<i8")
                    and row["complete_times"] == digest(train[missing == 0], "<i8"),
                    "Fitting support",
                )
                f = files[(year, task, k)]
                need(
                    len(f) == len(issued) == row["valid"]
                    and row["n"] == len(train)
                    and row["complete"] == (missing == 0).sum(),
                    "Support size",
                )
                due = issued + k - (24 if task == "entry" else 0)
                need(
                    f.i.tolist() == issued.tolist() and f.u.tolist() == due.tolist(),
                    "Prediction keys",
                )
                need(
                    np.array_equal(count, f.missing)
                    and np.array_equal(count > 0, f.strict.isna())
                    and np.array_equal(f.strict[count == 0], f.native[count == 0]),
                    "Readiness",
                )
                need(
                    np.allclose(f.climate, y.mean(), rtol=0, atol=1.0e-12),
                    "Climatology trained on other dates",
                )


def intervals(time, y, methods, rows, prob):
    names = list(methods)
    vv = np.stack([(methods[n] - y) ** 2 for n in names], axis=1)
    loss = np.column_stack([vv, np.ones(len(y))])
    scale = lambda v: v if prob else np.sqrt(v)
    years = time.year.to_numpy()
    draws = {}
    for group in ("block", "year"):
        rng = np.random.default_rng(140727)
        if group == "block":
            labels = (time.dayofyear.to_numpy() - 1) // 28
            total = 0
            for yr in np.unique(years):
                select = years == yr
                mat = np.stack(
                    [loss[select & (labels == k)].sum(axis=0) for k in np.unique(labels[select])]
                )
                w = rng.multinomial(len(mat), np.full(len(mat), 1 / len(mat)), 10000)
                total = total + w @ mat
        else:
            mat = np.stack([loss[years == yr].sum(axis=0) for yr in np.unique(years)])
            without = loss.sum(axis=0) - mat
            draws["delete"] = scale(without[:, :-1] / without[:, [-1]])
            total = rng.multinomial(len(mat), np.full(len(mat), 1 / len(mat)), 10000) @ mat
        draws[group] = scale(total[:, :-1] / total[:, [-1]])
    point = scale(vv.mean(axis=0))
    for r in rows.itertuples():
        a, b = names.index(r.a), names.index(r.b)
        number(point[a], r.a_score)
        number(point[b], r.b_score)
        number(point[a] - point[b], r.delta)
        number((methods[r.a] != methods[r.b]).sum(), r.changed)
        for key, matrix in draws.items():
            dif = np.sort(matrix[:, a] - matrix[:, b])
            lo, hi = (dif[0], dif[-1]) if key == "delete" else np.percentile(dif, [2.5, 97.5])
            number(lo, getattr(r, key + "_lo"))
            number(hi, getattr(r, key + "_hi"))


def check_task(g, task, tables, data, first):
    x, kp, ent = data
    prob = task == "entry"
    main = tables["horizons"]
    target = {}
    for k in (24, 48, 72):
        f = g[g.lead == k].set_index("u")
        need(f.index.is_unique and f.index.is_monotonic_increasing, "Duplicate targets")
        target[k] = f
        y = labels(task, k, f.i.to_numpy() - first, x[:, 0], kp, ent)
        for row in main[main.lead == k].itertuples():
            number(len(f), row.scheduled)
            metric(row, y, f[row.method].to_numpy(), prob)
            if prob:
                number(
                    ((ent >= f.index[0] - first) & (ent < f.index[-1] - first + 24)).sum(),
                    row.unique_entries,
                )
        if prob:
            cal = tables["calibration"]
            for row in cal[cal.lead == k].itertuples():
                p = f[row.method].to_numpy()
                use = (p >= row.lo) & ((p < row.hi) | ((row.hi == 1) & (p == 1)))
                number(use.sum(), row.n)
                if use.any():
                    number(p[use].mean(), row.mean)
                    number(y[use].mean(), row.frequency)

    common = sorted(set.intersection(*(set(q.index) for q in target.values())))
    f = target[24].loc[common]
    y = labels(task, 24, f.i.to_numpy() - first, x[:, 0], kp, ent)
    stamp = pd.to_datetime(f.i.to_numpy(), unit="h", utc=True)
    values = np.array([target[k].loc[common].strict.to_numpy() for k in (24, 48, 72)])
    use = np.where(np.isfinite(values), [[24], [48], [72]], 99).min(axis=0)
    carried = np.select([use == k for k in (24, 48, 72)], values, default=np.nan)
    (row,) = tables["coverage"].itertuples()
    for a, b in [
        (len(y), row.aligned),
        ((use != 24).sum(), row.absent),
        ((use == 48).sum(), row.from48),
        ((use == 72).sum(), row.from72),
        ((use == 99).sum(), row.unresolved),
    ]:
        number(a, b)
    if prob:
        number(y.sum(), row.positives)
        number(y[np.isin(use, [48, 72])].sum(), row.changed_positive)
    models = {c: f[c].to_numpy() for c in ["native", "inclusive", "linear", "climate"]}
    if task == "Dst":
        models["persistence"] = x[f.i.to_numpy() - first - 2, 0]
    for key, val in list(models.items()):
        models["now_" + key] = np.where(use == 24, values[0], val)
        models["reuse_" + key] = np.where(use == 99, val, carried)
    for r in tables["annual"].itertuples():
        mask = stamp.year == r.year
        metric(r, y[mask], models[r.method][mask], prob)
    intervals(stamp, y, models, tables["contrasts"], prob)
    return len(y)


def run(args):
    history = args.design
    primary = history / "lock.json"
    alternate = history / "decision" / "lock.json"
    for path, value in [
        (primary, "df07e9446e62fad61617004a2942e798a4b71003700963a4b3ab7698389e7d73"),
        (alternate, "91a8d9b1e9e1a01b1c99a5d6360b12c4455e638d38d26ef651a945762a8933b4"),
    ]:
        need(sha256(path.read_bytes()).hexdigest() == value, "Source manifest")
    tablen = {"horizons": 135, "annual": 1014, "coverage": 9, "contrasts": 84, "calibration": 405}
    dataframes = {key: tab(args.tables / (key + ".csv")) for key in tablen}
    for key, n in tablen.items():
        need(len(dataframes[key]) == n, "Rows in " + key)
    manifest = json.loads((args.out / "forecast.json").read_bytes())
    need(manifest["protocol"] == sha256((HERE / "protocol.md").read_bytes()).hexdigest(), "Design")
    receipts = {(r["era"], r["year"], r["task"], r["lead"]): r for r in manifest["folds"]}
    need(len(receipts) == len(manifest["folds"]) == 234, "Receipts")
    count, aligned = 0, 0
    for (era, (first, a, end)), folder in zip(
        PERIODS.items(), [args.cache, args.history, args.recent]
    ):
        meta = json.loads((alternate if era == "early" else primary).read_bytes())
        seq = raw(folder, meta["years"], first, end)
        file = args.out / (era + ".csv")
        need(sha256(file.read_bytes()).hexdigest() == manifest["files"][era], "Forecast identity")
        g = tab(file)
        need(
            g.era.eq(era).all()
            and np.isfinite(g[["linear", "native", "inclusive", "climate"]].to_numpy()).all(),
            "Invalid forecast",
        )
        for col, key in [("i", "issue_utc"), ("u", "target_utc")]:
            times = pd.to_datetime(g[key], utc=True)
            need(not (times.dt.minute.any() or times.dt.second.any()), "Grid resolution")
            g[col] = times.array.as_unit("s").asi8 // 3600
        files = dict(tuple(g.groupby([pd.to_datetime(g.issue_utc).dt.year, "task", "lead"])))
        need(len(files) == (end - a + 1) * 9, "Fold set")
        check_folds(receipts, era, files, seq)
        for task in ["Dst", "Kp", "entry"]:
            tables = {k: x[(x.era == era) & (x.task == task)] for k, x in dataframes.items()}
            aligned += check_task(g[g.task == task], task, tables, seq, hour(first))
        count += len(g)
    need(not receipts, "Unused receipts")
    result = dict(
        status="passed",
        folds=234,
        years=62,
        forecasts=count,
        aligned=aligned,
        numeric_checks=SCORES,
        rows=tablen,
        scope="Independent UTC, lags, training targets and scores, all rolling policy intervals. No refitting.",
    )
    content = json.dumps(result, indent=2) + "\n"
    if args.report:
        with args.report.open("x", encoding="utf8", newline="") as stream:
            stream.write(content)
    print(content, end="")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ["cache", "history", "recent", "out", "tables"]:
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--design", type=Path, default=HERE.parent / "dst-history")
    p.add_argument("--report", type=Path)
    with threadpool_limits(limits=1):
        run(p.parse_args())
