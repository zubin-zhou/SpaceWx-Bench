"""Rejoin the raw-checked inventories, audit the folds and evaluate the exported models.

Only the standard library is required. No fit, sklearn object or task module
is imported. Includes an independent normal-equation check for each Ridge fit.
"""

from argparse import ArgumentParser
from collections import defaultdict, Counter
import csv
from datetime import datetime, date, timedelta
from functools import lru_cache
import gzip
from hashlib import sha256
import json
import math
from pathlib import Path

PATH = Path(__file__).resolve().parent
SEAL = "f43eefe50d6a2de04cb5e660fac4d02283ea357690f7fe1e3fdc229a9bfc3591"
VIEWS = "530a229f9f6232f7a58d3fee4939b209ecb887868ab1aafd452f36f7f9a9cee4"
KEY = ("target_utc", "lead", "decision_utc")
DELAYS = (1, 2, 3, 4, 5, 6, 7, 27, 54)
ONE = timedelta(days=1)
BOUND = "2026-12-13T15:09:54Z"
SEC = timedelta(seconds=59)


def ok(condition, hint):
    if not condition:
        raise ValueError(hint)


def read(p):
    with p.open(encoding="ascii", newline="") as fp:
        yield from csv.DictReader(fp, strict=True)


def signed(p, value):
    buf = p.read_bytes()
    ok(sha256(buf).hexdigest() == value, str(p))
    return buf


