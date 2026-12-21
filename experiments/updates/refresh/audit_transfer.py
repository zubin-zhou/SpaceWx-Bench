"""Check transfer inputs from minutes and independent tree paths on every scored issue."""

from pathlib import Path
from zipfile import ZipFile

import numpy as np
import pandas as pd
from scipy.special import expit
from threadpoolctl import threadpool_limits

from audit_data import (
    HERE,
    args,
    hour,
    load,
    read_originals,
    hash_values,
    require,
    views,
    lattice,
    construct,
    outcomes,
    put,
    sha,
)
from audit_weights import traverse
from audit_resilience import decode, GOALS

BOUNDS = {
    "test_a": (hour(2001, 6), hour(2004, 5), 2001, 2004),
    "test_b": (hour(2011), hour(2013, 6), 2011, 2013),
    "test_c": (hour(2019, 6), hour(2020, 11), 2019, 2020),
}
GATES = (45, 1, 60)
MASK = views()["h48_24W"]


def hourly(path):
    spec = load(HERE / "streams-inputs.json")
    require(sha(path) == spec["archives"]["private"], "Minute inputs")
    tables = {k: np.full(((t[1] - t[0]) * 60, 4), np.nan) for k, t in BOUNDS.items()}
    filled = {k: np.zeros(len(x), dtype=bool) for k, x in tables.items()}
    channels = ["speed", "density", "bz_gsm", "bt"]
    with ZipFile(path) as z, z.open("private/solar_wind.csv") as f:
        for part in pd.read_csv(
            f,
            chunksize=200000,
            usecols=["period", "timedelta", *channels],
            float_precision="round_trip",
        ):
            for name, sub in part.groupby("period"):
                delta = pd.to_timedelta(sub.timedelta).dt.total_seconds().to_numpy()
                idx = (delta / 60).astype("i8")
                require(
                    np.array_equal(idx * 60, delta)
                    and idx.min() >= 0
                    and idx.max() < len(tables[name]),
                    "Keys",
                )
                require(
                    not filled[name][idx].any() and len(np.unique(idx)) == len(idx), "Duplicate"
                )
                tables[name][idx] = sub[channels].to_numpy()
                filled[name][idx] = True
    for name, source in tables.items():
        seen = np.isfinite(source).all(1)
        counts = seen.reshape(-1, 60).sum(1)
        raw = np.where(seen[:, None], source, 0.0).reshape(-1, 60, 4)
        # Explicit chronological sum, independent of chunking.
        total = np.zeros((len(counts), 4))
        for k in range(60):
            total += raw[:, k, :]
        obs = total / np.maximum(counts, 1)[:, None]
        ref = spec["segments"][name]
        require(seen.sum() == ref["joint"] and filled[name].sum() == ref["minutes"], "Counts")
        for limit in GATES:
            require(
                hash_values(np.where(counts[:, None] >= limit, obs, np.nan))
                == ref["inputs"]["M" + str(limit)]["sha256"],
                "Minute mean",
            )
        yield name, obs, counts


def reference(a, y, where):
    p = a.tabular / "fitted" / str(y)
    preds = np.load(p / "predictions.npy", allow_pickle=False)
    old, dst = [preds[where, list(views()).index(key), :, 1] for key in ("h48", "h48_24D")]
    with np.load(p / "weights.npz", allow_pickle=False) as w:
        trees = []
        for task in GOALS:
            stem = "h48_24W_" + task + "_"
            trees.append({k[len(stem) :]: w[k] for k in w.files if k.startswith(stem)})
    models = [trees, *decode(a.fitted / str(y) / "models.npz")]
    return old, dst, models


