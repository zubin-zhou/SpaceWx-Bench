"""Traverse the exported trees on independently rebuilt histories, without scikit-learn."""

import argparse
import csv
from datetime import timedelta
from gzip import decompress
from hashlib import sha256
from io import StringIO
import json
from pathlib import Path
import numpy as np
from verify_data import SIZE, START, ensure, filehash

LEADS = [24, 48, 72]
SEGMENTS = ["test_a", "test_b", "test_c"]
SOURCES = ["M45", "O", "M1", "PM", "PO", "MM", "MO", "OM", "OO"]
BASE = ["M45", "O", "M1", "M60"]
BACKUPS = ["native", "inclusive", "mean"]


def hash_values(x):
    v = np.array(x, dtype="<f8", order="C")
    v[np.isnan(v)] = np.nan
    return sha256(v.tobytes(order="C")).hexdigest()


def when(p, k):
    return (START[p] + timedelta(hours=int(k))).isoformat().replace("+00:00", "Z")


def grid(p, lead):
    n = SIZE[p]
    t = np.arange(n)
    valid = (t >= 25) & (2 * (t + lead + 1) + 1 < 2 * n)
    if p != "train_a":
        valid &= t % 3 == 0
    return t[valid]


def inputs(x, t):
    return np.lib.stride_tricks.sliding_window_view(x, window_shape=24, axis=0)[t - 25].reshape(
        len(t), -1
    )


def evaluate(obj, data):
    pred = np.full(data.shape[0], float(obj["bias"]))
    ensure(len(obj["trees"]) == 80, "Fitted stages")

    def visit(nodes, offset, subset, seen):
        ensure(0 <= offset < len(nodes) and offset not in seen, "Invalid tree edges")
        seen.add(offset)
        item = nodes[offset]
        if len(item) == 1:
            pred[subset] += item[0]
            return
        col, b, missing, yes, no = item
        ensure(0 <= col < 96 and missing in [0, 1], "Invalid split")
        x = data[subset, col]
        take = np.isfinite(x) if b == "finite" else np.where(np.isnan(x), bool(missing), x <= b)
        visit(nodes, yes, subset[take], seen)
        visit(nodes, no, subset[~take], seen)

    allrows = np.arange(len(pred))
    for nodes in obj["trees"]:
        seen = set()
        visit(nodes, 0, allrows, seen)
        ensure(len(seen) == len(nodes) <= 29, "Unreachable nodes")
    return pred


def read(work, base):
    values = {}
    for p in SIZE:
        with np.load(work / (p + ".npz"), allow_pickle=False) as z:
            values[p] = {s: z[s] for s in z.files}
    meta = json.loads((base / "seal.json").read_bytes())

    def content(name, key):
        b = decompress((base / name).read_bytes())
        ensure(meta[key]["sha256"] == sha256(b).hexdigest(), "Wrong member digest")
        return b.decode("ascii")

    weights = json.loads(content("models.json.gz", "models"))
    csvdata = csv.reader(StringIO(content("forecast.csv.gz", "forecasts")))
    header = next(csvdata)
    fields = ["mean"] + [s + "_" + k for s in SOURCES for k in ["emit", "native", "inclusive"]]
    ensure(header == ["segment", "lead", "issue_utc", "target_utc", *fields], "Prediction header")
    records = {}
    for h in LEADS:
        for p in SEGMENTS:
            ix = grid(p, h)
            arr = np.empty((len(ix), len(fields)))
            for i, t in enumerate(ix):
                r = next(csvdata)
                ensure(r[:4] == [p, str(h), when(p, t), when(p, t + h)], "Wrong schedule")
                arr[i] = r[4:]
            ensure(np.isfinite(arr).all(), "Non-finite prediction")
            records[p, h] = dict(zip(fields, arr.T))
    ensure(not next(csvdata, None), "Trailing rows")
    return values, weights, records


def training(train, q):
    h = q["lead"]
    ts = grid("train_a", h)
    y = train["MagNet"][ts + h]
    ensure(when("train_a", ts[-1] + h) == "1999-12-31T22:00:00Z", "Label close")
    ensure(float(y.mean()) == q["mean"], "Training mean")
    X = {k: inputs(train[k], ts) for k in BASE}
    gates = {k: np.isfinite(v).all(axis=1) for k, v in X.items()}
    same = gates["M45"] & gates["O"]
    ensure(
        q["eligible"] == {k: int(v.sum()) for k, v in gates.items()}
        and same.sum() == q["paired"]
        and not gates["M60"].any(),
        "Training gates",
    )
    ensure(len(q["models"]) == 8, "Model count")
    for name, m in q["models"].items():
        s, b = name.split("_")
        origin = {"PM": "M45", "PO": "O"}.get(s, s)
        ok = same if origin != s else gates[s] if b == "native" else np.ones(len(ts), bool)
        ensure(
            ok.sum() == m["issues"] >= 500
            and m["first"] == when("train_a", ts[ok][0])
            and m["last"] == when("train_a", ts[ok][-1])
            and m["last_key"] == when("train_a", ts[ok][-1] + h)
            and (m["membership"], m["x"], m["y"])
            == (hash_values(ts[ok]), hash_values(X[origin][ok]), hash_values(y[ok])),
            "Training membership or history",
        )


