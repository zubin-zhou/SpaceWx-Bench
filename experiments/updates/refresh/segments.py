"""Score sealed feed transfers. Retain sufficient statistics, including boundaries."""

from pathlib import Path
import numpy as np
from aggregate import deterministic
from windows import (
    HERE,
    check,
    sha,
    verify,
    labels,
    array_id,
    hour,
    grid,
    arguments,
    archive,
    save,
    read,
)
from transit import BURSTS, INPUTS, DESIGN, OPTIONS, ROUTES, PATHS


def expand(data):
    raw = data["forecasts"]
    coverage = data["coverage"]
    old = np.broadcast_to(data["old"][:, None, None, None, :], raw[..., 0, :].shape)
    dst = np.broadcast_to(data["D"][:, None, None, None, :], old.shape)
    values = [
        *np.moveaxis(raw, 4, 0),
        raw[..., 2:5, :].mean(4),
        raw[..., 5:8, :].mean(4),
        old,
        dst,
        np.where(coverage[..., None] < 96, old, raw[..., 0, :]),
        np.where(coverage[..., None] == 0, old, raw[..., 0, :]),
    ]
    check(len(values) == len(OPTIONS), "Methods")
    return np.stack(values, axis=4)


def run(a):
    spec = read(a.forecasts / "transfer.json")
    check(
        spec["plan"] == DESIGN == sha(HERE / "transfer.md")
        and spec["source"] == INPUTS
        and spec["routes"] == list(ROUTES)
        and spec["feeds"] == list(PATHS)
        and spec["code"] == sha(HERE / "relay.py")
        and spec["schema"] == sha(HERE / "transit.py"),
        "Transfer experiment",
    )
    verify(a.forecasts, spec["files"])
    x, kp = archive(a)
    stats = {}
    roster = {}
    for tag, (left, right, start, end) in BURSTS.items():
        for y in range(start, end + 1):
            f = a.forecasts / f"{tag}_{y}.npz"
            with np.load(f, allow_pickle=False) as source:
                data = {k: source[k] for k in source.files}
            check(
                {n: array_id(m, m.dtype.str) for n, m in data.items()} == spec["keys"][f.name],
                "Forecast archive",
            )
            all_hours = np.arange(max(left, hour(y)), min(right, hour(y + 1)), 3)
            allowed = np.isin(all_hours, grid(y)[1])
            after = all_hours[allowed]
            dates = after[(after - 73 >= left) & (after + 3 <= right)]
            check(np.array_equal(dates, data["keys"]) and len(dates) > 0, "Support")
            roster[f.name] = dict(
                possible=len(all_hours),
                reset=int((~allowed).sum()),
                boundary=len(after) - len(dates),
                scored=len(dates),
            )
            outcomes = labels(x, kp, dates)
            values = expand(data)
            check(
                np.isfinite(values).all()
                and (values[..., 2:] >= 0).all()
                and (values[..., 2:] <= 1).all(),
                "Values",
            )
            size = data["coverage"]
            check(size.max() <= 96 and np.array_equal(size[..., 1], size[..., 2]), "Positions")
            error = np.square(values - outcomes[:, None, None, None, None])
            shape = (end - start + 1, 14)
            block = (dates - hour(y)) // 672
            for label, matrix in {
                "n": np.ones(len(dates), dtype=np.int64),
                "loss": error,
                "complete": size == 96,
                "empty": size == 0,
                "observed": size,
                "events": outcomes[:, 2:],
            }.items():
                name = tag + "_" + label
                if name not in stats:
                    stats[name] = np.zeros(
                        (*shape, *matrix.shape[1:]), dtype="<f8" if label == "loss" else "<i8"
                    )
                for b in range(14):
                    stats[name][y - start, b] = matrix[block == b].sum(axis=0)
    check(set(roster) == set(spec["keys"]) == set(spec["files"]), "Missing segment")
    a.out.mkdir(parents=True, exist_ok=False)
    deterministic(a.out / "segments.npz", stats)
    save(
        a.out / "segments.json",
        dict(
            plan=DESIGN,
            seal=sha(a.forecasts / "transfer.json"),
            calendar=roster,
            methods=OPTIONS,
            arrays={name: array_id(m, m.dtype.str) for name, m in stats.items()},
        ),
    )
    print(sha(a.out / "segments.json"), sum(row["scored"] for row in roster.values()))


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--forecasts", type=Path, required=True)
    run(p.parse_args())
