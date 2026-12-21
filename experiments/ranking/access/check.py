"""Recompute contrasts independently from released differences and block totals."""

import argparse, collections, csv, datetime, hashlib, json, math
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent


def demand(v, why):
    if not v:
        raise ValueError(why)


def same(a, b):
    demand(np.allclose(a, b, atol=1e-9, rtol=2e-9), str((a, b))[:168])


def rows(f):
    with f.open() as fp:
        return list(csv.DictReader(fp))


def band(samples, point, reported):
    risk = samples.std(axis=0, ddof=1)
    crit = np.quantile(np.max(abs(samples - point) / risk, axis=1), 0.95)
    same(
        np.array(
            [
                [
                    float(r[k])
                    for k in (
                        "estimate" if "estimate" in r else "delta",
                        "lower",
                        "upper",
                    )
                ]
                for r in reported
            ]
        ).T,
        np.stack([point, point - crit * risk, point + crit * risk]),
    )


def test(out):
    for item in (ROOT / "results").glob("*.csv"):
        demand(
            (out / item.name).read_bytes() == item.read_bytes(),
            "different " + item.name,
        )
    for path, h in json.loads((ROOT / "inputs.json").read_bytes()).items():
        demand(hashlib.sha256((ROOT / path).read_bytes()).hexdigest() == h, path)
    days = rows(ROOT / "data/days.csv")
    years = collections.defaultdict(list)
    for r in days:
        years[int(r["date"][:4])].append(r)
    measured = {}
    for key in ["Dst", "Bz", "observed"]:
        for yr, obs in years.items():
            k = {"Dst": "dst", "Bz": "bz", "observed": "fresh_gap"}[key]
            n = len(obs)
            flag = [i for i, x in enumerate(obs) if int(x[k])]
            cells = collections.defaultdict(lambda: [[], []])
            for row in obs:
                cells[row["date"][:7], row["old_gap"]][int(row[k])].append(
                    int(row["fresh_gap"])
                )
            sub = [(a, b) for a, b in cells.values() if a and b]
            count = sum(len(b) for a, b in sub)
            diff = math.fsum(sum(b) - len(b) * sum(a) / len(a) for a, b in sub)
            result = []
            for task in ("entry", "occupancy"):
                a = np.array([float(x["O_W_" + task]) for x in obs])
                b = math.fsum(float(x["W_D_" + task]) for x in obs)
                c = len(flag)
                baseline = math.fsum(a) * c / n
                # Check the direct roll sums by Fourier circular cross-correlation.
                corr = np.fft.ifft(
                    np.fft.fft(a) * np.conj(np.fft.fft([int(x[k]) for x in obs]))
                ).real
                bad = math.fsum(a[flag])
                same(corr[0], bad)
                same(corr.mean(), baseline)
                result.extend(
                    [
                        b,
                        b + bad,
                        b + baseline,
                        b + min(corr),
                        b + max(corr),
                        b + sum(sorted(a)[:c]),
                        b + sum(sorted(a, reverse=True)[:c]),
                        bad - baseline,
                    ]
                )
            measured[key, yr] = np.array([n, len(flag), count, diff, *result])
    bounds = {
        "all": range(1975, 2026),
        "early": range(1975, 1997),
        "late": range(1997, 2026),
    }
    periods = {**bounds, **{str(y): [y] for y in years}}
    for r in rows(out / "mechanisms.csv"):
        v = sum(measured[r["trigger"], y] for y in periods[r["period"]])
        a = 4 if r["task"] == "entry" else 12
        same(v[:2], list(map(int, [r["n"], r["k"]])))
        same(v[a : a + 8] * 1000 / v[0], [float(x) for x in list(r.values())[5:]])

    def stat(v):
        return np.stack(
            [
                100 * v[..., 3] / v[..., 2],
                1000 * v[..., 11] / v[..., 0],
                1000 * v[..., 19] / v[..., 0],
            ],
            axis=-1,
        ).reshape(-1, 6)

    for p, ys in bounds.items():
        cube = np.array([[measured[key, y] for key in ("Dst", "Bz")] for y in ys])
        for length in [1, 2]:
            groups = np.array(
                [cube[i : i + length].sum(axis=0) for i in range(0, len(ys), length)]
            )
            m = len(groups)
            idx = np.random.default_rng(61473 + length).integers(m, size=(10000, m))
            reps = np.zeros((10000, 2, cube.shape[2]))
            for j in range(m):
                reps += (idx == j).sum(1)[:, None, None] * groups[j]
            band(
                stat(reps),
                stat(cube.sum(0))[0],
                [
                    r
                    for r in rows(out / "bands.csv")
                    if r["period"] == p and int(r["years"]) == length
                ],
            )
    with np.load(
        ROOT.parent / "refresh/data/panel/losses.npz", allow_pickle=False
    ) as z:
        pos = json.loads((ROOT.parent / "refresh/data/panel/summary.json").read_text())[
            "names"
        ].index("h48_24W")
        costs = z["squares"][47:51, :, :3, pos]
        n = z["n"][47:51]
    patch = np.zeros((*n.shape, 4))
    for r in rows(ROOT / "data/patch.csv"):
        if r["model"] == "mean":
            patch[int(r["year"]) - 2022, int(r["block"])] = list(
                map(float, list(r.values())[4:])
            )

    def score(d):
        s = d[:, 1:].reshape(-1, 4, 4) / d[:, 0, None, None]
        s[:, :, :2] = np.sqrt(s[:, :, :2])
        return (s[:, 3:] - s[:, :3]).reshape(-1, 12)

    raw = np.concatenate([n[..., None], costs.reshape(4, 14, 12), patch], axis=2)
    for length in [1, 2]:
        rng = np.random.default_rng(141323)
        samples = np.zeros((10000, 17))
        for a in raw:
            z = a.reshape(-1, length, 17).sum(axis=1)
            z = z[z[:, 0] > 0]
            samples += z[rng.integers(len(z), size=(10000, len(z)))].sum(1)
        band(
            score(samples),
            score(raw.sum((0, 1))[None])[0],
            [r for r in rows(out / "paired.csv") if int(r["days"]) == 28 * length],
        )
    print("PASS | 324 scenarios | 36 activity bands | 24 model bands | all tables")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path, nargs="?", default=ROOT / "results")
    test(p.parse_args().out)
