"""Independently reconstruct imposed training patterns, predictions and loss sums."""

from pathlib import Path
from threadpoolctl import threadpool_limits
import numpy as np
from scipy.special import expit
from audit_data import (
    require,
    load,
    read_originals,
    views,
    lattice,
    hour,
    construct,
    outcomes,
    put,
    sha,
    hash_values,
    args,
)
from audit_weights import traverse

PLAN = "656b793f0eb65bb92edaf73075a1809f2d4962fe163f3e2856b2ec799712bd1f"
TAG = ["flags", "intact11", "intact37", "intact71", "dispersed11", "dispersed37", "dispersed71"]
GOALS = ("Dst", "Kp", "entry", "occupancy")
MASK = views()["h48_24W"]


def bank(raw):
    require(raw.shape[1] == 6, "Five predictors and the separate Kp verification field")
    source = raw[hour(1975) : hour(1985), 1:5]
    # 03 on Jan 2 uses the first window beginning at 02 on Jan 1.
    last = len(source) - 3 - 2
    start = last - 23
    frames = np.lib.stride_tricks.sliding_window_view(source, 24, axis=0)
    return np.isfinite(frames[2 : start + 1 : 3])


def check_training(raw, library, year, record, cal):
    obj = record["identity"]
    require(
        obj["protocol"] == PLAN
        and obj["calendar"] == cal
        and obj["recipes"] == TAG
        and obj["pattern_hash"] == hash_values(library, "u1")
        and obj["library_windows"] == len(library),
        "Identity",
    )
    fit, dates, end = lattice(year)
    fit_data = construct(raw[:end], fit)
    test_data = construct(raw, dates)
    require(
        cal["train_labels"] == hash_values(outcomes(raw[:end], fit))
        and cal["fit_inputs"] == hash_values(fit_data),
        "Calendar",
    )
    require(fit[0] - 72 > hour(1985), "Issue overlaps mask bank")
    n = len(fit)

    def verify(key, matrix):
        info = record["experiments"][key]
        original = np.isfinite(fit_data[:, 1:, 48:])
        visible = (
            np.isfinite(matrix[:, 1:, 48:]) if key != "flags" else matrix[:, 1:, 48:].astype(bool)
        )
        require(not np.any(~original & visible), "Filled a real gap")
        sample = test_data.copy()
        if key == "flags":
            sample[:, 1:, 48:] = np.isfinite(sample[:, 1:, 48:])
        require(
            hash_values(matrix[:, MASK]) == info["features"]
            and hash_values(sample[:, MASK]) == info["test"],
            "Learning information",
        )
        require(
            original.all(axis=(1, 2)).sum() == info["complete_before"]
            and visible.all(axis=(1, 2)).sum() == info["complete_after"]
            and int(original.sum() - visible.sum()) == info["new_gaps"]
            and int((original != visible).any(axis=(1, 2)).sum()) == info.get("affected", 0),
            "Perturbation counts",
        )

    markers = fit_data.copy()
    markers[:, 1:, 48:] = np.isfinite(markers[:, 1:, 48:])
    verify("flags", markers)
    for seed in (11, 37, 71):
        generator = np.random.Generator(np.random.PCG64([year, seed]))
        index = np.arange(n)
        generator.shuffle(index)
        take = index[: n // 2]
        donor = generator.integers(0, len(library), size=len(take))
        sample = library[donor].reshape(-1, 96)
        changed = sample.copy()
        for idx in range(96):
            generator.shuffle(changed[:, idx])
        require(np.array_equal(sample.sum(0), changed.sum(0)), "Mask counts")
        for key, bits in (("intact", sample), ("dispersed", changed)):
            code = key + str(seed)
            info = record["experiments"][code]
            require(
                info["positions"] == hash_values(take, "<i8")
                and info["indices"] == hash_values(donor, "<i8")
                and info["applied"] == hash_values(bits, "u1")
                and info["chosen"] == len(take)
                and np.array_equal(np.asarray(info["counts"]).reshape(96), bits.sum(0)),
                "Mask draw",
            )
            data = fit_data.copy()
            ii, jj = np.nonzero(~bits)
            data[take[ii], 1 + jj // 24, 48 + jj % 24] = np.nan
            verify(code, data)
    return dates, test_data


def decode(file):
    result = []
    with np.load(file, allow_pickle=False) as f:
        for key in TAG:
            targets = []
            for target in GOALS:
                prefix = key + "_" + target + "_"
                targets.append({k[len(prefix) :]: f[k] for k in f.files if k.startswith(prefix)})
            result.append(targets)
    return result


def check_predictions(yr, raw, dates, z, truth, files, verified, state, params):
    source = files.fitted / str(yr)
    with np.load(files.forecasts / f"{yr}.npz", allow_pickle=False) as f:
        new = f["forecasts"]
        counts = f["coverage"]
    maximum = np.zeros(4)
    require(
        hash_values(new) == params["predictions"]
        and hash_values(counts, "u1") == params["visible"]
        and params["fit"] == sha(source / "sealed.json"),
        "Masked outputs",
    )
    baseline = np.load(source / "natural.npy", allow_pickle=False)
    require(np.allclose(new[:, 0], baseline, atol=1.0e-12, rtol=0.0), "Natural outputs")
    original = np.load(files.tabular / "fitted" / str(yr) / "predictions.npy", allow_pickle=False)
    old, dst = [original[:, list(views()).index(k), :, 1] for k in ("h48", "h48_24D")]
    with np.load(files.masked / f"{yr}.npz", allow_pickle=False) as f:
        prior = f["predictions"]
    trees = decode(source / "models.npz")
    i = yr - 1997
    block = (dates - hour(yr)) // (24 * 28)
    require(np.array_equal(np.bincount(block, minlength=14), state["n"][i]), "Coverage")
    for k in range(23):
        val = z.copy()
        if k:
            dy = 1974 + k
            idx = dates[:, None] - hour(yr) + hour(dy) - np.arange(49, 25, -1)
            require(idx.min() >= hour(dy) and idx.max() < hour(dy + 1) < dates.min(), "Future mask")
            gone = np.isnan(raw[idx, 1:5]).transpose(0, 2, 1)
            val[:, 1:, 48:][gone] = np.nan
        present = np.isfinite(val[:, 1:, 48:])
        n = present.sum(axis=(1, 2))
        require(np.array_equal(n, counts[:, k]), "Number available")
        marker = val.copy()
        marker[:, 1:, 48:] = present
        for flag, stats in [(n == 0, "empty"), (n == 96, "complete")]:
            require(
                np.array_equal(np.bincount(block[flag], minlength=14), state[stats][i, :, k]), stats
            )
        forecasts = {}
        for j, (name, learner) in enumerate(zip(TAG, trees)):
            test = marker[:, MASK] if j == 0 else val[:, MASK]
            p = np.column_stack([traverse(t, test) for t in learner])
            p[:, 2:] = expit(p[:, 2:])
            maximum = np.maximum(maximum, np.abs(p - new[:, k, j]).max(0))
            require((maximum < 1e-10).all(), "Split traversal")
            forecasts[name] = new[:, k, j]
        estimates = {"old": old, "D": dst, "on_gap": np.where((n < 96)[:, None], old, prior[:, k])}
        forecasts["W"] = prior[:, k]
        for style in ("intact", "dispersed"):
            forecasts[style] = np.mean([forecasts[style + s] for s in ("11", "37", "71")], axis=0)
        for name, pred in forecasts.items():
            estimates[name] = pred
            estimates[name + "_on_empty"] = np.where((n == 0)[:, None], old, pred)
        require(set(verified) == set(estimates), "Inventory")
        combined = np.stack([estimates[key] for key in verified], axis=1)
        s = np.zeros_like(state["loss"][i, :, k])
        np.add.at(s, block, (combined - truth[:, None, :]) ** 2)
        require(
            np.allclose(state["loss"][i, :, k], s, rtol=2.0e-12, atol=1.0e-12), "Loss arithmetic"
        )
    return maximum, new.size


def run(a):
    clocks = load(a.clocks)
    raw = read_originals(a)
    masks = bank(raw[: hour(1985)])
    meta = load(a.results / "resilience.json")
    require(
        meta["design"] == PLAN and sha(a.results / "training.csv") == meta["training"], "Design"
    )
    frozen = load(a.forecasts / "seal.json")
    with np.load(a.results / "resilience.npz", allow_pickle=False) as f:
        state = {k: f[k] for k in f.files}
    require({k: hash_values(v, v.dtype.str) for k, v in state.items()} == meta["entries"], "Sums")
    err = np.zeros(4)
    rows = train = count = 0
    fitting = {}
    for y in range(a.first, a.last + 1):
        home = a.fitted / str(y)
        r = load(home / "sealed.json")
        require(
            sha(home / "natural.npy") == r["artifacts"]["natural.npy"]
            and sha(home / "models.npz") == r["artifacts"]["models.npz"],
            "Year",
        )
        dates, z = check_training(raw, masks, y, r, clocks[str(y)])
        truth = outcomes(raw, dates)
        dev, n = check_predictions(
            y, raw, dates, z, truth, a, meta["methods"], state, frozen["years"][str(y)]
        )
        rows += len(dates)
        train += clocks[str(y)]["n_fit"]
        err = np.maximum(err, dev)
        count += n
        fitting[y] = sha(home / "sealed.json")
        print(y, count, flush=True)
    result = dict(
        first=a.first,
        stop=a.last,
        years=a.last - a.first + 1,
        rows=rows,
        training_origins=train,
        max_error=err.tolist(),
        predictions=count,
        models=(a.last - a.first + 1) * 4 * 7,
        library=len(masks),
        losses=rows * 23 * len(meta["methods"]) * 4,
        receipts=fitting,
        inputs=sha(a.results / "resilience.json"),
    )
    put(a.out, result)
    print("Checked", count, err)


if __name__ == "__main__":
    p = args(__doc__)
    p.set_defaults(first=1997)
    for key in ("fitted", "forecasts", "tabular", "masked", "results"):
        p.add_argument("--" + key, type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
