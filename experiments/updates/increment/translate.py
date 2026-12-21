"""Fit a fixed-offset sensitivity on the saved folds. No target-year labels required."""
from argparse import ArgumentParser
from pathlib import Path
import sys

import numpy as np

from estimate import ORDER, PENALTY, VIEWS, columns, parameters, predict, problem
from locked import HERE, KEY, PLAN, load, must, save, sha, verify, write

NOTE = "99ee6165fa5379b29bfd95f463618adf9d1cba7c5584688d802f64d3ad290747"
OLD = {"G":"H", "G_plus":"H_plus", "Q":"P", "Q_plus":"P_plus"}


def restricted(train, old, lead):
    # A constant x removes it from the design. Move the target by the same amount,
    # preserving training changes exactly. Every other column is already relative.
    fixed = [{**r, "x":"0", "observed":str(int(r["observed"])-int(r["x"]))} for r in train]
    obj = parameters(fixed, old, lead)
    must("x" not in obj["names"] and set(obj["names"]) <= set(columns(old, lead)), "Fixed offset")
    return obj


def forecasts(test, objects):
    out = [{k:r[k] for k in KEY} for r in test]
    must(set(objects) == set(OLD), "Sensitivity panel")
    for a in OLD:
        must("x" not in objects[a]["names"], "Level dependence")
        y = predict(test, objects[a])
        for delta in (-37, 100):
            moved = [{**r, "x":str(int(r["x"])+delta)} for r in test]
            err = predict(moved, objects[a])-y-delta
            must(np.max(np.abs(err)) < 1e-9, "Translation check")
        for item, row, val in zip(out, test, y, strict=True):
            item[a] = float(val if row["pair"] == "1" else row["x"])
    return out


def run(views, dest):
    from threadpoolctl import threadpool_limits
    import sklearn
    import scipy
    verify(HERE/"protocol.md", PLAN)
    verify(HERE/"stability.md", NOTE)
    proof = load(verify(views/"views.json", VIEWS))
    dest.mkdir(exist_ok=False, parents=True)
    estimates, rows = {}, []
    with threadpool_limits(limits=1):
        for tag in ORDER:
            train, test, cfg = problem(views/tag, tag, proof["folds"][tag], True)
            m = {k:restricted(train, v, cfg["lead"]) for k, v in OLD.items()}
            estimates[tag] = m
            rows.extend(forecasts(test, m))
            print(tag, len(train), len(test), flush=True)
    rows.sort(key=lambda r:(r["target_utc"], int(r["lead"])))
    must(write(dest/"translated.csv", rows) == 3012, "Schedule")
    save(dest/"offsets.json", estimates)
    proof = dict(stability=NOTE, plan=PLAN, views=VIEWS, penalty=PENALTY, keys=len(rows),
                 python=sys.version.split()[0], scipy=scipy.__version__, numpy=np.__version__,
                 sklearn=sklearn.__version__, translations=[-37, 100],
                 program={s:sha(HERE/s) for s in ("estimate.py", "translate.py", "locked.py")},
                 results={s:sha(dest/s) for s in ("translated.csv", "offsets.json")})
    save(dest/"offset_seal.json", proof)
    print("Sealed", sha(dest/"offset_seal.json"), proof["results"]["translated.csv"])


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("views", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    run(a.views, a.out)
