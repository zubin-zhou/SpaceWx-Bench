"""A second radio implementation. No import of the forecast or scoring code.
Reconstruct the information sets and solve by augmented least squares (SVD)
instead of integer normal equations. Verify held-out keys including fallbacks.
"""

import csv
import io
import zipfile
from datetime import date, timedelta

import numpy as np


def require(q, why):
    if not q:
        raise ValueError("Independent check failed: " + str(why))


def rows(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def tables(data):
    with zipfile.ZipFile(data / "inputs.zip") as z:

        def get(k):
            return list(csv.DictReader(io.StringIO(z.read(k + ".csv").decode("utf8"))))

        obs = {a["doc"]: a for a in get("report") if a["status"] == "ready"}
        meta = {
            a["doc"]: a for a in get("documents") if a["kind"] == "RSGA" and a["status"] == "ready"
        }
        vals = {
            (a["doc"], a["date"]): int(a["flux"])
            for a in get("values")
            if a["doc"] in obs and a["flux"] and int(a["flux"])
        }
        days = {}
        for r in get("daily"):
            if r["primary"] == "1":
                when = max(r["issue_upper_utc"], r["modified_utc"])
                require(
                    r["date"] not in days and when == r["eligible_utc"] > r["date"] + "T20:00:00Z",
                    "label ledger",
                )
                days[r["date"]] = (int(r["flux"]), when)
    return days, obs, meta, vals


def versions(data, tables, key):
    byday = {}

    def note(d, stamp, x, doc, curve):
        i = date.fromisoformat(d).toordinal()
        require(i not in byday and stamp >= d + "T20:00:00Z", "issue order")
        byday[i] = (stamp, int(x), doc, curve)

    if key == "earlier":
        for r in rows(data / "earlier.csv"):
            if r["status"] == "ready":
                require(r["issue"].startswith(r["date"]), "date")
                note(
                    r["date"],
                    r["issue"][:-3] + "59Z",
                    r["x"],
                    r["doc"],
                    dict(enumerate(map(int, r["forecast"].split("/")), 1)),
                )
        return byday
    days, obs, meta, vals = tables
    for id, r in sorted(obs.items()):
        if id not in meta:
            continue
        d = r["date"]
        doc = meta[id]
        stamp = doc["issued_utc"][:-3] + "59Z"
        require(r["release"] == max(stamp, doc["archive_utc"]), "proxy mismatch")
        q = {n: vals.get((id, str(date.fromisoformat(d) + timedelta(days=n)))) for n in [1, 2, 3]}
        note(d, r["release"] if key == "recent" else stamp, r["flux"], doc["sha256"], q)
    return byday


def design(rec, ledger):
    t = date.fromisoformat(rec["target"]).toordinal()
    h = int(rec["lead"])
    j = {21: 1, 45: 2, 69: 3}[h]
    u = t - j
    d = str(date.fromordinal(u))
    limit = d + "T23:00:00Z"
    require(rec["decision"] == d, "decision")
    eligible = {
        a: ledger[a]
        for a in set(range(u - 7, u + 1)) | {t - 27, t - 54}
        if a in ledger and ledger[a][0] <= limit
    }
    backup = next((eligible[q][1] for q in range(u - 1, u - 8, -1) if q in eligible), 100)
    today = eligible.get(u)
    use = bool(today and today[-1][j])
    x = today[1] if use else backup
    f = today[-1][j] if use else x
    doc = today[2] if use else ""
    last = max((v[0] for i, v in eligible.items() if i != u or use), default="")
    require(
        last == rec["latest"] <= limit
        and rec["doc"] == doc
        and rec["stamp"] == (today[0] if use else "")
        and list(map(int, (rec["x"], rec["f"], rec["backup"], rec["pair"])))
        == [x, f, backup, int(use)],
        "input availability",
    )
    z = (x - eligible[u - j][1]) if use and u - j in eligible else 0
    require(z == int(rec["trend_change"]), "trend")
    a = {
        "x": x,
        "f": f,
        "half": (x + f) / 2,
        "trend": x + z / 2,
        "direction": x if z * (f - x) < 0 else (x + f) / 2 if z * (f - x) == 0 else f,
    }
    obs = [
        eligible[q][1] if q in eligible else None
        for q in [u - 1, u - 2, u - 3, u - 4, u - 5, u - 6, u - 7, t - 27, t - 54]
    ]
    prior = []
    for l in range(j + 1, 4):
        prior.append(eligible[t - l][3][l] if t - l in eligible else None)

    def encode(values):
        return [0 if p is None else p - x for p in values] + [int(p is None) for p in values]

    # Column order and linear solver differ from the primary code.
    return a, encode(obs), encode(prior), f - x


def matrix(lines):
    obs = [v[1] for v in lines]
    prior = [v[2] for v in lines]
    normal = np.array([v[0]["x"] for v in lines], float)
    change = np.array([v[3] for v in lines], float)
    return normal, np.column_stack([normal, obs, prior, change])


def verify_fit(data, folder):
    inputs = tables(data)
    obs = inputs[0]
    forecasts = {}
    errors = []
    for r in rows(folder / "issued.csv"):
        key = (r["clock"], int(r["lead"]), r["target"])
        require(key not in forecasts, "forecast duplicates")
        forecasts[key] = r
    count = pred = fitcount = 0
    for k in ("earlier", "recent", "printed"):
        avail = versions(data, inputs, k)
        inputs_by_date = {}
        for r in rows(folder / (k + "_times.csv")):
            key = int(r["lead"]), r["target"]
            require(key not in inputs_by_date, "view duplicates")
            inputs_by_date[key] = (r, design(r, avail))
        for fold in rows(folder / "folds.csv"):
            if fold["clock"] != k:
                continue
            year = fold["year"]
            cut = str(int(year) - 1) + "-12-05T00:00:00Z"
            h = int(fold["lead"])
            train = []
            verify = []
            test = []
            for (lead, d), (record, z) in sorted(inputs_by_date.items()):
                if lead != h:
                    continue
                if d.startswith(year):
                    f = forecasts.pop((k, h, d))
                    require(
                        all(
                            f[a] == record[a]
                            for a in ("decision", "target", "doc", "stamp", "pair", "lead")
                        ),
                        "test metadata",
                    )
                    for a, v in z[0].items():
                        require(int(f[a]) == round(v * 10**10), "deterministic forecast")
                    test.append((f, z))
                elif record["pair"] == "1" and d in obs and obs[d][1] < cut:
                    require(
                        record["stamp"] < cut and d < year and record["latest"] < cut, "chronology"
                    )
                    train.append(z)
                    verify.append(obs[d][0])
            require(
                cut == fold["cut"] < min(a["decision"] for a, z in test)
                and int(fold["n_train"]) == len(train)
                and int(fold["n_test"]) == len(test),
                "annual fold",
            )
            base, x = matrix(train)
            normal, t = matrix([z for a, z in test])
            y = np.array(verify) - base
            center = x.mean(0)
            std = x.std(0)
            count += len(test)
            for m in "HPGQ":
                for plus in [False, True]:
                    include = std > 0
                    if m in "GQ":
                        include[0] = False
                    if m in "HG":
                        include[19:-1] = False
                    if not plus:
                        include[-1] = False
                    feat = (x[:, include] - center[include]) / std[include]
                    future = (t[:, include] - center[include]) / std[include]
                    p = feat.shape[1]
                    z = np.vstack((feat, np.eye(p) * np.sqrt(10.0)))
                    coef = np.linalg.lstsq(z, np.r_[y - y.mean(), np.zeros(p)], rcond=None)[0]
                    estimate = normal + y.mean() + future @ coef
                    label = m + ("_plus" if plus else "")
                    for (f, design_row), v in zip(test, estimate):
                        want = v if f["pair"] == "1" else design_row[0]["x"]
                        diff = abs(want - int(f[label]) / 1e10)
                        require(diff < 2e-9, (label, year, h, diff))
                        errors.append(diff)
                        pred += 1
                    fitcount += 1
    require(not forecasts and count == 14784 and fitcount == 336, "forecast coverage")
    return dict(fits=fitcount, scheduled=count, predictions=pred, residual_below_sfu=2e-9), float(
        max(errors)
    )
