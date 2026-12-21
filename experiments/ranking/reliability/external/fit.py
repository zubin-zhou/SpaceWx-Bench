"""Postprocessors. Never access test labels in the prediction step."""

import csv, json, hashlib
from pathlib import Path
from datetime import date
import numpy as np


def read(f):
    with open(f, encoding="utf8") as stream:
        return list(csv.DictReader(stream))


def features(rows):
    vals = np.array([[float(r["x" + str(i)]) for i in range(3)] for r in rows])
    lead = np.array([int(r["lead"]) for r in rows])
    dates = [
        date.fromisoformat(r["target"][:10] if "-" in r["target"] else r["target"][:8])
        for r in rows
    ]
    theta = np.array([d.timetuple().tm_yday for d in dates]) * 2 * np.pi / 365.25
    out = []
    for mask in range(7):
        alive = [i for i in range(3) if not (mask >> i) & 1]
        u = vals[:, alive]
        x = u[:, 0]
        a = [
            x,
            lead,
            np.full(len(rows), alive[0]),
            np.full(len(rows), len(alive)),
            u.mean(1) - x,
            np.ptp(u, axis=1),
            x - u[:, -1],
            np.cos(theta),
            np.sin(theta),
        ]
        if rows[0]["lane"] == "ny":
            w = np.array([d.weekday() for d in dates]) * 2 * np.pi / 7
            a += [np.cos(w), np.sin(w)]
        out.append(np.column_stack(a))
    return np.stack(out)


def learn(train, test):
    x = features(train)
    u = features(test)
    x = x.reshape(-1, x.shape[-1])
    z = u.reshape(-1, u.shape[-1])
    target = np.tile([float(r["y"]) for r in train], 7) - x[:, 0]
    mu = x.mean(0)
    std = x.std(0)
    std[std < 1e-9] = 1
    f = (x - mu) / std
    beta = np.linalg.solve(
        f.T @ f + 10 * np.eye(f.shape[1]), f.T @ (target - target.mean())
    )
    ridge = target.mean() + ((z - mu) / std) @ beta
    tr = np.zeros(len(x))
    te = np.zeros(len(z))

    def branch(ix, jx, level):
        if level < 2 and len(ix) >= 60:
            best = 0
            split = None
            for col in range(x.shape[1]):
                t = x[ix, col]
                cuts = np.unique(np.quantile(t, np.arange(1, 20) / 20))
                if t.max() == t.min():
                    continue
                buckets = np.searchsorted(cuts, t, side="left")
                n = np.bincount(buckets, minlength=len(cuts) + 1).cumsum()[:-1]
                s = np.bincount(
                    buckets, weights=res[ix], minlength=len(cuts) + 1
                ).cumsum()[:-1]
                gain = np.where(
                    (n >= 30) & (len(ix) - n >= 30),
                    (s - n * res[ix].mean()) ** 2
                    * len(ix)
                    / np.maximum(1, n * (len(ix) - n)),
                    0,
                )
                k = gain.argmax()
                if gain[k] > best:
                    best = gain[k]
                    split = col, cuts[k]
            if split is not None:
                col, cut = split
                l = x[ix, col] <= cut
                r = z[jx, col] <= cut
                branch(ix[l], jx[r], level + 1)
                branch(ix[~l], jx[~r], level + 1)
                return
        delta = 0.1 * res[ix].mean()
        tr[ix] += delta
        te[jx] += delta

    for _ in range(32):
        res = target - tr
        branch(np.arange(len(x)), np.arange(len(z)), 0)
    first = z[:, 0]
    return np.maximum(
        0, np.stack([first, first + z[:, 4], first + ridge, first + te], axis=1)
    ).reshape(7, len(test), 4)


if __name__ == "__main__":
    manifest = []
    for task, start in [("NY", 2010), ("EP", 2019)]:
        info = read(task + "-coverage.csv")
        data = read(task + ".csv")
        for y in range(start, start + 6):
            years = [
                r["year"]
                for r in info
                if int(r["year"]) <= y - 2
                and r["last"] < str(y) + "-01-01"
                and int(r["used"]) >= 100
                and r.get("complete", "1") == "1"
            ][-2:]
            train = [r for r in data if r["year"] in years]
            test = [
                {k: v for k, v in r.items() if k != "y"}
                for r in data
                if int(r["year"]) == y
            ]
            record = dict(
                task=task, year=y, training=years, n=len(train), test=len(test)
            )
            if (
                train
                and len(test) >= 100
                and next(r for r in info if int(r["year"]) == y).get("complete", "1")
                == "1"
            ):
                arr = learn(train, test)
                assert np.isfinite(arr).all()
                file = Path(f"{task}{y}.npy")
                np.save(file, arr, allow_pickle=False)
                record["hash"] = hashlib.sha256(file.read_bytes()).hexdigest()
            print(record, flush=True)
            manifest.append(record)
    Path("models.json").write_text(json.dumps(manifest, indent=2))
