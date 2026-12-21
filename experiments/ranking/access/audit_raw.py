"""Independent raw audit. No imports from calendar, model, scorer or derivation code."""

import csv, datetime as dt, hashlib, io, json, zipfile, argparse
from pathlib import Path
import numpy as np

BASE = Path(__file__).resolve().parent
REF = BASE.parent / "refresh"


def read(p):
    return json.loads(p.read_bytes())


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def demand(x, why):
    if not x:
        raise ValueError(why)


def public(folder, y):
    k, s = next(
        (k, s)
        for k, s in read(REF / "weights.json")["files"].items()
        if s["start"] <= y <= s["stop"]
    )
    path = folder / k
    demand(digest(path.read_bytes()) == s["sha256"], "pack")
    with zipfile.ZipFile(path) as z:
        return z.read(f"{y}/tabular/parameters.npz"), z.read(f"{y}/tabular/sealed.json")


def tree(z, params, view, event):
    p = view + "_" + event + "_"
    w = {k[len(p) :]: params[k] for k in params.files if k.startswith(p)}
    off = w["offsets"][:-1]
    idx = np.tile(off, (len(z), 1))
    for _ in range(18):
        i, j = np.nonzero(w["is_leaf"][idx] == 0)
        if not len(i):
            break
        v = idx[i, j]
        f = z[i, w["feature_idx"][v]]
        left = np.where(
            np.isnan(f), w["missing_go_to_left"][v], f <= w["num_threshold"][v]
        )
        idx[i, j] = off[j] + np.where(left, w["left"][v], w["right"][v])
    demand(np.all(w["is_leaf"][idx]), "tree")
    return 1 / (1 + np.exp(-w["base"] - w["value"][idx].sum(axis=1)))


def truth(src, v):
    active = src[:, 40] <= -50
    count = np.r_[0, np.cumsum(active)]
    h = v[:, None] + np.arange(-24, 0)
    onset = active[h] & (count[h] == count[h - 24])
    return np.column_stack(
        [src[v, 40], np.rint(src[v, 38] * 0.3) / 3, onset.any(1), active[h].any(1)]
    )


def project(probs, target):
    x = probs.copy()
    bad = x[:, 0] > x[:, 1]
    x[bad] = x[bad].mean(1)[:, None]
    diff = (x - target) ** 2 - (probs - target) ** 2
    demand((diff.sum(1) <= 1e-14).all(), "projection")
    return [len(x), int(bad.sum()), *diff.sum(0).tolist()]


