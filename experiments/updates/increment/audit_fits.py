"""Second implementation of source selection, fold construction and both Ridge designs.

No imports from the production pipeline. --solve optionally fits by augmented
least squares instead of checking the unique optimum by its normal equations.
"""
import argparse
import csv
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path

import numpy as np


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def contents(f):
    with f.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, strict=True))


def raw(f):
    return json.loads(f.read_bytes())


def clock(s):
    t = datetime.fromisoformat(s)
    require(t.tzinfo == timezone.utc, "UTC required")
    return t


def ident(f):
    return sha256(f.read_bytes()).hexdigest()


def source(data):
    locks = {
        "documents.csv":"31eacda892585ed86c58c85af045d3f480ad61febf3a837192ac3979d11854d2",
        "values.csv":"72197cb7b0cc85b955ad88771ea6e58e93a0587a9c2dbfcfe5c65404c7f4be5d",
        "report.csv":"10c8ef7da92c5d40af79a8ee09a13f9f2df1314464598b421dc2a6a30c89fc8f",
    }
    require(all(ident(data/k) == v for k, v in locks.items()), "Wrong input digest")
    obs = {r["doc"]:r for r in contents(data/"report.csv")}
    reports, by_name = {}, {}
    for d in contents(data/"documents.csv"):
        name = d["doc"]
        if name not in obs:
            continue
        row = obs[name]
        require(d["kind"] == "RSGA" and row["status"] in ("invalid", "date_conflict", "ready"),
                "Copy type")
        if "ready" != row["status"] or "ready" != d["status"]:
            continue
        origin = date.fromisoformat(row["date"])
        require(d["origin"] == str(origin) and d["doc"].startswith(origin.strftime("%Y%m%d")),
                "Origin")
        iv = clock(d["issued_utc"])
        av = clock(d["archive_utc"])
        require(min(iv, av) >= clock(str(origin)+"T20:00:00Z"), "Pre-observation timestamp")
        at = max(iv.replace(second=59), av)
        require(at == clock(row["release"]) == clock(d["eligible_utc"]), "Source availability")
        require(at <= clock("2026-12-13T15:09:54Z"), "Later revision")
        require(origin not in reports, "Repeat origin")
        reports[origin] = (name, at, int(row["flux"]), {})
        by_name[name] = origin
    for v in contents(data/"values.csv"):
        if v["doc"] not in by_name or not v["flux"]:
            continue
        d = by_name[v["doc"]]
        horizon = int(v["position"])
        require(d+timedelta(days=horizon) == date.fromisoformat(v["date"]) and
                1 <= horizon <= 3 and horizon not in reports[d][3], "Slot identity")
        reports[d][3][horizon] = int(v["flux"])
    require(len(reports) == 1363, "Report count")
    return reports