def verify(values, weights, forecasts):
    largest = n = issued = 0
    for q, h in zip(weights, LEADS, strict=True):
        ensure(q["lead"] == h, "Horizon")
        training(values["train_a"], q)
        stack = {
            k: np.vstack([inputs(values[p][k], grid(p, h)) for p in SEGMENTS])
            for k in ("M45", "M1", "O")
        }
        both = np.isfinite(stack["M45"] + stack["O"])
        predicted = {
            k: np.concatenate([forecasts[p, h][k] for p in SEGMENTS])
            for k in forecasts["test_a", h]
        }
        ensure((predicted["mean"] == q["mean"]).all(), "Default values")
        for s in SOURCES:
            channel = {"PM": "M45", "PO": "O", "MM": "M45", "MO": "O", "OM": "M45", "OO": "O"}.get(
                s, s
            )
            model = {"MM": "M45", "MO": "M45", "OM": "O", "OO": "O"}.get(s, s)
            x = stack[channel]
            if s in ("MM", "MO", "OM", "OO"):
                x = np.where(both, x, np.nan)
            gate = predicted[s + "_emit"]
            ensure(np.array_equal(gate, np.isfinite(x).all(axis=1)), "Changes in eligibility")
            issued += len(gate)
            for b in ("native", "inclusive"):
                fitted = channel if model in ("PM", "PO") and b == "inclusive" else model
                actual = evaluate(q["models"][fitted + "_" + b], x)
                d = max(abs(actual - predicted[s + "_" + b]))
                ensure(d < 1e-10, "Tree or input mismatch")
                n += len(actual)
                largest = max(d, largest)
        print("Checked", h, "hours", n, "cumulative numerical predictions", flush=True)
    return dict(
        fits=len(weights) * 8,
        stages=len(weights) * 8 * 80,
        go_no_go=issued,
        predictions=n,
        max_abs=float(largest),
    )


def route(p, h, source, task):
    target = grid(p, 72) + 72
    ix = target - h
    leads = np.full(len(ix), 0, dtype=np.int8)
    old = np.full(len(ix), np.nan)
    for k in reversed(LEADS):
        if k < h:
            continue
        keys = grid(p, k)
        take = np.searchsorted(keys, target - k)
        ensure(np.array_equal(keys[take] + k, target), "Target matching")
        f = task[p, k]
        usable = f[source + "_emit"][take] == 1
        old[usable] = f[source + "_native"][take][usable]
        leads[usable] = k
    for backup in BACKUPS:
        new = task[p, h]["mean" if backup == "mean" else source + "_" + backup][take]
        a = np.where(leads == h, old, new)
        b = np.where(np.isfinite(old), old, new)
        yield backup, leads, a, b


def replay(data, base, ledger):
    frozen = json.loads(ledger.read_bytes())
    ensure(frozen["forecast"] == filehash(base / "seal.json"), "Release link")
    history = iter(frozen["policies"])
    n = 0
    for p in SEGMENTS:
        for h in LEADS:
            for s in SOURCES:
                for b, k, x, y in route(p, h, s, data):
                    expect = [
                        p,
                        h,
                        s,
                        b,
                        int((k == 0).sum()),
                        int((k == h).sum()),
                        int((k > h).sum()),
                        hash_values(k),
                        hash_values(x),
                        hash_values(y),
                    ]
                    ensure(next(history) == expect, "Inconsistent routes")
                    n += len(k)
    ensure(not next(history, None) and n == frozen["rows"] == 1589949, "Route completeness")
    return n


def run(work, base, ledger, out):
    values, weights, data = read(work, base)
    info = verify(values, weights, data)
    info["paired_routes"] = replay(data, base, ledger)
    with out.open("xb") as f:
        f.write((json.dumps(dict(status="passed", **info), indent=2) + "\n").encode())
    return info


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("inputs", "models", "routes", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    a = p.parse_args()
    print(run(a.inputs, a.models, a.routes, a.out))
