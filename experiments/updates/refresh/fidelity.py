"""Compare reconstruction to the distributed summaries, including adverse differences."""

import csv
from pathlib import Path
import argparse
import numpy as np

from acquire import need, sha, save
from audit_weights import TOL


def natural(values, n):
    ok = n > 0
    v = values[ok] / n[ok, None, None, None]
    v[..., :2] = np.sqrt(v[..., :2])
    return v


def diagnostics(a, b):
    need(
        a.shape == b.shape and a.dtype == b.dtype and np.isfinite(a).all() and np.isfinite(b).all(),
        "Nonconformable inputs",
    )
    gap = np.abs(a - b)
    return dict(
        size=a.size,
        different=int(np.count_nonzero(gap)),
        max_abs=float(gap.max()),
        mean_abs=float(gap.mean()),
    )


def cube(folder):
    with (folder / "policy/choices.csv").open(newline="", encoding="ascii") as f:
        rows = list(csv.DictReader(f))
    return [
        tuple(
            row[k] for k in ("year", "old", "new", "learner", "complete", "through_utc", "support")
        )
        for row in rows
    ], np.array([[float(row[k]) for k in ("state", "pooled")] for row in rows])


def compare(reference, built, out, pretrained=False):
    need(
        sha(reference / "panel/clocks.json") == sha(built / "panel/clocks.json"),
        "Input dates or values changed",
    )
    need(
        sha(reference / "resilience/training.csv") == sha(built / "resilience/training.csv"),
        "Training masks changed",
    )
    files = [
        "panel/losses.npz",
        "diagnostics/diagnostics.npz",
        "resilience/resilience.npz",
        "transfer/segments.npz",
        "families/families.npz",
    ]
    result = {}
    bounds = {}
    for file in files:
        with (
            np.load(reference / file, allow_pickle=False) as p,
            np.load(built / file, allow_pickle=False) as q,
        ):
            need(set(p.files) == set(q.files), "Array names")
            result[file] = {}
            for name in p.files:
                x, y = p[name], q[name]
                info = diagnostics(x, y)
                if x.dtype.kind in "iu":
                    need(info["different"] == 0, file + " counts " + name)
                result[file][name] = info
                if name == "squares" or name.endswith("_loss") or name == "loss":
                    counts = "n" if name in ("loss", "squares") else name[:-4] + "n"
                    if "diagnostics" in file:
                        n = p["hidden"][:, :, 0, 0]
                    else:
                        n = p[counts]
                    if name == "squares":
                        diff = np.abs(natural(x, n) - natural(y, n))
                    else:

                        def scoring(z):
                            nb = n.reshape((*n.shape, *([1] * (z.ndim - 2))))
                            val = z / np.maximum(nb, 1)
                            val[..., :2] = np.sqrt(val[..., :2])
                            return val

                        diff = np.abs(scoring(x) - scoring(y))
                    limit = diff.reshape((-1, 4)).max(0)
                    bounds[file + "/" + name] = limit.tolist()
    g, m = cube(reference)
    h, n = cube(built)
    need(g == h and len(g) == 846, "Policy histories")
    shift = diagnostics(m, n)
    within = all(np.all(np.array(v) <= TOL * np.array([1, 1, 2, 2])) for v in bounds.values())
    save(
        out,
        dict(
            arrays=result,
            decision_probabilities=shift,
            block_score_max=bounds,
            pretrained=pretrained,
            tolerance_passed=within,
            limit=(TOL * np.array([1, 1, 2, 2])).tolist(),
        ),
    )
    if pretrained:
        need(within, "Predictions exceed published numeric tolerance")
    print(
        "Block score differences, Dst / Kp / entry / occupancy",
        np.max(list(bounds.values()), axis=0),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("reference", "built", "out"):
        p.add_argument(k, type=Path)
    p.add_argument("--pretrained", action="store_true")
    a = p.parse_args()
    compare(a.reference, a.built, a.out, a.pretrained)
