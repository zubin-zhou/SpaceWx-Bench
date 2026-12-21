"""Verify private block statistics directly from fixed column numbers and sealed files."""

import sys
import json
import hashlib
from pathlib import Path
import numpy as np

p = Path(__file__).resolve().parents[1]
cache, reference, fits, file = map(Path, sys.argv[1:])
table = np.load(file, allow_pickle=False)
assert table.shape == (1232, 63)


def digest(f):
    return hashlib.sha256(f.read_bytes()).hexdigest()


def read(y):
    f = cache / f"omni2_{y}.dat"
    assert digest(f) == json.loads((p / "updates/refresh/years.json").read_bytes())[str(y)]
    return np.loadtxt(f, usecols=(40, 24, 23, 16, 8))


s = json.loads((p / "updates/refresh/data/panel/seals.json").read_bytes())
c = json.loads((p / "updates/models/data/fits.json").read_bytes())
years = [1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025]
for y in years:

    def previous(k):
        src = reference / k / str(y)
        seal = src / "sealed.json"
        assert digest(seal) == s[k + "/" + str(y)]
        f = src / "predictions.npy"
        assert (
            digest(f) == json.loads(seal.read_bytes())["artifacts"]["predictions.npy"]
        )
        return np.load(f)[:, [1, 6, 7, 8], 2:].astype(float)

    trees = previous("fitted")
    predictions = [
        trees[..., 1],
        trees[..., 0],
        np.mean([previous("trained" + i) for i in ("11", "37", "71")], 0),
    ]
    for m in ("grud", "carry", "tcn", "itrans"):
        files = [fits / f"{y}_{m}_{i}.npy" for i in (11, 37, 71)]
        assert all(digest(f) == c[f.stem]["prediction"] for f in files)
        predictions.append(np.mean([np.load(f)[:, :4, 2:] for f in files], 0))
    raw = read(y)
    x = np.vstack((read(y - 1)[-1], raw))
    totals = np.zeros((14, 11, 59))
    for i, v in enumerate(range(72, len(raw), 3)):
        hist = x[v - 72 : v - 48]
        d = int(hist[:, 0].min() <= -50)
        gaps = [
            int((w[:, 1:] == [9999, 999.9, 999.9, 999.9]).any())
            for w in (hist, x[v - 48 : v - 24])
        ]
        hit = raw[v - 24 : v, 0].min() <= -50
        start = any(
            raw[t, 0] <= -50 and raw[t - 24 : t, 0].min() > -50
            for t in range(v - 24, v)
        )
        loss = np.square(np.stack([a[i] for a in predictions]) - [start, hit])
        for k in [2 * d + gaps[0], 4 + 2 * d + gaps[1], 8 + int(hit) + int(start)]:
            totals[v // 672, k] += np.r_[1, start, hit, loss.ravel()]
    for b in range(14):
        for j in range(11):
            row = table[(years.index(y) * 14 + b) * 11 + j]
            np.testing.assert_array_equal(row[:4], [y, b, j // 4, j % 4])
            np.testing.assert_allclose(row[4:], totals[b, j], rtol=2e-11, atol=1e-11)
print(
    "Verified 1232 block cells from independent event and input windows", digest(file)
)
