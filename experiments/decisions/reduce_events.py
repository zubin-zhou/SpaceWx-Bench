"""Private reduction. Pass cache, reference, fits and a new output path."""

import csv
import json
import sys
from pathlib import Path
import numpy as np

base = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(base / "updates/refresh"))
import entrant as e
from aggregate import average
from windows import NAMES, SEEDS, grid, hour, labels, sha

cache, ref, fits, out = map(Path, sys.argv[1:])
models = "tree linear attention grud carry tcn itrans".split()
ids = [NAMES.index(s) for s in ("h48", "h48_24D", "h48_24W", "h48_24B")]
cert = json.loads((base / "updates/models/data/fits.json").read_bytes())
seals = json.loads((e.PANEL / "seals.json").read_bytes())
gold = {}
with (base / "updates/models/data/scores.csv").open() as f:
    for y, b, m, k, v, n, _, _, _, le, lp in list(csv.reader(f))[1:]:
        if k == "service" and v in "ODWB":
            gold[int(y), int(b), m, v] = [int(n), float(le), float(lp)]
cells = []
for y in (1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025):
    seal = {}
    a = average(ref, ref, y, e.clock(y), seal)
    assert len(seal) == 4 and all(seals[k] == v for k, v in seal.items())
    forecasts = [a[:, i, ids, 2:] for i in range(3)]
    for m in models[3:]:
        members = []
        for s in SEEDS:
            key = f"{y}_{m}_{s}"
            f = fits / (key + ".npy")
            assert sha(f) == cert[key]["prediction"]
            members.append(np.load(f, allow_pickle=False)[:, :4, 2:])
        forecasts.append(sum(members) / 3)
    v = grid(y)[1] - hour(y)
    x = np.stack([row for _, row in e.scheduled(cache, y, "h48_24B")])
    raw = e.unpack(e.yearly(cache, y), y, True)
    truth = labels(raw[:, :5], raw[:, 5], v)[:, 2:]
    assert np.isfinite(x[:, 0, 24:48]).all()
    flag = 2 * (x[:, 0, 24:48] <= -50).any(1)
    groups = [flag + np.isnan(x[:, 1:, s : s + 24]).any((1, 2)) for s in (24, 48)]
    groups.append(truth.sum(1).astype(int))
    losses = (np.stack(forecasts, axis=1) - truth[:, None, None, :]) ** 2
    for b in range(14):
        block = v // 672 == b
        total = losses[block].sum(0)
        for i, m in enumerate(models):
            for j, view in enumerate("ODWB"):
                np.testing.assert_allclose(
                    [block.sum(), *total[i, j]],
                    gold.pop((y, b, m, view)),
                    rtol=2e-11,
                    atol=1e-11,
                )
        for g, code in enumerate(groups):
            for k in range(3 if g == 2 else 4):
                ix = block & (code == k)
                cells.append(
                    [
                        y,
                        b,
                        g,
                        k,
                        ix.sum(),
                        *truth[ix].sum(0),
                        *losses[ix].sum(0).ravel(),
                    ]
                )
assert not gold
with out.open("xb") as f:
    np.save(f, np.array(cells), allow_pickle=False)
print("All 3136 service blocks tied to public scores.", len(cells), sha(out))
