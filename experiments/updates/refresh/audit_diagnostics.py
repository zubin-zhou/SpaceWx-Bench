"""Check masking paths, event cross-scores and projections by a second implementation."""

from pathlib import Path
import hashlib
import numpy as np

from audit_data import (
    args,
    read_originals,
    lattice,
    load,
    outcomes,
    require,
    views,
    construct,
    hour,
    put,
    sha,
    hash_values,
)
from audit_weights import traverse
from scipy.special import expit
from threadpoolctl import threadpool_limits

STUDY = "46bf0141d5ede8af270def66dd6c9a37089744a6b8595029c3559f2e1e05ce86"
GOALS = ("Dst", "Kp", "entry", "occupancy")
PAIRS = ((72, 48), (48, 24), (72, 24))


def equal(q, v):
    require(
        q.shape == v.shape and np.allclose(q, v, rtol=2.0e-11, atol=5.0e-11),
        "Unexpected block value",
    )


def validate_labels(z, t, y, pred, stats, year):
    cut = views()
    j = year - 1975
    raw = pred[..., 2:]
    # Orthogonal projection by transferring half the positive excess from E to O.
    excess = np.maximum(0.0, raw[..., 0] - raw[..., 1])
    projected = raw.copy()
    projected[..., 0] -= excess / 2.0
    projected[..., 1] += excess / 2.0
    step = (projected - raw) * (projected + raw - 2 * y[:, None, None, 2:])
    require((step.sum(-1) <= 1.0e-12).all(), "Joint loss increased")
    equal(stats["order"][j, :, :, 0], (excess > 0).sum(0))
    equal(stats["order"][j, :, :, 1:], step.sum(0))
    blocks = (t - hour(year)) // 672
    for i, (old, new) in enumerate(PAIRS):
        col = [list(cut).index(f"h{old}_{new}{k}") for k in ("D", "W")]
        status = np.min(z[:, 0][:, cut[f"h{new}"][0]], axis=1) <= -50
        answer = y[:, 2:]

        def gap(values, taught, scored):
            d = values[:, :, col[0], taught]
            w = values[:, :, col[1], taught]
            return (d - w) * (d + w - 2 * answer[:, scored, None])

        a, b, c, d = [gap(raw, p, q) for p in range(2) for q in range(2)]
        all_scores = np.stack(
            (a, b, c, d, b - a, d - c, gap(projected, 0, 0), gap(projected, 1, 1)), axis=2
        )
        flags = np.column_stack((np.ones(len(y)), answer, answer[:, 1] - answer[:, 0]))
        for s, idx in enumerate((np.arange(len(y)), np.arange(0, len(y), 8))):
            good = t[idx] % 24 == 0
            require(not s or good.all(), "Midnight")
            n = np.zeros((14, 2, 4))
            loss = np.zeros((14, 2, 6, 8))
            keys = (blocks[idx], status[idx].astype(int))
            np.add.at(n, keys, flags[idx])
            np.add.at(loss, keys, all_scores[idx])
            equal(n, stats["samples"][j, :, s, i])
            equal(loss, stats["sums"][j, :, s, i])


