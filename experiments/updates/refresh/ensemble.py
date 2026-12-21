"""Join sealed paired forecasts to the fixed outcomes and verify ensemble identities."""

from pathlib import Path
import numpy as np

from apply_paired import ORDER
from transit import BURSTS, PATHS
from train_paired import PLAN
from windows import (
    HERE,
    check,
    array_id,
    sha,
    hour,
    verify,
    read,
    save,
    archive,
    labels,
    grid,
    arguments,
)
from aggregate import deterministic

LABELS = ["tree", "linear", "attention"]
METHODS = [*ORDER, "plain", "intact", "dispersed", "old", "D", "on_gap", "on_empty"]


def confirm(a):
    check(sha(HERE / "learners.md") == PLAN, "Design")
    codes = {}
    for label, folder in zip(LABELS, [a.forecasts, a.linear, a.neural]):
        key = folder / ("learners.json" if label != "tree" else "transfer.json")
        meta = read(key)
        if label == "tree":
            check(
                meta["plan"] == sha(HERE / "transfer.md") and meta["feeds"] == list(PATHS), "Tree"
            )
        else:
            check(
                meta["plan"] == PLAN
                and (
                    meta["program"] == sha(HERE / "apply_paired.py")
                    or (label == "attention" and meta["program"] == sha(HERE / "apply_frozen.py"))
                )
                and meta["order"] == ORDER
                and meta["algorithm"] == label
                and meta["paths"] == list(PATHS),
                "Network",
            )
        verify(folder, meta["files"])
        codes[label] = sha(key)
    return codes


def open_file(p):
    with np.load(p, allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def build(files):
    coverage = files[0]["coverage"]
    for data in files[1:]:
        check(
            np.array_equal(data["keys"], files[0]["keys"])
            and np.array_equal(coverage, data["coverage"]),
            "Matched support",
        )
    past, alternative = [
        np.stack([x[tag] for x in files], axis=1)[:, None, None, None] for tag in ("old", "D")
    ]
    tree = files[0]["forecasts"]
    base = np.concatenate([np.repeat(tree[..., :1, :], 3, axis=-2), tree[..., 2:, :]], axis=-2)
    values = np.stack([base, files[1]["forecasts"], files[2]["forecasts"]], axis=-3)
    check(values.shape[1:] == (3, 2, 4, 3, 9, 4), "New predictions")
    means = values.reshape(*values.shape[:-2], 3, 3, 4).mean(axis=-2)
    # Prevent a rounded average of three identical deterministic predictions.
    means[..., :2, 0, :] = values[..., :2, 0, :]
    plain = means[..., 0, :]
    past = np.broadcast_to(past, plain.shape)
    alternative = np.broadcast_to(alternative, plain.shape)
    on_gap = np.where(coverage[..., None, None] == 96, plain, past)
    on_empty = np.where(coverage[..., None, None] > 0, plain, past)
    all_pred = np.concatenate(
        [values, means, np.stack([past, alternative, on_gap, on_empty], axis=-2)], axis=-2
    )
    check(
        np.isfinite(all_pred).all()
        and (all_pred[..., 2:] >= 0).all()
        and (all_pred[..., 2:] <= 1).all(),
        "Scores",
    )
    check(
        np.all(values[..., 0, :2, :] == values[..., 0, 1:3, :])
        and np.all(values[..., 1, :2, :] == values[..., 1, 1:3, :]),
        "Baseline replicates",
    )
    return all_pred


def run(a):
    codes = confirm(a)
    raw, k = archive(a)
    scores = {}
    for t, (left, right, first, last) in BURSTS.items():
        count = np.zeros((last - first + 1, 14), dtype="<i8")
        scores[t + "_n"] = count
        loss = np.zeros((*count.shape, 3, 2, 4, 3, len(METHODS), 4))
        scores[t + "_loss"] = loss
        for y in range(first, last + 1):
            name = f"{t}_{y}.npz"
            files = [open_file(folder / name) for folder in (a.forecasts, a.linear, a.neural)]
            dates = files[0]["keys"]
            candidates = grid(y)[1]
            check(
                np.array_equal(
                    dates, candidates[(candidates - 73 >= left) & (candidates + 3 <= right)]
                ),
                "Grid",
            )
            answers = labels(raw, k, dates)
            blk = (dates - hour(y)) // 672
            for b in np.unique(blk):
                index = blk == b
                count[y - first, b] = int(index.sum())
                selected = [{key: m[index] for key, m in f.items()} for f in files]
                p = build(selected)
                errors = (p - answers[index, None, None, None, None, None, :]) ** 2
                each = errors[..., :9, :].reshape(*p.shape[:-2], 3, 3, 4).mean(-2)
                variance = p[..., :9, :].reshape(*p.shape[:-2], 3, 3, 4).var(-2)
                check(
                    np.allclose(variance, each - errors[..., 9:12, :], atol=2.0e-10, rtol=1.0e-11),
                    "Seed variance",
                )
                loss[y - first, b] = errors.sum(0)
        print(t, count.sum(), flush=True)
    a.out.mkdir(parents=True, exist_ok=False)
    deterministic(a.out / "families.npz", scores)
    save(
        a.out / "families.json",
        dict(
            plan=PLAN,
            models=LABELS,
            methods=METHODS,
            sources=codes,
            arrays={k: array_id(v, v.dtype.str) for k, v in scores.items()},
        ),
    )
    print(sha(a.out / "families.json"))


if __name__ == "__main__":
    p = arguments(__doc__)
    for name in ("forecasts", "linear", "neural"):
        p.add_argument("--" + name, type=Path, required=True)
    run(p.parse_args())
