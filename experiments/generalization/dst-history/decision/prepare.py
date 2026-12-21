"""Fixed calendars and issued forecasts for the quarterly Dst comparison.

Run from this directory or use the commands in README.md. Verification
values are never exported. Dates and forecasts are sealed before scoring.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path
import sys
import time
from urllib.error import URLError
from urllib.request import Request, urlopen

import numpy as np
import scipy
import sklearn
from sklearn.ensemble import HistGradientBoostingRegressor
from sklearn.linear_model import Ridge
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from archives import design, digest, hour, load, records, require, save, sha, stamp, table
from train import features, hash_array

PLAN = "71a02a4f30a1d1fe74e281f1261a1f9e618de723557b221067746dd487c48640"
LOCK = "91a8d9b1e9e1a01b1c99a5d6360b12c4455e638d38d26ef651a945762a8933b4"
BENCH = {"early": (1975, 1984), "historical": (1997, 2009), "recent": (2023, 2025)}
CANDIDATES = ("strict", "ridge")


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def manifest():
    require(digest(HERE / "protocol.md") == PLAN and digest(HERE / "lock.json") == LOCK,
            "Unexpected decision design or input lock")
    cfg = json.loads((HERE / "lock.json").read_bytes())
    for key, value in cfg["previous_design"].items():
        require(digest(HERE.parent / key) == value, "Changed rolling Dst component " + key)
    return cfg


def fetch(cache, offline):
    items = manifest()["years"]
    cache.mkdir(exist_ok=True, parents=True)

    def get(y):
        info = items[y]
        target = cache / ("omni2_" + y + ".dat")
        if target.exists():
            require(digest(target) == info["sha256"], "Incorrect input " + y)
            return
        require(not offline, "Missing offline file " + y)
        for attempt in range(4):
            host = ("spdf", "cdaweb")[attempt % 2]
            url = info["url"].replace("spdf.gsfc", host + ".gsfc", 1)
            try:
                req = Request(url, headers={"User-Agent": "SpaceWx-Bench/dst-choice",
                                            "Accept-Encoding": "identity"})
                with urlopen(req, timeout=60) as reply:
                    require(reply.url == url and reply.status == 200, "Unexpected source " + y)
                    data = reply.read(info["size"] + 1)
                require(len(data) == info["size"] and sha(data) == info["sha256"],
                        "Revised input " + y)
                with target.open("xb") as file:
                    file.write(data)
                return
            except (URLError, TimeoutError, ConnectionError):
                if attempt == 3:
                    raise
                time.sleep(2 ** attempt)

    with ThreadPoolExecutor(max_workers=3) as pool:
        list(pool.map(get, items))


def periods(era):
    first, end = BENCH[era]
    return np.arange(hour(first), hour(end, 12, 31), 3, dtype=np.int64)


def quarterly(era):
    first, last = BENCH[era]
    for y in range(first + 1, last + 1):
        for month in (1, 4, 7, 10):
            begin = hour(y, month)
            end = hour(y, month + 3) if month < 10 else hour(y + 1)
            yield y, month // 3 + 1, begin, min(end, hour(last, 12, 31))


def calendars(out):
    out.mkdir(exist_ok=False, parents=True)
    files = {}
    for era in BENCH:
        path = out / (era + "-calendar.csv")
        t = periods(era)
        table(path, [dict(issue_utc=stamp(k), target_utc=stamp(k + 24)) for k in t])
        files[path.name] = digest(path)
        if era != "early":
            require(files[path.name] == manifest()["previous_tables"][path.name], "Calendar drift")
    save(out / "calendars.json", dict(design=PLAN, lock=LOCK, files=files, generated_utc=now()))


def archive(era, args):
    if era == "historical":
        return load(args.history, era)
    if era == "recent":
        return load(args.recent, era)
    require(era == "early", "No such era")
    cfg = design()
    parts = []
    for y, spec in manifest()["years"].items():
        data = (args.cache / ("omni2_" + y + ".dat")).read_bytes()
        require(sha(data) == spec["sha256"], "Input revision " + y)
        block = np.loadtxt(BytesIO(data), usecols=[0, 1, 2] + cfg["feature_columns"])
        t = np.arange(spec["hours"])
        require(len(block) == len(t) and (block[:, 0] == int(y)).all()
                and np.array_equal(block[:, 1], 1 + t // 24)
                and np.array_equal(block[:, 2], t % 24), "UTC grid " + y)
        v = block[:, 3:].copy()
        v[np.isclose(v, cfg["fill_codes"], atol=.001)] = np.nan
        require(not np.isinf(v).any(), "Infinite input")
        parts.append(v)
    return hour(1963), np.vstack(parts)


def older_models(first, values, year, test, tree_settings):
    # No test outcomes enter training or the functions that issue forecasts.
    limit = hour(year - 1, 12, 5)
    candidates = np.arange(hour(year - 11), limit - 26)
    before = values[:limit-first]
    x = features(first, before, candidates)
    y = before[candidates - first + 24, 0]
    keep = np.isfinite(x).all(axis=1) & np.isfinite(y)
    tr, x, y = candidates[keep], x[keep], y[keep]
    require(len(tr) >= 1000 and tr.max() + 26 < limit < test.min(), "Training or embargo")
    tree = HistGradientBoostingRegressor(**tree_settings).fit(x, y)
    dst = x[:, :24]
    mean, scale = dst.mean(axis=0), dst.std(axis=0)
    require(np.min(scale) > 0, "Constant Dst lag")
    ridge = Ridge(alpha=1., solver="cholesky").fit((dst-mean)/scale, y)

    inputs = features(first, values, test)
    require(np.isfinite(inputs[:, :24]).all(), "Missing Dst history")
    missing = np.isnan(inputs).sum(axis=1)
    active = missing == 0
    pred = np.full(len(test), np.nan)
    if active.any():
        pred[active] = tree.predict(inputs[active])
    dense = ridge.predict((inputs[:, :24] - mean)/scale)
    require(np.isfinite(pred[active]).all() and np.isfinite(dense).all(), "Invalid forecast")
    meta = dict(fit_n=len(tr), last_ready_utc=stamp(tr.max()+26), cutoff_utc=stamp(limit),
                train_sha256=hash_array(tr, "<i8"), x_sha256=hash_array(x), y_sha256=hash_array(y),
                test_x_sha256=hash_array(inputs), scheduled=len(test), strict=int(active.sum()))
    return pred, dense, missing, meta


def issue_primary(args):
    cfg = design()
    require((np.__version__, scipy.__version__, sklearn.__version__) ==
            (cfg["numpy"], cfg["scipy"], cfg["scikit_learn"]), "Use the pinned 3.11 environment")
    first, values = archive("early", args)
    t = periods("early")
    rows = []
    fits = {}
    with threadpool_limits(limits=1):
        for y in range(1975, 1985):
            year = t[(t >= hour(y)) & (t < hour(y + 1))]
            a, b, missing, fits[y] = older_models(first, values, y, year, cfg["tree"])
            rows.extend(dict(issue_utc=stamp(k), target_utc=stamp(k+24), missing_cells=int(gap),
                             strict=float(left) if not gap else None, ridge=float(right))
                        for k, gap, left, right in zip(year, missing, a, b))
    require(len(rows) == len(t), "Wrong number of forecasts")
    table(args.out / "early-models.csv", rows)
    return fits


def predictions(era, args):
    if era == "early":
        return records(args.out / "early-models.csv")
    key = era + "-models.csv"
    ref = args.reference / key
    require(digest(ref) == manifest()["previous_tables"][key], "Wrong official forecast file " + key)
    expected = records(ref)
    local = records(args.run / "dst-history" / key)
    require(len(expected) == len(local) == len(periods(era)), "Changed known schedule length")
    for r, s in zip(expected, local):
        for col in ("issue_utc", "target_utc", "missing_cells"):
            require(r[col] == s[col], "Known key or gap changed")
        for name in CANDIDATES:
            require((r[name] == s[name] == "") or
                    (r[name] and s[name] and abs(float(r[name])-float(s[name])) < 1.e-8),
                    "Known forecast changed")
    return expected


def prepare(args):
    manifest()
    calendars(args.out)
    fetch(args.cache, args.offline)
    print("Calendars recorded, 22 additional source files verified.", flush=True)
    fits = issue_primary(args)
    refs = {}
    for era in BENCH:
        forecast = predictions(era, args)
        rows = records(args.out / (era + "-calendar.csv"))
        require(len(forecast) == len(rows), "Missing forecasts")
        for keys, item in zip(rows, forecast):
            require(all(keys[k] == item[k] for k in keys), "Forecast alignment")
        path = (args.out if era == "early" else args.reference) / (era + "-models.csv")
        refs[era] = digest(path)
    save(args.out / "forecast-seal.json", dict(calendars=digest(args.out/"calendars.json"),
         forecasts=refs, training=fits, created_utc=now()))
    print("Ten annual fits and two known forecast archives sealed.", flush=True)


def cli(doc):
    p = argparse.ArgumentParser(description=doc)
    for flag in ("run", "reference", "out"):
        p.add_argument("--"+flag, type=Path, required=True)
    p.add_argument("--cache", type=Path, help="Folder for the 1963–84 files")
    p.add_argument("--history", type=Path, help="1985–2009 folder from a previous run")
    p.add_argument("--offline", action="store_true")
    args = p.parse_args()
    args.cache = args.cache or args.run / "inputs/decision"
    args.history = args.history or args.run / "inputs/early"
    args.recent = args.run / "calendar/dst-grid/source/omni"
    return args


if __name__ == "__main__":
    prepare(cli(__doc__))