def verify_shift(a, year, src, t, z, out, tree, stats, masked):
    i = year - 1997
    target = "h48_24W"
    where = views()
    current = where[target]
    mask_signature = hashlib.sha256()
    with np.load(a.masked / f"{year}.npz", allow_pickle=False) as f:
        values = f["predictions"]
        changes = f["additional"]
    record = masked["years"][str(year)]
    require(
        hash_values(values) == record["predictions"]
        and hash_values(changes, "u1") == record["counts"],
        "Mask hash",
    )
    with np.load(a.tabular / "fitted" / str(year) / "weights.npz", allow_pickle=False) as file:
        weights = {}
        for label in GOALS:
            tag = target + "_" + label + "_"
            weights[label] = {k[len(tag) :]: file[k] for k in file.files if k.startswith(tag)}
    blocks = (t - hour(year)) // 672
    gains = np.zeros((14, 4))
    d = tree[:, list(where).index("h48_24D")]
    older = tree[:, list(where).index("h48")]
    np.add.at(gains, blocks, (d - out) ** 2)
    equal(gains, stats["D"][i])
    err = np.zeros(4)
    before = np.isnan(z[:, 1:, 48:]).sum(axis=(1, 2))
    for k in range(23):
        v = z.copy()
        if k:
            yr = 1974 + k
            require(1975 <= yr <= 1996 and yr < year, "Historical mask")
            for col in range(1, 5):
                # Compute a direct offset into the previous year, channel by channel.
                final = t - 26 - (hour(year) - hour(yr))
                require(final[-1] < hour(yr + 1), "Later donor input")
                stream = np.lib.stride_tricks.sliding_window_view(
                    np.isfinite(src[: hour(yr + 1), col]), 24
                )
                v[:, col, 48:] = np.where(stream[final - 23], v[:, col, 48:], np.nan)
        omitted = np.isnan(v[:, 1:, 48:]).sum(axis=(1, 2))
        delta = omitted - before
        require(np.array_equal(delta, changes[:, k]), "Added cells")
        mask_signature.update(np.packbits(np.isfinite(v[:, 1:, 48:])).tobytes())
        history = v[:, current]
        # Read numeric splits independently of the optimized prediction library.
        check = np.column_stack([traverse(weights[j], history) for j in GOALS])
        check[:, 2:] = expit(check[:, 2:])
        err = np.maximum(err, abs(check - values[:, k]).max(0))
        require((err < 1.0e-10).all(), "Numerical prediction")
        counts = np.zeros((14, 5))
        np.add.at(
            counts,
            blocks,
            np.column_stack((np.ones(len(t)), before, delta, delta > 0, omitted == 96)),
        )
        equal(counts, stats["hidden"][i, :, k])
        ssq = np.zeros((14, 2, 4))
        np.add.at(ssq[:, 0], blocks, (check - out) ** 2)
        check[omitted == 96] = older[omitted == 96]
        np.add.at(ssq[:, 1], blocks, (check - out) ** 2)
        equal(ssq, stats["loss"][i, :, k])
    return err, mask_signature.digest(), values.size


def run(a):
    data = read_originals(a)
    with np.load(a.statistics / "diagnostics.npz", allow_pickle=False) as f:
        stats = {k: f[k] for k in f.files}
    meta = load(a.statistics / "diagnostics.json")
    require(
        {k: hash_values(v, v.dtype.str) for k, v in stats.items()} == meta["arrays"], "Block hash"
    )
    masked = load(a.masked / "sealed.json")
    require(masked["reference"] == meta["design"] == STUDY, "Plan")
    for f, h in masked["artifacts"].items():
        require(
            f in {f"{j}.npz" for j in range(1997, a.last + 1)} and sha(a.masked / f) == h,
            "Masked file",
        )
    error = np.zeros(4)
    cases = checks = 0
    h = hashlib.sha256()
    locks = load(a.data / "seals.json")
    require(sha(a.clocks) == load(a.data / "summary.json")["clocks"], "Calendar")
    for year in range(a.first, a.last + 1):
        _, v, _ = lattice(year)
        y = outcomes(data, v)
        z = construct(data, v)
        cases += len(v)

        def read_fit(key):
            dir = (a.tabular if key == "fitted" else a.network) / key / str(year)
            require(sha(dir / "sealed.json") == locks[f"{key}/{year}"], "Seal")
            pred = dir / "predictions.npy"
            require(
                sha(pred) == load(dir / "sealed.json")["artifacts"]["predictions.npy"], "Prediction"
            )
            return np.load(pred, allow_pickle=False).astype(float)

        tree = read_fit("fitted")
        seeds = [read_fit("trained" + s) for s in ("11", "37", "71")]
        pred = np.stack((tree[..., 1], tree[..., 0], np.mean(seeds, axis=0), *seeds), axis=1)
        validate_labels(z, v, y, pred, stats, year)
        if year >= 1997:
            dev, bits, n = verify_shift(a, year, data, v, z, y, tree[..., 1], stats, masked)
            checks += n
            error = np.maximum(dev, error)
            h.update(bits)
        print(year, cases, checks, flush=True)
    result = dict(
        first=a.first,
        last=a.last,
        design=STUDY,
        views=13,
        model_columns=6,
        dates=cases,
        decisions=cases * 13 * 6,
        orders=cases * 3 * 6,
        mask_predictions=checks,
        max_error=error.tolist(),
        mask_id=h.hexdigest(),
        summary=sha(a.statistics / "diagnostics.json"),
    )
    put(a.out, result)
    print(result)


if __name__ == "__main__":
    p = args(__doc__)
    for k in ("network", "tabular", "masked", "data", "statistics"):
        p.add_argument("--" + k, required=True, type=Path)
    with threadpool_limits(limits=1):
        run(p.parse_args())
