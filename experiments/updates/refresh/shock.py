"""Evaluate altered coverage without retraining. One pass writes forecasts. A later pass scores them."""

import os

for k in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"

from pathlib import Path
import time
import numpy as np
from threadpoolctl import threadpool_limits

from windows import (
    HERE,
    check,
    sha,
    save,
    read,
    arguments,
    archive,
    receipt,
    verify,
    array_id,
    history,
    hour,
    grid,
    labels,
    NAMES,
    VIEWS,
    GROUPS,
)
from aggregate import deterministic
from masks import convert, predict, visibility, DONORS
from learn_mask import DESIGN, VIEW, RECIPES

WIND = ("W", *RECIPES, "intact", "dispersed")
OPTIONS = ("old", "D", "on_gap", *WIND, *(m + "_on_empty" for m in WIND))


def inspect(folder, year, clocks):
    f = folder / str(year)
    status = read(f / "sealed.json")
    meta = status["identity"]
    check(
        meta["protocol"] == DESIGN
        and sha(HERE / "resilience.md") == DESIGN
        and meta["learner"] == sha(HERE / "learn_mask.py")
        and meta["estimator"] == sha(HERE / "tabular.py")
        and meta["windows"] == sha(HERE / "windows.py")
        and meta["calendar"] == clocks[str(year)]
        and meta["recipes"] == list(RECIPES),
        "Fit identity",
    )
    check(set(status["artifacts"]) == {"models.npz", "natural.npy"}, "Files")
    verify(f, status["artifacts"])
    z = np.load(f / "natural.npy", allow_pickle=False)
    check(
        z.shape == (meta["calendar"]["n_test"], 7, 4) and array_id(z) == status["output"], "Natural"
    )
    return z


def read_models(path):
    with np.load(path, allow_pickle=False) as f:
        for key in RECIPES:
            estimators = []
            for task in GROUPS:
                tag = f"{key}_{task}_"
                params = {k[len(tag) :]: f[k] for k in f.files if k.startswith(tag)}
                estimators.append(convert(params, 216))
            yield key, estimators


def shifted(z, raw, v, y, donor):
    snapshot = z.copy()
    flags = np.isfinite(z[:, 1:, -24:])
    if donor:
        flags &= visibility(raw, v, y, donor)
        snapshot[:, 1:, -24:][~flags] = np.nan
    design = snapshot[:, VIEWS[VIEW]]
    snapshot[:, 1:, -24:] = flags
    presence = snapshot[:, VIEWS[VIEW]]
    return design, presence, flags.sum((1, 2))


def infer(a):
    raw, _ = archive(a)
    lock = read(a.data / "clocks.json")
    a.out.mkdir(exist_ok=False, parents=True)
    outputs = {}
    start = time.monotonic()
    for year in range(a.first, a.last + 1):
        base = inspect(a.fitted, year, lock)
        src = a.fitted / str(year)
        v = grid(year)[1]
        histories = history(raw, v)
        learners = list(read_models(src / "models.npz"))
        forecast = np.empty((len(v), 23, len(learners), 4), dtype="<f8")
        counts = np.empty((len(v), 23), dtype="u1")
        for j, yr in enumerate((0, *DONORS)):
            numeric, presence, count = shifted(histories, raw, v, year, yr)
            counts[:, j] = count
            for idx, (name, model) in enumerate(learners):
                view = presence if name == "flags" else numeric
                forecast[:, j, idx] = predict(model, view)
            keep = counts[:, 0] == count
            check(
                np.allclose(forecast[keep, j], base[keep], atol=1.0e-12, rtol=0.0), "No-op control"
            )
        p = a.out / f"{year}.npz"
        deterministic(p, dict(coverage=counts, forecasts=forecast))
        outputs[year] = dict(
            n=len(v),
            fit=sha(src / "sealed.json"),
            predictions=array_id(forecast),
            visible=array_id(counts, "u1"),
        )
        print(year, forecast.size, round(time.monotonic() - start), flush=True)
    save(
        a.out / "seal.json",
        dict(
            first=a.first,
            last=a.last,
            code=sha(Path(__file__)),
            design=DESIGN,
            years=outputs,
            artifacts=receipt(a.out, [a.out / f"{year}.npz" for year in outputs]),
        ),
    )


def first_estimators(path, year, clocks):
    folder = path / "fitted" / str(year)
    record = read(folder / "sealed.json")
    check(record["identity"]["calendar"] == clocks[str(year)], "Earlier and later calendars differ")
    check(
        sha(folder / "predictions.npy") == record["artifacts"]["predictions.npy"],
        "Tabular forecast",
    )
    original = np.load(folder / "predictions.npy", allow_pickle=False)
    return [original[:, NAMES.index(tag), :, 1] for tag in ("h48", "h48_24D")]


