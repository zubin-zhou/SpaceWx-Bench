"""Check new training matrices, attention parameters, ridge solutions and transfer errors."""

from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits
from audit_weights import line_test, batch, TOL
from audit_data import (
    HERE,
    args,
    read_originals,
    lattice,
    construct,
    views,
    hash_values,
    hour,
    outcomes,
    sha,
    require,
    load,
    put,
)
from audit_transfer import BOUNDS, hourly
from audit_resilience import bank


SEEDS = (11, 37, 71)
W = views()["h48_24W"]
KEYS = [v + str(k) for v in ("plain", "intact", "dispersed") for k in SEEDS]
MODELS = ("linear", "attention")


def restore(p, stem=""):
    with np.load(p, allow_pickle=False) as f:
        return {k[len(stem) :]: f[k].astype(float) for k in f.files if k.startswith(stem)}


def distortion(x, y, seed, shuffle, catalog):
    rng = np.random.Generator(np.random.PCG64([y, seed]))
    j = np.arange(len(x))
    rng.shuffle(j)
    i = j[: len(j) // 2]
    h = rng.integers(0, len(catalog), len(i))
    pat = catalog[h].copy()
    if shuffle:
        for c in range(4):
            for t in range(24):
                rng.shuffle(pat[:, c, t])
    edited = x.copy()
    s, m, b = np.nonzero(~pat)
    edited[i[s], 1 + m, 48 + b] = np.nan
    return edited


def inspect(y, data, where, a, masks, nets, cal, which, records, filestem):
    fit, all_v, end = lattice(y)
    x = construct(data[:end], fit)
    out = outcomes(data[:end], fit)
    z = construct(data, all_v[where])
    require(
        hash_values(out) == cal["train_labels"] and hash_values(x) == cal["fit_inputs"],
        "Training clocks",
    )
    arch = a.fitted / str(y) / "sealed.json"
    basis = load(arch)
    models = []
    maxgrad = 0.0
    for m, scheme in enumerate(KEYS):
        seed = SEEDS[m % 3]
        previous = (
            a.tabular / "fitted" if which == "linear" else a.network / ("trained" + str(seed))
        )
        original = previous / str(y)
        if m >= 3:
            folder = a.paired / which / scheme / str(y)
        else:
            folder = original
        receipt = folder / "sealed.json"
        require(sha(receipt) == records["parameters"][scheme], "Learner identity")
        record = load(receipt)
        require(
            sha(folder / "weights.npz") == record["artifacts"]["weights.npz"], "Learner parameters"
        )
        weights = restore(
            folder / "weights.npz", "h48_24W_lin_" if m < 3 and which == "linear" else ""
        )
        models.append(weights)
        if m < 3:
            require(record["identity"]["calendar"] == cal, "Original annual expiry")
            pred = np.load(folder / "predictions.npy", allow_pickle=False)[where].astype(float)
            if which == "linear":
                pred = pred[..., 0]
            nets.append(pred)
            continue
        altered = distortion(x, y, seed, m >= 6, masks)
        ident = record["identity"]
        require(
            ident["seed"] == seed
            and ident["method"] == scheme[:-2]
            and ident["year"] == y
            and ident["fit"] == sha(HERE / "train_paired.py")
            and ident["source"] == sha(arch)
            and ident["training"] == hash_values(altered)
            and ident["labels"] == hash_values(out)
            and ident["plan"] == sha(HERE / "learners.md")
            and ident["learner"] == which,
            "Changed model design",
        )
        require(
            hash_values(altered[:, W]) == basis["experiments"][scheme]["features"], "Training mask"
        )
        if which == "linear":
            _, grad = line_test(weights, altered[:, W], out, z[:, W], filestem[:, 0, 0, 0, m])
            maxgrad = max(maxgrad, grad)
        else:
            ref = load(original / "sealed.json")["report"]
            require(
                all(
                    record["report"][k] == ref[k]
                    for k in ("epochs", "steps", "examples_per_view", "parameters")
                ),
                "Unmatched training",
            )
            for j in range(5):
                v = altered[:, j, :]
                clear = v[np.isfinite(v)]
                require(
                    abs(clear.mean() - weights["mean"][j]) < 1.0e-8
                    and abs(clear.std() - weights["scale"][j]) < 1.0e-8,
                    "Standardization",
                )
            require(
                np.allclose(out[:, :2].mean(0), weights["center"], atol=1.0e-10, rtol=1.0e-10)
                and np.allclose(out[:, :2].std(0), weights["spread"], atol=1.0e-10, rtol=1.0e-10),
                "Target units",
            )
    return z, models, maxgrad


def evaluate(which, z, params):
    if which == "attention":
        return np.vstack([batch(z[i : i + 384], W, params) for i in range(0, len(z), 384)])
    raw = z[:, W]
    good = np.isfinite(raw)
    features = np.nan_to_num((raw - params["mean"]) / params["scale"])
    val = np.column_stack((features, good - params["freq"])) @ params["coeff"] + params["intercept"]
    val[:, 2:] = np.clip(val[:, 2:], 0, 1)
    return val


def check_learner(a, raw, cal, tag, y, stream, size, masks, folder, which, stats, copy, meta):
    left, upper, begin, _ = BOUNDS[tag]
    annual = lattice(y)[1]
    where = (annual >= left + 73) & (annual < upper)
    times = annual[where]
    f = f"{tag}_{y}.npz"
    receipt = load(folder / "learners.json")
    require(
        sha(folder / f) == receipt["files"][f]
        and receipt["order"] == KEYS
        and receipt["algorithm"] == which
        and meta["sources"][which] == sha(folder / "learners.json"),
        "Checksums",
    )
    with np.load(folder / f, allow_pickle=False) as zfile:
        require(np.array_equal(zfile["keys"], times), "Dates")
        counts = zfile["coverage"]
        preds = zfile["forecasts"].astype(float)
        old = zfile["old"]
        dst = zfile["D"]
    refs = []
    z, models, gradient = inspect(
        y, raw, where, a, masks, refs, cal, which, receipt["folds"][f], preds
    )
    for name, p in (("h48", old), ("h48_24D", dst)):
        require(
            np.array_equal(p, np.mean([q[:, list(views()).index(name)] for q in refs], axis=0)),
            "Outer baseline",
        )
    truth = outcomes(raw, times)
    groups = (times - hour(y)) // 672
    require(
        np.array_equal(np.bincount(groups, minlength=14), stats[tag + "_n"][y - begin]), "Sample"
    )
    tol = TOL if which == "attention" else np.full(4, 2.0e-8)
    maxerr = np.zeros(4)
    before = z[:, 1:, 48:].copy()
    for ig, gate in enumerate((45, 1, 60)):
        for step, lag in enumerate((0, 3)):
            ix = times[:, None] - left - 49 - lag + np.arange(24)
            other = np.where((size[ix] >= gate)[:, None, :], stream[ix].transpose(0, 2, 1), np.nan)
            active = np.isfinite(before) & np.isfinite(other)
            for pos, update in enumerate(
                [before, np.where(active, before, np.nan), np.where(active, other, np.nan), other]
            ):
                z[:, 1:, 48:] = update
                seen = np.isfinite(update).sum((1, 2))
                require(np.array_equal(counts[:, ig, step, pos], seen), "Coverage")
                q = preds[:, ig, step, pos]
                for j, w in enumerate(models):
                    difference = np.abs(evaluate(which, z, w) - q[:, j]).max(0)
                    maxerr = np.maximum(maxerr, difference)
                    require((maxerr < tol).all(), "Forecast mismatch " + str(maxerr))
                pooled = [q[:, k : k + 3].mean(1) for k in [0, 3, 6]]
                if which == "linear":
                    pooled[0] = q[:, 0]
                total = np.stack(
                    [
                        *np.moveaxis(q, 1, 0),
                        *pooled,
                        old,
                        dst,
                        np.where((seen == 96)[:, None], pooled[0], old),
                        np.where((seen > 0)[:, None], pooled[0], old),
                    ],
                    axis=1,
                )
                errors = (total - truth[:, None]) ** 2
                target = stats[tag + "_loss"][y - begin, :, ig, step, pos, 1 + MODELS.index(which)]
                cost = np.zeros_like(target)
                np.add.at(cost, groups, errors)
                require(np.allclose(cost, target, atol=2.0e-12, rtol=2.0e-13), "Loss matrix")
    if which == "linear":
        # Match all deterministic and gap-trained trees to the prior independent audit.
        solution = stats[tag + "_loss"][y - begin, ..., 0, :, :]
        reference = copy[tag + "_loss"][y - begin]
        idx = [0, 0, 0, 2, 3, 4, 5, 6, 7, 0, 8, 9, 10, 11, 12, 13]
        require(
            np.allclose(solution, reference[..., idx, :], atol=2e-12, rtol=2e-13), "Tree scores"
        )
    return maxerr, preds.size, gradient


def run(a):
    raw = read_originals(a)
    masks = bank(raw[: hour(1985)])
    calendar = load(a.clocks)
    meta = load(a.results / "families.json")
    checks = 0
    count = 0
    maximum = np.zeros((2, 4))
    grad = 0.0
    with np.load(a.results / "families.npz", allow_pickle=False) as z:
        stats = {k: z[k] for k in z.files}
    with np.load(a.prior / "segments.npz", allow_pickle=False) as z:
        prior = {k: z[k] for k in z.files}
    for key, series, size in hourly(a.magnet / "private.zip"):
        for year in range(BOUNDS[key][2], BOUNDS[key][3] + 1):
            for j, (folder, which) in enumerate(zip((a.linear, a.neural), MODELS)):
                delta, n, g = check_learner(
                    a,
                    raw,
                    calendar[str(year)],
                    key,
                    year,
                    series,
                    size,
                    masks,
                    folder,
                    which,
                    stats,
                    prior,
                    meta,
                )
                maximum[j] = np.maximum(maximum[j], delta)
                checks += 6
                count += n
                grad = max(grad, g)
                print(year, which, count, delta, flush=True)
    result = dict(
        fits=checks,
        outputs=count,
        gradient=grad,
        block_loss_cells=sum(v.size for k, v in stats.items() if k.endswith("_loss")),
        errors={tag: m.tolist() for tag, m in zip(MODELS, maximum)},
        inputs=sha(a.results / "families.json"),
    )
    put(a.out, result)
    print(result)


if __name__ == "__main__":
    p = args(__doc__)
    for field in (
        "results",
        "prior",
        "magnet",
        "tabular",
        "network",
        "paired",
        "fitted",
        "linear",
        "neural",
    ):
        p.add_argument("--" + field, type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
