"""Score previously sealed feed choices. Test labels enter only in this step."""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timezone
import math
from pathlib import Path
from zipfile import ZipFile
import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from hours import (
    FEEDS,
    TEST,
    N,
    LAGS,
    ZIPS,
    MINUTES,
    START,
    dates,
    indices,
    stamp,
    keys,
    need,
    design,
    write,
    digest,
)
from forecast import SETS, SINGLE
from routes import align, policies, strict, check

PAIRINGS = (("M45", "O"), ("M1", "O"), ("PM", "PO"))
TRAILS = {
    "values_first": ["M45", "MM", "MO", "OO", "O"],
    "fit_first": ["M45", "MM", "OM", "OO", "O"],
}
HOURS = 27 * 24


def observations(magnet, caches):
    path = magnet / "private.zip"
    need(digest(path) == ZIPS["private"], "MagNet test bundle")
    with ZipFile(path) as f, f.open("private/dst_labels.csv") as fp:
        t = pd.read_csv(fp)
    need(set(t.period) == set(TEST), "Test panels")
    expected = design()
    need(expected["feature_columns"][0] == 40 and expected["fill_codes"][0] == 99999, "Dst column")
    out = {}
    for p in TEST:
        q = t[t.period == p]
        ix = keys(q.timedelta, 3600)
        need(len(np.unique(ix)) == len(ix) and (ix < N[p]).all(), "Label indices")
        y = np.full(N[p], np.nan)
        y[ix] = q.dst.to_numpy(dtype=float)
        need(not np.isinf(y).any() and np.nanmax(np.abs(y)) < 9999, "Unknown test label code")
        parts = []
        for year in range(START[p].year, dates(p, N[p] - 1).year + 1):
            name = f"omni2_{year}.dat"
            file = next((d / name for d in caches if (d / name).is_file()), None)
            need(
                file and digest(file) == expected["years"][str(year)]["sha256"], "OMNI Dst version"
            )
            v = np.loadtxt(file, usecols=[40])
            day = datetime(year, 1, 1, tzinfo=timezone.utc)
            lo = max(0, int((START[p] - day).total_seconds()) // 3600)
            hi = min(len(v), int((dates(p, N[p]) - day).total_seconds()) // 3600)
            parts.append(v[lo:hi])
        z = np.concatenate(parts)
        need(z.shape == y.shape, "OMNI Dst length")
        z[z == 99999] = np.nan
        out[p] = {"MagNet": y, "OMNI2": z}
    return out


def field(x):
    if x is None:
        return ""
    if isinstance(x, (np.integer, int)):
        return int(x)
    if isinstance(x, (float, np.floating)):
        need(math.isfinite(x), "Non-finite output")
        return "0" if abs(x) < 5.0e-13 else format(float(x), ".12g")
    return x


def save(path, rows):
    header = list(rows[0])
    with path.open("x", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(header)
        for r in rows:
            need(list(r) == header, "Table schema")
            w.writerow([field(x) for x in r.values()])


def rmse(x, y):
    use = np.isfinite(x) & np.isfinite(y)
    return float(np.sqrt(np.mean((x[use] - y[use]) ** 2))) if use.any() else None


def count(x):
    return int(np.count_nonzero(x))


def match(a, b):
    need(a.shape == b.shape and a.dtype == b.dtype == bool, "Overlap inputs")
    either = count(a | b)
    return dict(
        n=len(a),
        a=count(a),
        b=count(b),
        both=count(a & b),
        only_a=count(a & ~b),
        only_b=count(~a & b),
        neither=count(~a & ~b),
        either=either,
        jaccard=count(a & b) / either if either else None,
    )


def cross(p, raw, rows):
    ready = {k: np.isfinite(raw[k]).all(axis=1) for k in FEEDS}
    for s in MINUTES:
        pair = dict(segment=p, feed_a=s, feed_b="O")
        rows.append(
            dict(**pair, lead=0, set="hour", **match(ready[s], ready["O"]), different_older=None)
        )
        for h in (24, 48, 72):
            ix = indices(p, 72) + (72 - h)

            def source(name):
                v = np.zeros(len(ix), np.int8)
                for k in LAGS:
                    if k < h:
                        continue
                    gate = strict(raw[name], ix - (k - h))
                    v[(v == 0) & gate] = k
                return v

            a, b = source(s), source("O")
            for name, f in [
                ("issued", lambda x: x == h),
                ("missed", lambda x: x != h),
                ("recoverable", lambda x: x > h),
                ("no_direct_or_earlier", lambda x: x == 0),
            ]:
                diff = count((a > h) & (b > h) & (a != b)) if name == "recoverable" else None
                rows.append(
                    dict(**pair, lead=h, set=name, **match(f(a), f(b)), different_older=diff)
                )


def census(raw, frames, ys, tables):
    for p in N:
        if p in TEST:
            cross(p, raw[p], tables["overlap"])
        for h in LAGS:
            ix = indices(p, h)
            v = raw[p]
            gates = {s: strict(x, ix) for s, x in v.items()}
            base = dict(segment=p, lead=h)
            for s in FEEDS:
                good = np.isfinite(v[s]).all(axis=1)
                admitted = gates[s]
                y = ys[p]["MagNet"][ix + h] if p in TEST else np.zeros(len(ix))
                valid = np.isfinite(y)
                tables["eligibility"].append(
                    dict(
                        **base,
                        feed=s,
                        hours=N[p],
                        usable=count(good),
                        issues=len(ix),
                        complete=count(admitted),
                        measured=count(valid),
                        joint=count(valid & admitted),
                        fitted=int(s in SINGLE),
                        both_M45_O=count(gates["M45"] & gates["O"]),
                    )
                )
            if p not in TEST:
                continue
            f = frames[p, h]
            for label, values in ys[p].items():
                y = values[ix + h]
                verified = np.isfinite(y)
                for s in SETS:
                    emit = f[s + "_emit"].to_numpy().astype(bool)
                    native = f[s + "_native"].to_numpy()
                    tables["leads"].append(
                        dict(
                            **base,
                            labels=label,
                            feed=s,
                            n=len(y),
                            measured=count(verified),
                            strict=count(emit),
                            joint=count(emit & verified),
                            strict_rmse=rmse(native[emit], y[emit]),
                            native=rmse(native, y),
                            inclusive=rmse(f[s + "_inclusive"].to_numpy(), y),
                            mean=rmse(f["mean"].to_numpy(), y),
                        )
                    )


def samples(p):
    b = (N[p] + HOURS - 1) // HOURS
    draw = np.random.default_rng(41235).integers(0, b, (10000, b))
    w = np.zeros_like(draw)
    np.add.at(w, (np.arange(len(draw))[:, None], draw), 1)
    drop = np.ones((b, b)) - np.eye(b)
    return np.vstack((np.ones((1, b)), w, drop))


def interval(v, effect):
    x = v[1:10001]
    enough = np.isfinite(x)
    n = count(np.abs(effect) > 1.0e-10)
    if n >= 3 and count(enough) >= 9500:
        lo, hi = np.quantile(x[enough], [0.025, 0.975])
    else:
        lo = hi = None
    return dict(
        gap=v[0],
        low=lo,
        high=hi,
        active=n,
        replicates=count(enough),
        min_delete=np.nanmin(v[10001:]),
        max_delete=np.nanmax(v[10001:]),
    )


def metrics(k, y, before, after, blocks, W, ok, den):
    first = (before[ok] - y[ok]) ** 2
    last = (after[ok] - y[ok]) ** 2
    a = np.bincount(blocks[ok], weights=first, minlength=W.shape[1])
    c = np.bincount(blocks[ok], weights=last, minlength=W.shape[1])
    initial = np.sqrt(W @ a / den)
    kept = np.sqrt(W @ c / den)
    delta = kept - initial
    term = np.zeros(len(k))
    d = initial[0] + kept[0]
    if d > 0:
        term[ok] = (last - first) / d
    need(abs(term.sum() / den[0] - delta[0]) < 1e-10, "RMSE decomposition")
    by_block = np.bincount(blocks, weights=term, minlength=W.shape[1])
    return initial[0], kept[0], delta, term, by_block


def score_panel(p, h, frames, obs, tables, W):
    grid = align(p, h, frames)
    ix = indices(p, 72) + 72 - h
    blocks = ix // HOURS
    labels = {label: u[ix + h] for label, u in obs.items()}
    name = dict(segment=p, lead=h)
    a, b = labels.values()
    valid = np.isfinite(a + b)
    d = a[valid] - b[valid]
    tables["labels"].append(
        dict(
            **name,
            n=len(a),
            magnet=count(np.isfinite(a)),
            omni=count(np.isfinite(b)),
            paired=count(valid),
            different=count(d != 0),
            max_abs=np.max(np.abs(d)),
            mean_abs=np.mean(np.abs(d)),
        )
    )
    for product, y in labels.items():
        ok = np.isfinite(y)
        den = W @ np.bincount(blocks[ok], minlength=W.shape[1])
        den[den == 0] = np.nan
        shared = dict(**name, labels=product)
        outcomes = defaultdict(dict)
        for s in SETS:
            for backup, k, now, keep in policies(grid, h, s):
                initial, kept, v, term, influence = metrics(k, y, now, keep, blocks, W, ok, den)
                available = k > h
                need((now[~available] == keep[~available]).all(), "Changed ineligible route")
                outcomes[backup][s] = (available, v, term, influence)
                tables["services"].append(
                    dict(
                        **shared,
                        feed=s,
                        backup=backup,
                        n=len(k),
                        measured=count(ok),
                        strict=count(k == h),
                        older=count(available),
                        used_48=count((k == 48) & available),
                        used_72=count((k == 72) & available),
                        backup_both=count(k == 0),
                        older_measured=count(available & ok),
                        changed=count((now != keep) & ok),
                        direct_fallback=initial,
                        reuse=kept,
                        **interval(v, influence),
                    )
                )
        for backup, values in outcomes.items():
            for j, other in PAIRINGS:
                left, av, at, ab = values[j]
                right, bv, bt, bb = values[other]
                term = at - bt
                parts = [
                    float(term[ok & m].sum() / den[0])
                    for m in (left & ~right, right & ~left, left & right)
                ]
                need(abs(sum(parts) - av[0] + bv[0]) < 1.0e-10, "Opportunity decomposition")
                info = dict(**shared, backup=backup, feed_a=j, feed_b=other)
                full = av - bv
                tables["contrasts"].append(
                    dict(
                        **info,
                        change_a=av[0],
                        change_b=bv[0],
                        only_a=parts[0],
                        only_b=parts[1],
                        both=parts[2],
                        **interval(full, ab - bb),
                    )
                )
                for block, value in enumerate(full[10001:]):
                    lo = block * HOURS
                    hi = min(lo + HOURS, N[p])
                    flag = stamp(p, lo) <= "2003-10-29T00:00:00Z" < stamp(p, hi)
                    tables["deletions"].append(
                        dict(
                            **info,
                            block=block,
                            start=stamp(p, lo),
                            end=stamp(p, hi),
                            clock_check=int(flag),
                            removed=count(ok & (blocks == block)),
                            change_a=av[10001 + block],
                            change_b=bv[10001 + block],
                            gap=value,
                        )
                    )
            for mode, path in TRAILS.items():
                v = [values[s][1] for s in path]
                parts = [i - j for i, j in zip(v, v[1:])]
                need(
                    np.allclose(sum(parts), v[0] - v[-1], equal_nan=True, rtol=0, atol=1e-10),
                    "Mask path",
                )
                order = (
                    ["mask_M45", "values", "fit", "mask_O"]
                    if mode == "values_first"
                    else ["mask_M45", "fit", "values", "mask_O"]
                )
                for j, (x, k) in enumerate(zip(parts, order)):
                    pair = values[path[j]][3] - values[path[j + 1]][3]
                    tables["paths"].append(
                        dict(
                            **shared,
                            backup=backup,
                            path=mode,
                            step=j + 1,
                            before=path[j],
                            after=path[j + 1],
                            term=k,
                            **interval(x, pair),
                        )
                    )


def run(folder, forecasts, record, magnet, caches, out):
    frames, raw = check(folder, forecasts, record)
    out.mkdir(parents=True, exist_ok=False)
    ys = observations(magnet, caches)
    tables = defaultdict(list)
    census(raw, frames, ys, tables)
    for p in TEST:
        w = samples(p)
        for h in LAGS:
            score_panel(p, h, frames, ys[p], tables, w)
    info = {}
    for name, rows in sorted(tables.items()):
        path = out / (name + ".csv")
        save(path, rows)
        info[name] = dict(rows=len(rows), sha256=digest(path))
    write(out / "scores.json", dict(routes=digest(record), tables=info))
    print(
        len(info),
        "tables",
        sum(k["rows"] for k in info.values()),
        "records",
        digest(out / "scores.json"),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("hours", "models", "routes", "magnet", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--omni", type=Path, action="append", required=True)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.hours, a.models, a.routes, a.magnet, a.omni, a.out)