def check_year(a, name, y, series, size, state, meta, raw, clocks):
    first, end, begin, stop = BOUNDS[name]
    annual = lattice(y)[1]
    initial = np.arange(first, end, 3)
    same = initial[(initial >= hour(y)) & (initial < hour(y + 1))]
    overlap = np.intersect1d(same, annual)
    verify = overlap[overlap >= first + 73]
    where = np.searchsorted(annual, verify)
    require(np.array_equal(annual[where], verify) and (verify + 3 <= end).all(), "Dates")
    file = f"{name}_{y}.npz"
    calendar = meta["calendar"][file]
    require(
        calendar
        == dict(
            possible=len(same),
            reset=len(same) - len(overlap),
            boundary=len(overlap) - len(verify),
            scored=len(verify),
        ),
        "Calendar",
    )
    with np.load(a.forecasts / file, allow_pickle=False) as source:
        pred = source["forecasts"]
        coverage = source["coverage"]
        old, dst, models = reference(a, y, where)
        require(
            np.array_equal(verify, source["keys"])
            and np.array_equal(source["old"], old)
            and np.array_equal(source["D"], dst),
            "Earlier views",
        )
    all_features = construct(raw, annual)
    require(
        hash_values(all_features[:, MASK]) == clocks[str(y)]["test_views"]["h48_24W"],
        "Natural inputs",
    )
    history = all_features[where]
    errors = np.zeros(4)
    actual = history[:, 1:, 48:].copy()
    flag = np.isfinite(actual)
    for g, gate in enumerate(GATES):
        for lag_index, delta in enumerate([0, 3]):
            q = verify[:, None] - first - 49 - delta + np.arange(24)
            require(q.min() >= 0 and np.all(q[:, -1] + first + 2 <= verify - 24), "Lag")
            valid = size[q] >= gate
            other = np.where(valid[:, None, :], series[q].transpose(0, 2, 1), np.nan)
            for pos, observed in enumerate(
                (
                    actual,
                    np.where(valid[:, None, :], actual, np.nan),
                    np.where(flag, other, np.nan),
                    other,
                )
            ):
                observed_flags = np.isfinite(observed)
                count = observed_flags.sum((1, 2))
                require(np.array_equal(count, coverage[:, g, lag_index, pos]), "Input coverage")
                for j, params in enumerate(models):
                    history[:, 1:, 48:] = observed_flags if j == 1 else observed
                    z = history[:, MASK]
                    fitted = np.column_stack([traverse(tree, z) for tree in params])
                    fitted[:, 2:] = expit(fitted[:, 2:])
                    err = np.abs(fitted - pred[:, g, lag_index, pos, j]).max(0)
                    errors = np.maximum(errors, err)
                    require(np.max(errors) < 1.0e-10, "Tree")
    n = np.zeros(14, dtype=int)
    groups = (verify - hour(y)) // 672
    truth = outcomes(raw, verify)
    np.add.at(n, groups, 1)

    def test(tag, obs):
        target = state[name + "_" + tag][y - begin]
        value = np.zeros_like(target)
        np.add.at(value, groups, obs)
        require(np.allclose(value, target, rtol=3e-13, atol=2e-12), tag)

    require(np.array_equal(state[name + "_n"][y - begin], n), "Block")
    test("events", truth[:, 2:])
    test("empty", coverage == 0)
    test("complete", coverage == 96)
    test("observed", coverage)
    w = pred[..., 0, :]
    previous = np.broadcast_to(old[:, None, None, None, :], w.shape)
    added = np.broadcast_to(dst[:, None, None, None, :], w.shape)
    estimates = [pred[..., j, :] for j in range(8)]
    estimates.extend([sum(estimates[j : j + 3]) / 3 for j in [2, 5]])
    estimates.extend(
        [
            previous,
            added,
            np.where(coverage[..., None] == 96, w, previous),
            np.where(coverage[..., None] == 0, previous, w),
        ]
    )
    require(len(estimates) == len(meta["methods"]), "Methods")
    losses = (np.stack(estimates, axis=-2) - truth[:, None, None, None, None, :]) ** 2
    test("loss", losses)
    return len(verify), pred.size, errors, losses.size


def run(a):
    raw = read_originals(a)
    meta = load(a.results / "segments.json")
    require(meta["seal"] == sha(a.forecasts / "transfer.json"), "Sources")
    clocks = load(a.clocks)
    with np.load(a.results / "segments.npz", allow_pickle=False) as f:
        state = {k: f[k] for k in f.files}
    maximum = np.zeros(4)
    cases = count = losses = 0
    for key, series, coverage in hourly(a.magnet / "private.zip"):
        for year in range(BOUNDS[key][2], BOUNDS[key][3] + 1):
            n, b, err, s = check_year(a, key, year, series, coverage, state, meta, raw, clocks)
            maximum = np.maximum(maximum, err)
            cases += n
            count += b
            losses += s
            print(year, count, flush=True)
    proof = dict(
        keys=cases,
        models=9 * 8 * 4,
        outputs=count,
        errors=maximum.tolist(),
        losses=losses,
        inputs=sha(a.results / "segments.json"),
    )
    put(a.out, proof)
    print(proof)


if __name__ == "__main__":
    p = args(__doc__)
    for k in ["magnet", "forecasts", "results", "fitted", "tabular"]:
        p.add_argument("--" + k, type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