def reconstruct(data, directory):
    reports = source(data)
    actual, trace = contents(directory/"menu.csv"), contents(directory/"sources.csv")
    require(len(actual) == len(trace) == 4107, "Full calendar required")
    views = {}
    for j, (r, tr) in enumerate(zip(actual, trace, strict=True)):
        target = date(2023, 1, 1)+timedelta(days=j//3)
        gap = 1+j%3
        today = target-timedelta(days=gap)
        cut = clock(f"{today}T23:00:00Z")
        key = (f"{target}T20:00:00Z", str(24*gap-3), f"{today}T23:00:00Z")
        require(tuple(r.values())[:3] == tuple(tr.values())[:3] == key, "Scheduled issue")
        accessible = {d:q for d, q in reports.items()
                      if d <= today and q[1] <= cut and (today-d).days <= 54}
        current = accessible.get(today)
        pair = current is not None and gap in current[3]
        if not pair:
            current = next((accessible[today-timedelta(days=k)] for k in range(1,8)
                            if today-timedelta(days=k) in accessible), None)
        x = current[2] if current else 100
        f = current[3][gap] if pair else x
        expect = {"x":x, "pair":int(pair), "step":f-x}
        sources = {"current":current}
        for tag, shift in [(f"lag{k}", k) for k in range(1,8)] + [("rot27", 27-gap), ("rot54", 54-gap)]:
            item = accessible.get(today-timedelta(days=shift))
            sources[tag] = item
            expect[tag] = item[2]-x if item else 0
        for tag, past, day in [
            ("old1", 1, gap+1), ("old2", 2, gap+2),
            ("other1", 0, min({1,2,3}-{gap})), ("other2", 0, max({1,2,3}-{gap})),
        ]:
            item = accessible.get(today-timedelta(days=past))
            offered = item is not None and day in item[3]
            sources[tag] = item if offered else None
            expect[tag] = item[3][day]-x if offered else 0
        releases = []
        for s, item in sources.items():
            if s != "current":
                expect[s+"_absent"] = int(item is None)
            require(tr[s] == (item[0] if item else ""), "Wrong source")
            if item:
                require(clock(tr[s+"_at"]) == item[1] <= cut, "Late copy")
                releases.append(item[1])
            else:
                require(tr[s+"_at"] == "", "Phantom time")
        require(clock(r["latest_release"]) == max(releases), "Input clock")
        require(set(r) == set(expect) | {"target_utc","lead","decision_utc","latest_release"}
                and all(str(v) == r[k] for k,v in expect.items()), "Feature mismatch")
        views[key] = r
    return views


def training(root):
    file = root/"daily.csv"
    require(ident(file) == "acd31ae683b325a811f10122215a919ac7c49ebbd2be418f86b222089c9ee05b",
            "Wrong DSD")
    truths = {}
    for row in contents(file):
        if row["primary"] == "1" and row["date"] >= "2023-01-01":
            dt = row["date"]+"T20:00:00Z"
            stamp = max(clock(row["issue_upper_utc"]), clock(row["modified_utc"]))
            require(dt not in truths and clock(dt) < stamp == clock(row["eligible_utc"])
                    <= clock("2026-12-13T15:09:54Z"), "Verification clock")
            truths[dt] = {"observed":row["flux"], "label_release":row["eligible_utc"]}
    require(len(truths) == 1369, "Truth calendar")
    return truths


def key(r):
    return r["target_utc"], r["lead"], r["decision_utc"]


def splits(all_rows, labels, directory):
    for year in (2024, 2025, 2026):
        cut = clock(f"{year-1}-12-05T00:00:00Z")
        for h in (21, 45, 69):
            fold = f"{year}-{h}"
            test, train = [], []
            for (target, lead, issue), r in all_rows.items():
                if int(lead) != h:
                    continue
                if int(target[:4]) == year:
                    require(cut < clock(issue), "Prediction before fit")
                    test.append(r)
                if r["pair"] == "1" and clock(labels[target]["label_release"]) < cut:
                    require(clock(issue) < clock(target) < cut, "Training cutoff")
                    train.append({**r, **labels[target]})
            require(contents(directory/fold/"train.csv") == train, "Wrong training labels")
            require(contents(directory/fold/"test.csv") == test, "Test leakage or features")
            require(len(train) == {2024:273,2025:634,2026:995}[year], "Training support")
            yield fold, h, train, test


def check_model(train, test, h, tag, model, solve):
    history = [f"lag{j}" for j in range(1, 8)] + ["rot27","rot54"] if tag[0] != "L" else []
    if tag[0] in "PQS":
        history += ["old1","old2"][:(69-h)//24]
    if tag[0] == "S":
        history += ["other1","other2"]
    names = ["x"] if tag[0] in "LHPS" else []
    for col in history:
        names += [col, col+"_absent"]
    if tag.endswith("_plus"):
        names += ["step"]
    elif tag.endswith("_copy"):
        names += ["duplicate"]
    full = train + test
    n = len(train)
    def vector(feature):
        return np.array([float(x[feature]) for x in full])
    X = np.stack([vector("x" if k == "duplicate" else k) for k in names], axis=1)
    mask = np.any(X[:n] != X[0], axis=0)
    require(model["names"] == list(np.array(names)[mask]), "Wrong design")
    X = X[:, mask]
    m, s = X[:n].mean(axis=0), X[:n].std(axis=0)
    np.testing.assert_allclose(m, model["mean"], rtol=1e-12, atol=1e-12)
    np.testing.assert_allclose(s, model["scale"], rtol=1e-12, atol=1e-12)
    U = np.c_[np.ones(len(full)), (X-m)/s]
    y = np.array([float(r["observed"])-float(r["x"]) for r in train])
    known = np.array([model["intercept"]]+model["coef"])
    if tag.endswith("_innovation"):
        f = vector("step")
        aux = model["innovation"]
        beta = np.array(aux["proj"])
        require(np.abs(U[:n].T @ (U[:n] @ beta - f[:n])).max() < 1e-6, "Projection")
        if solve:
            beta = np.linalg.pinv(U[:n], rcond=1e-10) @ f[:n]
        z = f-U@beta
        np.testing.assert_allclose([z[:n].mean(), z[:n].std()], [aux["center"], aux["scale"]],
                                   atol=1e-9, rtol=1e-9)
        U = np.c_[U, (z-z[:n].mean())/z[:n].std()]
        known = np.r_[known, aux["slope"]]
    P = np.eye(U.shape[1])[1:]*np.sqrt(10)
    a = np.vstack([U[:n], P])
    b = np.r_[y, np.zeros(P.shape[0])]
    resid = float(np.max(np.abs(a.T@(a@known-b))))
    require(resid < 1e-6, "Nonoptimal slopes")
    w = np.linalg.lstsq(a,b,rcond=None)[0] if solve else known
    err = float(np.max(np.abs(w-known)))
    require(err < 1e-7, "Second solver disagrees")
    pred = vector("x")[n:]+(U[n:]@w)*vector("pair")[n:]
    return pred, resid, err


def verify(a):
    views = reconstruct(a.data, a.menu)
    truths = training(a.data)
    table = {}
    for name, root, fname, coeff in (("initial", a.ridge, "predictions.csv", "estimates.json"),
                                    ("offset", a.offset, "translated.csv", "offsets.json")):
        items = contents(root/fname)
        preds = {key(r):r for r in items}
        require(len(items) == len(preds) == 3012, "Duplicate or missing forecasts")
        all_models = raw(root/coeff)
        errors, gradients, coefs, n_values, fits = [], [], [], 0, 0
        for fold, h, train, test in splits(views, truths, a.views):
            models = all_models[fold]
            for tag, spec in models.items():
                prediction, opt, diff = check_model(train, test, h, tag, spec, a.solve)
                actual = np.array([float(preds[key(r)][tag]) for r in test])
                errors.append(float(np.max(np.abs(prediction-actual))))
                gradients.append(opt)
                coefs.append(diff)
                require(errors[-1] < 1e-8, "Unreproducible predictions")
                n_values += len(actual)
                fits += 1
            if name == "initial":
                for r in test:
                    m = preds[key(r)]
                    require(int(m["x"]) == int(r["x"]) and int(m["f"]) == int(r["x"])+int(r["step"])
                            and 2*float(m["half"]) == int(m["x"])+int(m["f"]), "Rule mismatch")
        require(fits == (108 if name == "initial" else 36), "Panel size")
        table[name] = dict(schedules=len(preds), models=fits, forecasts=n_values,
                           prediction_max=max(errors), gradient_max=max(gradients),
                           coefficient_max=max(coefs) if a.solve else None, identity=ident(root/fname))
    report = dict(calendar=len(views), test=3012, folds=9, solve=a.solve,
                  outputs=table, code=ident(Path(__file__)))
    with a.out.open("x", encoding="ascii", newline="\n") as f:
        json.dump(report, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")
    print(json.dumps(report, sort_keys=True))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for s in ["data","menu","views","ridge","offset","out"]:
        p.add_argument(s, type=Path)
    p.add_argument("--solve", action="store_true")
    verify(p.parse_args())