def summarize(a):
    check(a.first == 1997 and a.last in (2025, 2026), "Years")
    raw, k = archive(a)
    ref = read(a.forecasts / "seal.json")
    check(
        ref["first"] == 1997
        and ref["last"] == a.last
        and ref["design"] == DESIGN
        and ref["code"] == sha(Path(__file__)),
        "Input key",
    )
    verify(a.forecasts, ref["artifacts"])
    history_lock = read(a.masked / "sealed.json")
    verify(a.masked, history_lock["artifacts"])
    clocks = read(a.data / "clocks.json")
    shape = (a.last - 1996, 14)
    table = dict(
        n=np.zeros((*shape,), dtype="<i8"),
        complete=np.zeros((*shape, 23), dtype="<i8"),
        empty=np.zeros((*shape, 23), dtype="<i8"),
        loss=np.zeros((*shape, 23, len(OPTIONS), 4)),
    )
    coverage = []
    for j in range(len(table["n"])):
        y = 1997 + j
        observed = inspect(a.fitted, y, clocks)
        f = a.fitted / str(y) / "sealed.json"
        info = ref["years"][str(y)]
        check(info["fit"] == sha(f), "Fit")
        old, d = first_estimators(a.tabular, y, clocks)
        training = read(f)
        for case, row in training["experiments"].items():
            coverage.append(
                dict(
                    year=y,
                    learner=case,
                    n=clocks[str(y)]["n_fit"],
                    selected=row.get("chosen", 0),
                    new_gaps=row["new_gaps"],
                    affected=row.get("affected", 0),
                    original_complete=row["complete_before"],
                    complete=row["complete_after"],
                )
            )
        with np.load(a.forecasts / f"{y}.npz", allow_pickle=False) as f1:
            forecasts = f1["forecasts"]
            counts = f1["coverage"]
        check(
            array_id(forecasts) == info["predictions"]
            and array_id(counts, "u1") == info["visible"]
            and np.allclose(observed, forecasts[:, 0], atol=1.0e-12, rtol=0.0),
            "Issued forecasts",
        )
        with np.load(a.masked / f"{y}.npz", allow_pickle=False) as f2:
            w = f2["predictions"]
            added = f2["additional"]
        check(
            np.array_equal(counts[:, 0, None].astype(int) - counts, added)
            and array_id(w) == history_lock["years"][str(y)]["predictions"],
            "Matched masks",
        )
        v = grid(y)[1]
        targets = labels(raw, k, v)
        block = (v - hour(y)) // 672
        for b in range(14):
            take = block == b
            table["n"][j, b] = take.sum()
            num = counts[take]
            seen = num == 96
            none = num == 0
            table["complete"][j, b] = seen.sum(0)
            table["empty"][j, b] = none.sum(0)
            data = forecasts[take]
            candidates = [
                w[take],
                *np.moveaxis(data, 2, 0),
                data[:, :, 1:4].mean(2),
                data[:, :, 4:7].mean(2),
            ]
            old_view = np.broadcast_to(old[take, None, :], w[take].shape)
            dst = np.broadcast_to(d[take, None, :], w[take].shape)
            choice = [
                old_view,
                dst,
                np.where(seen[:, :, None], candidates[0], old_view),
                *candidates,
                *[np.where(none[:, :, None], old_view, val) for val in candidates],
            ]
            check(len(choice) == len(OPTIONS), "Model count")
            for m, forecast in enumerate(choice):
                table["loss"][j, b, :, m] = ((forecast - targets[take, None, :]) ** 2).sum(0)
    a.out.mkdir(exist_ok=False, parents=True)
    from inference import dump

    dump(a.out, "training", coverage)
    deterministic(a.out / "resilience.npz", table)
    save(
        a.out / "resilience.json",
        dict(
            start=a.first,
            stop=a.last,
            design=DESIGN,
            methods=OPTIONS,
            donors=DONORS,
            training=sha(a.out / "training.csv"),
            keys=int(table["n"].sum()),
            entries={k: array_id(v, v.dtype.str) for k, v in table.items()},
        ),
    )
    print(sha(a.out / "resilience.json"))


if __name__ == "__main__":
    p = arguments(__doc__)
    p.set_defaults(first=1997)
    p.add_argument("mode", choices=("infer", "score"))
    for opt in ("data", "fitted", "tabular", "masked", "forecasts"):
        p.add_argument("--" + opt, type=Path, required=opt in ("data", "fitted"))
    a = p.parse_args()
    check(1997 <= a.first <= a.last <= 2026, "Scope")
    with threadpool_limits(limits=1):
        if a.mode == "infer":
            infer(a)
        else:
            check(
                a.tabular and a.masked and a.forecasts,
                "Provide --tabular, --masked and --forecasts",
            )
            summarize(a)
