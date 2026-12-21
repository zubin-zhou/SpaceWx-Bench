"""Train the fixed D6 design from the isolated splits, or just apply saved coefficients."""
import os

for name in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[name] = "1"

from argparse import ArgumentParser
from datetime import datetime, timedelta
from pathlib import Path
import sys

import numpy as np

from locked import (
    CURVE, HEADER, HERE, HISTORY, KEY, LEADS, OBS, OLDER, PLAN, YEARS,
    load, must, read, save, sha, verify, write, yearly_boundary,
)

VIEWS = "4e92e3188e713c215672f86183c3d2308812bb987ba820d1cff2e148c1d7471a"
PENALTY = 10.0
MODELS = ("L", "L_plus", "H", "H_plus", "P", "P_plus", "S", "S_plus",
          "H_copy", "P_copy", "H_innovation", "P_innovation")
ORDER = tuple(f"{y}-{h}" for y in YEARS for h in LEADS)


def columns(tag, lead):
    old = OLDER[:{21: 2, 45: 1, 69: 0}[lead]]
    keys = {"L": (), "H": HISTORY, "P": HISTORY+old, "S": HISTORY+old+CURVE}[tag[0]]
    use = ["x"]
    for key in keys:
        use += [key, key+"_absent"]
    if tag.endswith("_plus"):
        use.append("step")
    elif tag.endswith("_copy"):
        use.append("duplicate")
    return use


def matrix(rows, names):
    return np.array([[int(r["x" if k == "duplicate" else k]) for k in names]
                     for r in rows], dtype=np.float64)


def check_row(r, year, h, train):
    t, d = r["target_utc"], r["decision_utc"]
    cut = yearly_boundary(year)
    must(tuple(r) == (HEADER+OBS if train else HEADER) and int(r["lead"]) == h, "Schema")
    must(datetime.fromisoformat(t)-datetime.fromisoformat(d) == timedelta(hours=h), "Lead")
    must(r["latest_release"] <= d and d < t and r["pair"] in ("0", "1"), "Availability")
    if train:
        must("2023-01-01" <= t < r["label_release"] < cut and r["pair"] == "1", "Training leak")
    else:
        must(d > cut and t[:4] == str(year), "Test keys")


def problem(path, key, digest, learn):
    config = load(verify(path/"fold.json", digest))
    y, h = config["year"], config["lead"]
    must(f"{y}-{h}" == key and config["cutoff"] == yearly_boundary(y), "Fold lock")

    def get(group):
        rows = list(read(verify(path/(group+".csv"), config[group+"_sha"])))
        must(len(rows) == config[group], "Truncated views")
        at = ""
        for r in rows:
            check_row(r, y, h, group == "train")
            must(r["target_utc"] > at, "Duplicate or unordered target")
            at = r["target_utc"]
        return rows

    test = get("test")
    train = get("train") if learn else []
    return train, test, config


def parameters(train, label, h):
    from sklearn.linear_model import Ridge
    from sklearn.preprocessing import StandardScaler

    names = columns(label, h)
    raw = matrix(train, names)
    varying = np.ptp(raw, axis=0) > 0
    raw = np.ascontiguousarray(raw[:, varying])
    cols = [k for k, ok in zip(names, varying, strict=True) if ok]
    scaler = StandardScaler()
    x = scaler.fit_transform(raw)
    y = np.array([int(t["observed"])-int(t["x"]) for t in train], dtype=float)
    base = Ridge(alpha=PENALTY, solver="cholesky").fit(x, y)
    model = dict(names=cols, mean=scaler.mean_.tolist(), scale=scaler.scale_.tolist(),
                 intercept=float(base.intercept_), coef=base.coef_.tolist())
    if label.endswith("_innovation"):
        # Only the training span enters this projection. No fitting on the test design.
        f = matrix(train, ["step"]).ravel()
        u = np.column_stack([np.ones(len(train)), x])
        beta, _, rank, _ = np.linalg.lstsq(u, f, rcond=1e-10)
        r = f-u@beta
        spread = r.std()
        must(spread > 1e-10, "No innovation on the training span")
        z = (r-r.mean())/spread
        must(np.max(np.abs(z@u)) < 1e-7, "Nonorthogonal innovation")
        slope = float(z@(y-base.predict(x))/(z@z+PENALTY))
        model["innovation"] = dict(proj=beta.tolist(), rank=int(rank), center=float(r.mean()),
                                   scale=float(spread), slope=slope)
    return model


def predict(test, m):
    a = (matrix(test, m["names"]) - m["mean"]) / m["scale"]
    result = matrix(test, ["x"]).ravel()+m["intercept"]+a@m["coef"]
    if "innovation" in m:
        u = m["innovation"]
        delta = matrix(test, ["step"]).ravel()-np.column_stack([np.ones(len(test)), a])@u["proj"]
        result += (delta-u["center"])*u["slope"]/u["scale"]
    must(np.isfinite(result).all(), "Forecast")
    return result


def issue(test, models, h):
    must(set(models) == set(MODELS), "Incomplete model panel")
    result = []
    for r in test:
        x, step = int(r["x"]), int(r["step"])
        result.append({k:r[k] for k in KEY} | dict(x=x, f=x+step, half=x+step/2))
    for tag in MODELS:
        m = models[tag]
        must(set(m["names"]) <= set(columns(tag, h)), "Unapproved feature")
        values = predict(test, m)
        for r, f, v in zip(test, result, values, strict=True):
            f[tag] = float(v if r["pair"] == "1" else f["x"])
    if h == 69:
        for k in ("", "_plus", "_copy", "_innovation"):
            must(models["P"+k] == models["H"+k], "No earlier RSGA at 69 h")
    return result


def run(views, dest, frozen=None):
    verify(HERE/"protocol.md", PLAN)
    proof = load(verify(views/"views.json", VIEWS))
    must(proof["plan"] == PLAN and set(proof["folds"]) == set(ORDER), "Unexpected views")
    out, spec, support = [], {}, {}
    learning = frozen is None
    if learning:
        import sklearn
        import scipy
    else:
        retained = load(frozen)
        must(set(retained) == set(ORDER), "Missing fold")
    dest.mkdir(exist_ok=False, parents=True)
    for tag in ORDER:
        train, test, info = problem(views/tag, tag, proof["folds"][tag], learning)
        h = info["lead"]
        models = ({k:parameters(train, k, h) for k in MODELS} if learning else retained[tag])
        out.extend(issue(test, models, h))
        spec[tag], support[tag] = models, info
        print(tag, info["train"], len(test), flush=True)
    out.sort(key=lambda r: (r["target_utc"], int(r["lead"])))
    must(write(dest/"predictions.csv", out) == 3012, "Schedule")
    save(dest/"estimates.json", spec)
    save(dest/"folds.json", support)
    seal = dict(plan=PLAN, views=VIEWS, rows=len(out), models=len(MODELS),
                fits=learning, python=sys.version.split()[0], numpy=np.__version__,
                code={f:sha(HERE/f) for f in ("locked.py", "estimate.py", "supply.py")},
                files={f:sha(dest/f) for f in ("folds.json", "predictions.csv", "estimates.json")})
    if learning:
        seal.update(scipy=scipy.__version__, sklearn=sklearn.__version__)
    save(dest/"seal.json", seal)
    print("Sealed", sha(dest/"seal.json"), seal["files"]["predictions.csv"])


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("views", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--apply", type=Path, help="Use estimates.json without refitting or reading train.csv")
    args = p.parse_args()
    run(args.views, args.out, args.apply)
