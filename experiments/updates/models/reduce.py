"""Build 28-day sufficient statistics from sealed predictions, preserving tails."""

import argparse, csv, sys
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "refresh"))
import entrant as e
from aggregate import average
from windows import check, SEEDS, read, save, sha, grid, hour, NAMES, labels

YEARS = (1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025)
SERVICES = ("tree", "linear", "attention", "grud", "carry", "tcn", "itrans")
NAMES4 = [NAMES.index(k) for k in ["h48", "h48_24D", "h48_24W", "h48_24B"]]
KEYS = ["year", "block", "service"]
HEAD1 = KEYS + ["member", "view", "n", "violations", "Dst", "Kp", "entry", "presence"]
HEAD2 = KEYS + [
    "days",
    "gaps",
    "dst",
    "bz",
    "allE",
    "allP",
    "dstE",
    "dstP",
    "bzE",
    "bzP",
]


def seal(folder):
    lock = read(ROOT / "lock.json")
    check(lock["design"] == sha(ROOT / "PLAN.md"), "plan")
    for k, v in lock["refresh"].items():
        check(sha(e.HERE / k) == v, k)
    index = {}
    for y in YEARS:
        for sd in SEEDS:
            rng = np.random.default_rng(sd)
            n = e.clock(y)["n_fit"]
            expect = [
                e.array_id(
                    np.stack([rng.permutation(n), rng.integers(4, size=n)]), "<i8"
                )
                for _ in range(12)
            ]
            for m in SERVICES[3:]:
                key = f"{y}_{m}_{sd}"
                a = read(folder / (key + ".json"))
                check(
                    [
                        a[k]
                        for k in (
                            "year",
                            "method",
                            "seed",
                            "train",
                            "test",
                            "schedule",
                            "lock",
                            "code",
                        )
                    ]
                    == [
                        y,
                        m,
                        sd,
                        n,
                        e.clock(y)["n_test"],
                        expect,
                        sha(ROOT / "lock.json"),
                        sha(ROOT / "train.py"),
                    ],
                    key,
                )
                for ext, name in [("npy", "prediction"), ("npz", "weights")]:
                    check(sha(folder / (key + "." + ext)) == a[name], name)
                check(len(a["loss"]) == 12 and np.isfinite(a["loss"]).all(), "training")
                index[key] = a
    return index


def generate(args):
    index = seal(args.fits)
    args.out.mkdir()
    save(args.out / "fits.json", index)
    old = read(e.PANEL / "seals.json")
    gold = np.load(e.PANEL / "losses.npz", allow_pickle=False)["squares"]
    a, b = [HEAD1], [HEAD2]
    for y in YEARS:
        cal = e.clock(y)
        v = grid(y)[1] - hour(y)
        blocks = v // 672
        midnight = v % 24 == 0
        x = np.stack([z for _, z in e.scheduled(args.cache, y, "h48_24B")])
        flags = [(x[:, 0, 24:48] <= -50).any(1), (x[:, 3, 24:48] <= -10).any(1)]
        gap = np.isnan(x[:, 1:, 48:]).any((1, 2))
        raw = e.unpack(e.yearly(args.cache, y), y, True)
        truth = labels(raw[:, :5], raw[:, 5], v)
        rows = {}
        if args.reference:
            seals = {}
            f = average(args.reference, args.reference, y, cal, seals)
            check(
                len(seals) == 4 and all(old[k] == d for k, d in seals.items()),
                "reference",
            )
            for i, m in enumerate(SERVICES[:3]):
                rows[m] = {"service": f[:, i, NAMES4, :]}
        else:
            for lines, name in [(a, "scores"), (b, "delay")]:
                with (ROOT / "data" / (name + ".csv")).open() as file:
                    for r in list(csv.reader(file))[1:]:
                        if int(r[0]) == y and r[2] in SERVICES[:3]:
                            lines.append(r)
        for m in SERVICES[3:]:
            members = {
                str(s): np.load(args.fits / f"{y}_{m}_{s}.npy", allow_pickle=False)
                for s in SEEDS
            }
            rows[m] = {"service": sum(members.values()) / 3, **members}
        for m, allpred in rows.items():
            for seed, p in allpred.items():
                check(
                    p.shape == (len(v), 4 + int(m in SERVICES[3:]), 4)
                    and np.isfinite(p).all()
                    and (p[:, :, 2:] >= 0).all()
                    and (p[:, :, 2:] <= 1).all(),
                    "prediction",
                )
                sq = (p - truth[:, None, :]) ** 2
                for i in range(14):
                    ix = blocks == i
                    sums = sq[ix].sum(0)
                    if m in SERVICES[:3]:
                        np.testing.assert_allclose(
                            sums,
                            gold[y - 1975, i, SERVICES.index(m), NAMES4, :],
                            rtol=2e-12,
                            atol=1e-12,
                        )
                    for j, ss in enumerate(sums):
                        bad = (p[ix, j, 2] > p[ix, j, 3]).sum()
                        a.append(
                            [y, i, m, seed, "ODWBG"[j], ix.sum(), bad, *ss.tolist()]
                        )
                    if seed == "service":
                        sub = ix & midnight
                        loss = sq[:, 0, 2:] - sq[:, 2, 2:]
                        b.append(
                            [
                                y,
                                i,
                                m,
                                sub.sum(),
                                gap[sub].sum(),
                                *[t[sub].sum() for t in flags],
                                *loss[sub].sum(0).tolist(),
                                *loss[sub & flags[0]].sum(0).tolist(),
                                *loss[sub & flags[1]].sum(0).tolist(),
                            ]
                        )
    for rows, name in [(a, "scores"), (b, "delay")]:
        with (args.out / (name + ".csv")).open("x", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(rows)
    print(len(index), len(a) - 1, len(b) - 1)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("cache", "fits", "out", "--reference"):
        p.add_argument(k, type=Path)
    generate(p.parse_args())
