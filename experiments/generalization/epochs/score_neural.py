"""Evaluate neural history ablations on all scheduled issues and identical aligned targets."""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from weighted import apply_counts
from fit import archives, cli, grid, label, require, stamp, digest, K, TASKS, HERE
from evaluate import metrics, read, policy
from pack_neural import METHODS, SEEDS, ERAS

TARGETS = tuple((task, k) for task in TASKS for k in K)
PAIRS = [
    ("conv72", "conv24"),
    ("patch72", "patch24"),
    ("patch72", "conv72"),
    ("conv72", "convDst"),
    ("conv72", "convSW"),
    ("conv72", "convMask"),
    ("conv72", "convLate"),
]
PAIRS += [
    (m, b)
    for m in ("conv24", "conv72", "patch24", "patch72")
    for b in ("native", "inclusive", "earlier_first")
]
PAIRS += [
    ("earlier_first", "native"),
    ("carry_conv24", "now_conv24"),
    ("carry_conv72", "now_conv72"),
    ("carry_patch24", "now_patch24"),
    ("carry_patch72", "now_patch72"),
]


def errors(time, y, mask, pred, prob):
    """Resample whole calendar blocks. Empty gaps in a stratum remain part of the design."""
    names = list(pred)
    labels = time.year.to_numpy()
    v = np.stack(list(pred.values()), axis=1)
    loss = (v - y[:, None]) ** 2
    arr = np.column_stack([loss, np.ones(len(y))])
    arr[~mask] = 0

    def scores(z):
        total = z[:, [-1]]
        keep = total[:, 0] > 0
        m = z[keep, :-1] / total[keep]
        return m if prob else np.sqrt(m)

    result = {}
    point = scores(arr.sum(0, keepdims=True))[0]
    for scheme, buckets in [
        ("block", labels * 100 + ((time.dayofyear.to_numpy() - 1) // 28)),
        ("year", labels),
    ]:
        group, where = np.unique(buckets, return_inverse=True)
        sums = np.zeros((len(group), len(names) + 1))
        np.add.at(sums, where, arr)
        if scheme == "year":
            result["deletion"] = scores(sums.sum(0) - sums)
        rng = np.random.default_rng(140727)
        draws = []
        strata = group // 100 if scheme == "block" else np.zeros(len(group))
        for s in np.unique(strata):
            size = int((strata == s).sum())
            draws.append(rng.multinomial(size, np.full(size, 1 / size), size=10000))
        stats = scores(apply_counts(np.column_stack(draws), sums))
        if len(stats) >= 9500 and (sums[:, -1] > 0).sum() >= 2:
            result[scheme] = stats
    for a, b in PAIRS:
        i, j = names.index(a), names.index(b)
        item = dict(
            a=a,
            b=b,
            n=int(mask.sum()),
            a_score=point[i],
            b_score=point[j],
            delta=point[i] - point[j],
            changed=int(((v[:, i] != v[:, j]) & mask).sum()),
        )
        for scheme, z in result.items():
            if len(z) > 1 and item["changed"]:
                item[scheme + "_lo"], item[scheme + "_hi"] = np.quantile(
                    z[:, i] - z[:, j], [0, 1] if scheme == "deletion" else [0.025, 0.975]
                )
        yield item


def read_panel(args, manifest, era, base):
    file = args.network / (era + ".npy")
    require(digest(file) == manifest["panels"][era]["sha256"], "Changes in neural panel")
    all_values = np.load(file, allow_pickle=False)
    require(
        tuple(manifest["methods"]) == METHODS
        and tuple(manifest["seeds"]) == SEEDS
        and manifest["order"] == [task + str(k) for task, k in TARGETS]
        and list(all_values.shape) == manifest["panels"][era]["shape"],
        "Neural schema",
    )
    a, b = ERAS[era]
    grid_for = lambda task, k: np.concatenate([grid(era, yr, task, k) for yr in range(a, b + 1)])
    latest = grid_for("entry", 24)
    require(all_values.shape == (len(latest), 9, 8, 3), "Wrong shape")
    for col, (task, k) in enumerate(TARGETS):
        ix = grid_for(task, k)
        n = len(ix)
        require(
            np.array_equal(latest[:n], ix) and np.isnan(all_values[n:, col]).all(),
            "Grid or tail truncation",
        )
        data = all_values[:n, col].astype(float)
        require(np.isfinite(data).all(), "Missing forecast")
        f = base[(base.lead == k) & (base.task == task)].copy().reset_index(drop=True)
        require(
            f.issue_utc.tolist() == [stamp(t) for t in ix]
            and f.target_utc.tolist()
            == [stamp(t + k - (24 if task == "entry" else 0)) for t in ix],
            "Table keys",
        )
        yield task, k, ix, data, f


def write(out, key, rows):
    pd.DataFrame(rows).to_csv(
        out / (key + ".csv"), mode="x", index=False, lineterminator="\n", float_format="%.12g"
    )


def evaluate(args):
    m = json.loads((args.network / "manifest.json").read_bytes())
    require(
        m["design"] == digest(HERE / "neural.md")
        and m["implementation"] == digest(HERE / "neural.py")
        and len(m["folds"]) == 624
        and set(m["panels"]) == set(ERAS),
        "Incomplete neural archive",
    )
    reg = json.loads((args.out / "forecast.json").read_bytes())
    args.tables.mkdir(exist_ok=False, parents=True)
    rows, comparisons, folds, by_seed = [], [], [], []
    for era, (a, b) in ERAS.items():
        source = args.out / (era + ".csv")
        require(digest(source) == reg["files"][era], "Rolling tables changed")
        base = read(source)
        first, x, kp = archives(args, era)
        for task, k, ix, data, f in read_panel(args, m, era, base):
            prob = task == "entry"
            metric = "Brier" if prob else "RMSE"
            y = label(task, ix - first, k, x[:, 0], kp)
            prefix = dict(era=era, task=task, lead=k)
            predictions = {
                name: f[name].to_numpy() for name in ("native", "inclusive", "linear", "climate")
            }
            for j, method in enumerate(METHODS):
                predictions[method] = data[:, j].mean(axis=1)
                for i, seed in enumerate(SEEDS):
                    rows.append(
                        dict(**prefix, method=method, seed=seed, **metrics(y, data[:, j, i], prob))
                    )
            for key, p in predictions.items():
                rows.append(
                    dict(
                        **prefix,
                        method=key,
                        seed="mean" if key in METHODS else "tabular",
                        **metrics(y, p, prob),
                    )
                )
            if k != 24:
                continue
            q = policy(base[base.task == task])
            keep = f.target_utc.isin(q.target_utc).to_numpy()
            require(
                q.target_utc.tolist() == f.target_utc[keep].tolist() and len(q) == len(f) - 16,
                "Alignment",
            )
            time = pd.DatetimeIndex(pd.to_datetime(q.issue_utc, utc=True))
            z = y[keep]
            pred = {name: v[keep] for name, v in predictions.items()}
            pred["earlier_first"] = q.stale.fillna(q.native).to_numpy()
            for key in ("conv24", "conv72", "patch24", "patch72"):
                pred["carry_" + key] = np.where(q.stale.isna(), pred[key], q.stale)
                pred["now_" + key] = np.where(q.strict.isna(), pred[key], q.strict)
            for group, mask in [
                ("aligned", np.ones(len(q), bool)),
                ("absent", q.strict.isna().to_numpy()),
                ("replaced", q.used.isin([48, 72]).to_numpy()),
            ]:
                tag = dict(
                    **prefix,
                    subset=group,
                    metric=metric,
                    positive=int(z[mask].sum()) if prob else None,
                )
                for item in errors(time, z, mask, pred, prob):
                    comparisons.append(dict(**tag, **item))
                for i, seed in enumerate(SEEDS):
                    for key, method in enumerate(METHODS):
                        p = data[keep, key, i]
                        by_seed.append(
                            dict(
                                **tag,
                                seed=seed,
                                method=method,
                                **{
                                    k1: v
                                    for k1, v in metrics(z[mask], p[mask], prob).items()
                                    if k1 != "positive"
                                },
                            )
                        )
                for year in range(a, b + 1):
                    active = (time.year == year) & mask
                    for name, p in pred.items():
                        folds.append(
                            dict(
                                **prefix,
                                year=year,
                                subset=group,
                                method=name,
                                **metrics(z[active], p[active], prob),
                            )
                        )
        print("Scored all contexts for", era, flush=True)
    for name, values in [
        ("horizons", rows),
        ("contrasts", comparisons),
        ("annual", folds),
        ("seeds", by_seed),
    ]:
        write(args.tables, name, values)


if __name__ == "__main__":
    p = cli()
    p.add_argument("--network", type=Path, required=True)
    p.add_argument("--tables", type=Path, required=True)
    with threadpool_limits(limits=1):
        evaluate(p.parse_args())