def utc(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


@lru_cache(None)
def civil(s):
    return datetime.fromisoformat(s.rstrip("Z"))


def to_day(s):
    return civil(s).date()


def asstr(record):
    return {k: str(v) for k, v in record.items()}


def documents():
    docs = {}
    for doc in read(PATH / "data/documents.csv"):
        typ = doc["kind"]
        copy = civil(doc["archive_utc"]) + (
            SEC if typ in ("DAYPRE", "WEKOUT", "DAYIND") else timedelta()
        )
        printed = civil(doc["issued_utc"]) + (SEC if typ != "LONG" else timedelta())
        ok(doc["eligible_utc"] == utc(max(copy, printed)) <= BOUND and doc["doc"] not in docs, doc)
        if typ == "LONG":
            ok(doc["issued_utc"] >= "2026-03-02", "Too early")
        docs[doc["doc"]] = doc
    index = defaultdict(list)
    for v in read(PATH / "data/values.csv"):
        r = {**v, **docs[v["doc"]]}
        if not r["flux"] or int(r["flux"]) <= 0 or r["status"] != "ready":
            continue
        kind = r["kind"]
        if kind == "DAYIND":
            ok(r["date"] < r["eligible_utc"][:10], "Early measurement")
        index[(kind, to_day(r["date"]))].append(r)
    return index


def prior(r):
    return r["origin"] if r["kind"] == "WEKOUT" else "", r["issued_utc"], r["archive_utc"]


def select(items, earliest=False):
    ordered = sorted(items, key=prior, reverse=not earliest)
    if not ordered:
        return {}
    same = [q for q in ordered if prior(q) == prior(ordered[0])]
    ok(len({(q["flux"], q["sunspot"], q["mean90"]) for q in same}) == 1, "Preferred tie")
    return sorted(same, key=lambda q: q["doc"])[0]


def event(t, h, lookup):
    end = t - timedelta(hours=h)
    row = dict(target_utc=utc(t), lead=h, decision_utc=utc(end))

    def eligible(name, day):
        return [q for q in lookup.get((name, day), []) if civil(q["eligible_utc"]) <= end]

    def last(older):
        return next((u for k, u in older.items() if k < 8 and u), {})

    table = {}
    history = {}
    for k in DELAYS:
        ref = (t if k > 7 else end).date() - k * ONE
        ok(ref < end.date(), "Exposure")
        available = eligible("DAYIND", ref)
        table[k] = select(available)
        history[k] = select(available, True)
    obs = last(table)
    early = last(history)
    x = int(obs.get("flux", 100))
    trace = dict(
        **row,
        obs_doc=obs.get("doc", ""),
        obs_date=obs.get("date", ""),
        persistence=x,
        first_obs=early.get("doc", ""),
        first=early.get("flux", 100),
        rotation_doc=table[27].get("doc", ""),
        rotation=table[27].get("flux", x),
    )
    for k, u in table.items():
        trace[f"history{k}"] = u.get("doc", "")
    extra = {}
    names = {"DAYPRE": "daily", "WEKOUT": "weekly", "RSGA": "report", "LONG": "long"}
    for typ, tag in names.items():
        active = (typ != "RSGA" or t.year >= 2023) and (
            typ != "LONG" or t.date() >= date(2026, 3, 5)
        )
        eligible_dates = eligible(typ, t.date()) if active else []
        c = select(eligible_dates)
        if tag in ("daily", "weekly"):
            extra[tag] = c
        policies = {tag: c}
        if tag in ("daily", "weekly"):
            for low, label in ((0, "digits"), (50, "tails")):
                policies[label + "_" + tag] = select(
                    q for q in eligible_dates if low <= int(q["flux"]) < 1000
                )
        if tag == "daily":
            policies["evening"] = select(
                q for q in eligible_dates if civil(q["issued_utc"]).hour >= 20
            )
            for i in (1, 2, 3):
                trial = select(q for q in eligible_dates if int(q["position"]) == i)
                trace[f"day{i}"] = trial.get("doc", "")
        if tag == "long":
            policies["nominal"] = select(q for q in eligible_dates if q["other_month"] == "0")
        for label, item in policies.items():
            trace[label] = item.get("flux", "")
            trace[label + "_doc"] = item.get("doc", "")
        trace[tag + "_lead_minutes"] = (
            int((t - civil(c["issued_utc"])) / timedelta(minutes=1)) if c else ""
        )
    if h % 24:
        return asstr(trace), None
    meta = list(extra.values()) + list(table.values())
    time = max((b["eligible_utc"] for b in meta if b), default="")
    ss = int(obs.get("sunspot", -1))
    avg = int(obs.get("mean90", -1))
    features = dict(
        **row,
        latest_release=time,
        persistence=x,
        obs_age=(end.date() - to_day(obs["date"])).days if obs else 0,
        obs_missing=int(not obs),
        sunspot=max(ss, 0),
        sunspot_missing=int(ss < 0),
        mean90=x if avg < 0 else avg,
        mean90_missing=int(avg < 0),
    )
    for j, u in table.items():
        features[f"lag{j}"] = u.get("flux", x)
        features[f"missing{j}"] = int(not u)
    for typ, b in extra.items():
        features[typ + "_diff"] = int(b.get("flux", x)) - x
        features[typ + "_present"] = int(bool(b))
        features[typ + "_age"] = (end.date() - to_day(b["issued_utc"])).days if b else 0
    return asstr(trace), asstr(features)


def rejoin(g):
    source = documents()
    schedule = read(g / "schedule.csv")
    features = read(g / "features.csv")
    trace = read(g / "routes.csv")
    everything = defaultdict(list)
    total = 0
    use = Counter()
    for i in range(5021):
        when = datetime(2013, 1, 1, 20) + i * ONE
        for k in (72, 69, 48, 45, 24, 21):
            row, candidate = event(when, k, source)
            ok(next(schedule) == {key: row[key] for key in KEY}, "Schedule")
            other = next(trace)
            if other != row:
                raise ValueError((when, k, {f: row[f] for f in row if other.get(f) != row[f]}))
            total += 1
            for name in ("obs_doc", "daily_doc", "weekly_doc", "report_doc", "long_doc"):
                use[name] += int(bool(row[name]))
            if k % 24 == 0:
                x = next(features)
                ok(candidate == x, (when, k, "Features"))
                everything[k].append(x)
    ok(
        all(next(rows, None) is None for rows in (schedule, features, trace))
        and when == datetime(2026, 9, 30, 20),
        "Schedule tail",
    )
    return everything, dict(
        rows=total, routes=dict(use), features=sum(map(len, everything.values()))
    )


def truths():
    labels = {}
    for source in read(PATH / "data/daily.csv"):
        if source["primary"] == "1":
            release = max(source["issue_upper_utc"], source["modified_utc"])
            stamp = source["date"] + "T20:00:00Z"
            ok(stamp not in labels and stamp < release == source["eligible_utc"] <= BOUND, "Label")
            labels[stamp] = dict(label_release=release, observed=source["flux"])
    ok(len(labels) == 5021, "Truth")
    return labels


def views(root, keys, year, lead, records, labels):
    name = f"{year}-{lead}"
    folder = root / name
    fold = json.loads(signed(folder / "fold.json", keys[name]))
    freeze = f"{year - 1}-12-05T00:00:00Z"
    ok(fold["cutoff"] == freeze and fold["year"] == year and fold["lead"] == lead, "Split")
    want_train = []
    want_test = []
    for obs in records:
        t = obs["target_utc"]
        target = labels[t]
        if t.startswith(f"{year}-"):
            ok(
                freeze < obs["decision_utc"] and obs["latest_release"] <= obs["decision_utc"],
                "Future test features",
            )
            want_test.append(obs)
        elif target["label_release"] < freeze and target["observed"]:
            ok(
                obs["latest_release"] <= obs["decision_utc"] < t < target["label_release"],
                "Training clocks",
            )
            want_train.append({**obs, **target})
    for part, rows in (("train", want_train), ("test", want_test)):
        file = folder / (part + ".csv")
        signed(file, fold[part])
        ok(len(rows) == fold[part + "_count"] and rows == list(read(file)), file)
    ok(
        fold["first_train"] == want_train[0]["target_utc"]
        and fold["last_train"] == want_train[-1]["target_utc"]
        and fold["last_label"] == max(x["label_release"] for x in want_train),
        "Training receipt",
    )
    return want_train, want_test


def audit_solution(A, y, fit):
    # The gradient should vanish for a standardized quadratic with
    # unpenalized intercept and ridge penalty 10.
    a = float(fit["intercept"])
    w = fit["coef"]
    z = []
    for j, v in enumerate(zip(*A, strict=True)):
        t = math.fsum(v) / len(v)
        u = math.sqrt(math.fsum((b - t) ** 2 for b in v) / len(v))
        ok(abs(fit["mean"][j] - t) < 1e-9 and abs(fit["scale"][j] - u) < 1e-9, "Scaler")
        z.append([(b - t) / u for b in v])
    residual = [
        a + math.fsum(c * d for c, d in zip(w, x, strict=True)) - b
        for x, b in zip(zip(*z, strict=True), y, strict=True)
    ]
    gradients = [math.fsum(residual)] + [
        10 * c + math.fsum(t * e for t, e in zip(feature, residual, strict=True))
        for feature, c in zip(z, w, strict=True)
    ]
    ok(max(abs(v) for v in gradients) < 1e-6, "Ridge objective")


def walk(node, vector):
    i = 0
    for _ in range(8):
        p = node[i]
        if type(p) is float:
            return p
        j, v, yes, no = p
        i = yes if vector[j] <= v else no
    raise ValueError("Unexpected depth")


def verify_forecasts(train, test, model, lookup):
    for group in ("obs", "both", "weekly", "daily"):
        selection = [
            k
            for k in test[0]
            if k not in (*KEY, "latest_release")
            and (
                group == "both"
                or k.split("_")[0] not in {"weekly", "daily"}
                or k.startswith(group + "_")
            )
        ]
        used = [k for k in selection if any(r[k] != train[0][k] for r in train)]
        spec = model[group]
        ok(used == spec["columns"], "Covariates and training-only screening")
        ridge, tree = spec["ridge"], spec["tree"]
        vec = lambda r: [int(r[k]) for k in used]
        audit_solution(
            [vec(q) for q in train],
            [int(q["observed"]) - int(q["persistence"]) for q in train],
            ridge,
        )
        ok(
            len(tree["trees"]) == 100 and all(1 <= len(nodes) <= 13 for nodes in tree["trees"]),
            "Ensemble",
        )
        for q in test:
            row = lookup[tuple(q[k] for k in KEY)]
            x = vec(q)
            offset = int(q["persistence"])
            linear = ridge["intercept"] + math.fsum(
                (u - m) / s * c
                for u, m, s, c in zip(x, ridge["mean"], ridge["scale"], ridge["coef"], strict=True)
            )
            nonlinear = tree["intercept"] + math.fsum(walk(nodes, x) for nodes in tree["trees"])
            for label, fit in (("ridge", linear), ("tree", nonlinear)):
                ok(
                    abs(float(row[label + "_" + group]) - (fit + offset)) < 1e-9,
                    (q["target_utc"], label, group),
                )
            if group == "both" and not any(k.startswith("daily_") for k in used):
                ok(
                    all(row[k + "_weekly"] == row[k + "_both"] for k in ("ridge", "tree")),
                    "Unavailable product changed predictions",
                )


def main(a):
    records, summary = rejoin(a.grid)
    labels = truths()
    spec = json.loads(signed(a.views / "views.json", VIEWS))["files"]
    seal = json.loads(signed(a.fit / "seal.json", SEAL))
    signed(PATH / "fit_models.py", seal["script"])
    signed(a.fit / "predictions.csv", seal["predictions"])
    models = json.loads(gzip.decompress(signed(a.fit / "models.json.gz", seal["models"])))
    issued = {tuple(q[k] for k in KEY): q for q in read(a.fit / "predictions.csv")}
    ok(
        len(issued) == seal["rows"] == 8490
        and len(models) == len(spec) == 24
        and seal["views"] == VIEWS,
        "Fit coverage",
    )
    total = 0
    tests = 0
    for year in range(2019, 2027):
        for lead in (24, 48, 72):
            name = f"{year}-{lead}"
            train, test = views(a.views, spec, year, lead, records[lead], labels)
            receipt = seal["folds"][name]
            ok(
                receipt["fold"] == spec[name]
                and receipt["rows"] == len(test)
                and receipt["train"] == len(train)
                and receipt["last_label"] == max(q["label_release"] for q in train),
                "Fold receipt",
            )
            verify_forecasts(train, test, models[name], issued)
            total += len(train)
            tests += len(test)
    ok(tests == len(issued), "Forecast keys")
    summary.update(
        folds=len(spec),
        training_rows=total,
        tests=tests,
        models=len(spec) * 8,
        ridge_gradients=len(spec) * 4,
        predictions=tests * 8,
        seal=SEAL,
    )
    with a.out.open("x", encoding="ascii", newline="\n") as f:
        json.dump(summary, f, indent=2, sort_keys=True)
        f.write("\n")
    print(summary)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("grid", "views", "fit", "out"):
        p.add_argument("--" + arg, required=True, type=Path)
    main(p.parse_args())