def audit(cache, models, trained, data, loader=public):
    years = read(REF / "years.json")
    seals = read(REF / "data/panel/seals.json")
    with (data / "days.csv").open() as f:
        days = list(csv.reader(f))[1:]
    with (data / "patch.csv").open() as f:
        losses = {
            (int(y), int(b), m): [int(n), *map(float, s)]
            for y, b, m, n, *s in list(csv.reader(f))[1:]
        }
    report = {}
    pos = 0
    maxgap = 0.0
    for year in range(1974, 2026):
        b = (cache / f"omni2_{year}.dat").read_bytes()
        demand(digest(b) == years[str(year)], "source")
        now = np.loadtxt(io.BytesIO(b))
        demand(
            np.array_equal((now[:, 1] - 1) * 24 + now[:, 2], np.arange(len(now)))
            and (now[:, 0] == year).all(),
            "UT",
        )
        if year == 1974:
            last = now
            continue
        both = np.vstack([last[-120:], now])
        last = now
        v = np.arange(72, len(now), 3)
        yt = truth(both, v + 120)
        idx = v[::8] + 120
        old = both[(idx - 73)[:, None] + np.arange(24)][:, :, [40, 24, 23, 16, 8]]
        fresh = both[(idx - 49)[:, None] + np.arange(24)][:, :, [40, 24, 23, 16, 8]]
        for a in (old, fresh):
            a[a == [99999, 9999, 999.9, 999.9, 999.9]] = np.nan
        a = old.transpose(0, 2, 1)
        b = fresh.transpose(0, 2, 1)
        wk = np.isnan(b[:, 1:]).any((1, 2))
        ok = np.isnan(a[:, 1:]).any((1, 2))
        sig = np.stack(
            [(a[:, 0] <= -50).any(1), (a[:, 3] <= -10).any(1), ok, wk], axis=1
        )
        inp = [
            a.reshape(len(idx), -1),
            np.hstack(
                [
                    a[:, 0],
                    np.concatenate([a[:, 1:], b[:, 1:]], axis=2).reshape(len(a), -1),
                ]
            ),
            np.hstack([a[:, 0], b[:, 0], a[:, 1:].reshape(len(a), -1)]),
        ]
        buf, meta = loader(models, year)
        demand(
            digest(meta) == seals["fitted/" + str(year)]
            and digest(buf) == json.loads(meta)["artifacts"]["weights.npz"],
            "parameters",
        )
        with np.load(io.BytesIO(buf), allow_pickle=False) as p:
            o, w, d = [
                np.column_stack([tree(z, p, key, t) for t in ("entry", "occupancy")])
                for z, key in zip(inp, ("h48", "h48_24W", "h48_24D"))
            ]
        loss = lambda z: (z - yt[::8, 2:]) ** 2
        check = np.column_stack([loss(w) - loss(d), loss(o) - loss(w)])
        for i in range(len(idx)):
            row = days[pos]
            day = dt.date(year, 1, 4) + dt.timedelta(days=i)
            demand(
                row[0] == str(day)
                and list(map(int, row[1:5])) == sig[i].astype(int).tolist(),
                "day flags",
            )
            maxgap = max(
                maxgap, float(np.abs(check[i] - list(map(float, row[5:]))).max())
            )
            pos += 1
        if year < 2022:
            continue
        report[year] = {}
        fold = trained / f"fit{year}"
        seal = read(fold / "sealed.json")
        members = []
        for key, lock in zip(
            ["11", "37", "71", "mean"],
            [m["digest"] for m in seal["members"]] + [seal["mean"]],
        ):
            blob = (fold / (key + ".csv")).read_bytes()
            demand(digest(blob) == lock, "recorded predictions")
            rows = list(csv.reader(io.StringIO(blob.decode("ascii"))))[1:]
            demand(len(rows) == len(v), "grid")
            for h, r in zip(v, rows):

                def date(offset):
                    return (
                        dt.datetime(year, 1, 1) + dt.timedelta(hours=int(h) - offset)
                    ).strftime("%Y-%m-%dT%H:%M:%SZ")

                demand(
                    r[:5]
                    == [
                        "h48_24W",
                        date(0),
                        date(24),
                        date(26),
                        f"{year - 1}-12-05T00:00:00Z",
                    ],
                    "issue",
                )
            a = np.array([r[5:] for r in rows], float)
            if key == "mean":
                demand(np.array_equal(sum(members) / 3, a), "average")
            members.append(a)
            report[year][key] = project(a[:, 2:], yt[:, 2:])
            for j in np.unique(v // 672):
                at = v // 672 == j
                demand(
                    np.allclose(
                        losses[year, j, key],
                        [at.sum(), *((yt[at] - a[at]) ** 2).sum(0)],
                        atol=2e-10,
                        rtol=2e-12,
                    ),
                    "loss",
                )
    demand(
        pos == len(days) == 18475 and maxgap < 2e-12 and len(losses) == 224, "coverage"
    )
    return dict(
        days=pos,
        tree_difference_error=maxgap,
        patch_blocks=len(losses),
        projection=report,
    )


if __name__ == "__main__":
    q = argparse.ArgumentParser(description=__doc__)
    for name in ("cache", "models", "trained", "data"):
        q.add_argument("--" + name, type=Path, required=True)
    print(json.dumps(audit(**vars(q.parse_args())), indent=2))
