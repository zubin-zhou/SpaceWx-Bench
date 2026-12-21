"""Fit fixed gap training baselines. No access to verification by the trainer."""

import os

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"
import time
from pathlib import Path

import numpy as np
import sklearn
from threadpoolctl import threadpool_limits
from windows import (
    arguments,
    arrays,
    archive,
    hour,
    check,
    sha,
    save,
    HERE,
    SEEDS,
    VIEWS,
    GROUPS,
    receipt,
    array_id,
    read,
    verify,
)
from tabular import TREE, parameters, forest

DESIGN = "656b793f0eb65bb92edaf73075a1809f2d4962fe163f3e2856b2ec799712bd1f"
SHAPES = ("intact", "dispersed")
RECIPES = ("flags", *(f"{k}{seed}" for k in SHAPES for seed in SEEDS))
VIEW = "h48_24W"


def library(x):
    # Only availability in these ten years is retained. The first valid issue is
    # 03 UTC on January 2, the last 21 UTC on December 31.
    issues = np.arange(hour(1975) + 27, hour(1985), 3)
    idx = issues[:, None] - np.arange(25, 1, -1)
    check(idx.min() >= hour(1975) and idx.max() < hour(1985), "Library")
    return np.ascontiguousarray(np.isfinite(x[idx, 1:]).transpose(0, 2, 1))


def mask_actions(n, bank, year, seed):
    rng = np.random.default_rng([year, seed])
    iy = rng.permutation(n)[: n // 2]
    use = rng.integers(len(bank), size=len(iy))
    flags = bank[use]
    dispersed = flags.copy()
    for c in range(4):
        for t in range(24):
            dispersed[:, c, t] = rng.permutation(flags[:, c, t])
    check(np.array_equal(flags.sum(0), dispersed.sum(0)), "Column counts")
    return iy, use, flags, dispersed


def training(train, bank, year, seed, mode):
    original = train[:, 1:, -24:]
    complete = np.isfinite(original).all((1, 2))
    altered = train.copy()
    if mode == "flags":
        altered[:, 1:, -24:] = np.isfinite(original)
        record = dict(
            new_gaps=0, complete_before=int(complete.sum()), complete_after=int(complete.sum())
        )
    else:
        iy, donor, flags, dispersed = mask_actions(len(train), bank, year, seed)
        mask = flags if mode == "intact" else dispersed
        altered[iy, 1:, -24:] = np.where(mask, original[iy], np.nan)
        different = altered[:, 1:, -24:]
        removed = np.isfinite(original) & ~np.isfinite(different)
        record = dict(
            chosen=len(iy),
            new_gaps=int(removed.sum()),
            affected=int(removed.any((1, 2)).sum()),
            complete_before=int(complete.sum()),
            complete_after=int(np.isfinite(different).all((1, 2)).sum()),
            positions=array_id(iy, "<i8"),
            indices=array_id(donor, "<i8"),
            applied=array_id(mask, "u1"),
            counts=mask.sum(axis=0).tolist(),
        )
    check(
        np.array_equal(altered[:, 0], train[:, 0])
        and np.array_equal(altered[:, :, :48], train[:, :, :48], equal_nan=True),
        "Only new solar wind may change",
    )
    inputs = altered[:, VIEWS[VIEW]]
    record["features"] = array_id(inputs)
    return inputs, record


def one(raw, bank, base, year, meta):
    folder = base / str(year)
    status = folder / "sealed.json"
    x, y, z, cal = arrays(raw, year)
    check(hour(year - 11) > hour(1985), "Lookback")
    identity = dict(**meta, calendar=cal)
    if status.exists():
        old = read(status)
        check(old["identity"] == identity, "Prior experiment")
        verify(folder, old["artifacts"])
        print("Checked", year, flush=True)
        return
    folder.mkdir(exist_ok=False)
    info = {}
    weights = {}
    predicted = np.empty((len(z), len(RECIPES), 4), dtype="<f8")
    start = time.monotonic()
    for i, case in enumerate(RECIPES):
        if i:
            mode, seed = case[:-2], int(case[-2:])
        else:
            mode, seed = "flags", None
        train, info[case] = training(x, bank, year, seed, mode)
        support = z.copy()
        if mode == "flags":
            support[:, 1:, -24:] = np.isfinite(z[:, 1:, -24:])
        test = support[:, VIEWS[VIEW]]
        info[case]["test"] = array_id(test)
        if mode != "flags":
            check(info[case]["test"] == cal["test_views"][VIEW], "Natural coverage")
        for j, target in enumerate(GROUPS):
            est = forest(train, y[:, j], j)
            predicted[:, i, j] = est.predict(test) if j < 2 else est.predict_proba(test)[:, 1]
            weights.update({f"{case}_{target}_{k}": v for k, v in parameters(est).items()})
        print(
            year,
            case,
            "fit",
            4 * (i + 1),
            "seconds",
            round(time.monotonic() - start, 1),
            flush=True,
        )
    check(
        np.isfinite(predicted).all()
        and (predicted[:, :, 2:] >= 0).all()
        and (predicted[:, :, 2:] <= 1).all(),
        "Scores",
    )
    p, q = folder / "natural.npy", folder / "models.npz"
    np.save(p, predicted, allow_pickle=False)
    np.savez_compressed(q, **weights)
    save(
        status,
        dict(
            identity=identity,
            experiments=info,
            artifacts=receipt(folder, [p, q]),
            output=array_id(predicted),
        ),
    )
    print(year, "sealed", sha(status), flush=True)


def run(a):
    check(1997 <= a.first <= a.last <= 2026 and sha(HERE / "resilience.md") == DESIGN, "Study")
    raw = archive(a)
    bank = library(raw[0][: hour(1985)])
    meta = dict(
        protocol=DESIGN,
        learner=sha(Path(__file__)),
        estimator=sha(HERE / "tabular.py"),
        windows=sha(HERE / "windows.py"),
        tree=TREE,
        sklearn=sklearn.__version__,
        numpy=np.__version__,
        recipes=list(RECIPES),
        library_windows=len(bank),
        pattern_hash=array_id(bank, "u1"),
    )
    a.out.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(limits=1):
        for y in range(a.first, a.last + 1):
            one(raw, bank, a.out, y, meta)


if __name__ == "__main__":
    cmd = arguments(__doc__)
    cmd.set_defaults(first=1997)
    run(cmd.parse_args())
