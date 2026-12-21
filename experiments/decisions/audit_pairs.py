"""Direct bootstrap by sampled block indices, including case-count denominators."""

from pathlib import Path
import csv
import sys
import numpy as np

here = Path(__file__).resolve().parent


def read(f):
    with f.open() as src:
        return list(csv.DictReader(src))


def check(folder):
    data = here / "data"
    groups = {(r["period"], r["group"]): r for r in read(data / "groups.csv")}
    b = read(data / "blocks.csv")
    tab = read(folder / "contrast.csv")
    scores = {
        (r["period"], r["first"], r["contrast"][0], r["outcome"]): float(r["point"])
        for r in read(here.parent / "updates/models/results/bands.csv")
        if r["family"] == "updates" and r["contrast"] in ("D-B", "W-B")
    }
    pooled = {}
    for r in read(here.parent / "updates/models/data/scores.csv"):
        if r["member"] != "service" or r["view"] not in ("O", "D", "W", "B"):
            continue
        k = int(r["year"]), int(r["block"]), r["service"], r["view"]
        pooled[k] = np.array([float(r["n"]), float(r["entry"]), float(r["presence"])])

    def uid(r):
        return (r["period"], r["service"], r["single"])

    by = {}
    for r in tab:
        p, m, s = uid(r)
        fam, g = r["family"], r["group"]
        base = int(p[:4])
        if g == "all":
            ab = []
            for y in range(base, base + 4):
                for j in range(14):
                    old, v, both = [pooled[y, j, m, h] for h in ("O", s, "B")]
                    ab.append([old[0], *(v - both)[1:], *old[1:]])
            if fam == "absolute":
                for e in ["presence", "entry"]:
                    assert abs(float(r[e + "_gain"]) - scores[p, m, s, e]) < 6e-9
                by[uid(r)] = float(r["difference"])
        else:
            ab = [
                [
                    float(z["n"]),
                    float(z[m + "_" + s + "_E"]),
                    float(z[m + "_" + s + "_P"]),
                    0,
                    0,
                ]
                for z in b
                if z["group"] == g and z["period"] == p
            ]
            assert int(groups[p, g]["n"]) == int(r["n"])
        a = np.array(ab)
        assert (
            len(a) == 56
            and int(a[:, 0].sum()) == int(r["n"])
            and np.count_nonzero(a[:, 0]) == int(r["blocks"])
        )
        r["stats"] = a
    for length in (28, 56):
        k = 392 // length
        ids = np.random.default_rng(19932025 + length).integers(k, size=(10000, 4, k))
        draws = (ids + np.arange(4)[None, :, None] * k).reshape(10000, -1)
        perm = np.random.default_rng(731).permutation(len(draws))
        for name in ("absolute", "relative", "stratum"):
            family = [r for r in tab if r["family"] == name]
            boot = []
            for p in ("1993-1996", "2022-2025"):
                rows = [r for r in family if r["period"] == p]
                stats = np.stack([r["stats"] for r in rows], 1)
                chunks = stats.reshape(4 * k, -1, len(rows), 5).sum(1)
                sums = np.concatenate(
                    [chunks[z].sum(1) for z in np.array_split(draws, 100)]
                )
                years = stats.reshape(4, 14, len(rows), 5).sum(1)
                total = years.sum(0, keepdims=True)
                sums = np.concatenate(
                    [total, total - years, sums if p.startswith("19") else sums[perm]]
                )
                denom = sums[:, :, 0:1]
                if name == "relative":
                    gain = 100 * sums[:, :, 1:3] / sums[:, :, 3:]
                else:
                    gain = 1000 * sums[:, :, 1:3] / np.maximum(denom, 1)
                diff = gain[:, :, 1] - gain[:, :, 0]
                for i, r in enumerate(rows):
                    expected = [
                        float(r[f])
                        for f in (
                            "entry_gain",
                            "presence_gain",
                            "difference",
                            "delete_min",
                            "delete_max",
                        )
                    ]
                    np.testing.assert_allclose(
                        expected,
                        [*gain[0, i], diff[0, i], min(diff[1:5, i]), max(diff[1:5, i])],
                        atol=6e-9,
                        rtol=0,
                    )
                    if r["lo28"]:
                        assert denom[:, i].min() > 0 and int(r["blocks"]) >= 20
                        boot.append((r, diff[:, i]))
                    else:
                        assert int(r["blocks"]) < 20 and not r["lo56"]
            z = np.stack([d for r, d in boot])
            std = z[:, 5:].std(1, ddof=1)
            maxima = np.max(abs(z[:, 5:] - z[:, :1]) / std[:, None], axis=0)
            width = np.percentile(maxima, 95) * std
            for (r, d), w in zip(boot, width):
                np.testing.assert_allclose(
                    [float(r[u + str(length)]) for u in ("lo", "hi")],
                    [d[0] - w, d[0] + w],
                    rtol=0,
                    atol=6e-9,
                )
    for r in read(folder / "parts.csv"):
        np.testing.assert_allclose(
            sum(float(r[x]) for x in ("none", "presence_without_entry", "entry")),
            by[uid(r)],
            atol=3e-8,
        )
    for r in read(folder / "better.csv"):
        a = [
            min(scores[r["period"], r["service"], s, e] for s in "DW")
            for e in ["presence", "entry"]
        ]
        np.testing.assert_allclose(a[0] - a[1], float(r["difference"]), atol=7e-9)
    assert len(tab) == 280 and len(by) == 28
    print(
        "Independent sampled-index checks passed for 280 contrasts, two block lengths, deletions and decompositions."
    )


if __name__ == "__main__":
    check(Path(sys.argv[1]))
