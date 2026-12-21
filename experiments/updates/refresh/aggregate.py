"""Convert sealed forecasts into additive statistics. Test labels enter only here.
Retain the native unit for scores and its square for sums/allocations.
"""

import csv
import io
from pathlib import Path
import zipfile

import numpy as np

from windows import (
    HERE,
    PLAN,
    check,
    sha,
    array_id,
    read,
    save,
    arguments,
    arrays,
    archive,
    labels,
    history,
    complete,
    grid,
    hour,
    GROUPS,
    NAMES,
    LEADS,
    SEEDS,
    PAIR,
    verify,
)

CHOICE = "d6e4324bd0af40d6742ba1966617f84250848440a2453e2bd0766ed83c538663"
MODELS = ("tree", "linear", "attention", "seed11", "seed37", "seed71")
PARTS = ("h72", "h48", "h24")
CUTS = ("midnight", "no_exclusion", "exclusion")
FIELDS = (
    "year",
    "old",
    "new",
    "complete",
    "block",
    "early",
    "n",
    "learner",
    "task",
    "base",
    "D",
    "W",
    "B",
)
START = 1975


def deterministic(file, columns):
    # Use the same host-independent archive metadata; hashes refer to the data arrays.
    with zipfile.ZipFile(file, "x") as z:
        for key, value in columns.items():
            stream = io.BytesIO()
            np.save(stream, value, allow_pickle=False)
            z.writestr(
                zipfile.ZipInfo(key + ".npy"),
                stream.getvalue(),
                compress_type=zipfile.ZIP_DEFLATED,
                compresslevel=6,
            )


def read_forecast(source, key, year, cal, seals):
    folder = source / key / str(year)
    path = folder / "sealed.json"
    record = read(path)
    form = record["identity"]
    check(form["protocol"] == PLAN and form["calendar"] == cal, "Wrong issue or input")
    check(form["names"] == list(NAMES) and form["targets"] == list(GROUPS), "Columns")
    cpu = key == "fitted"
    check(
        form["learner"] == sha(HERE / ("tabular.py" if cpu else "attention.py"))
        and form["calendar_code"] == sha(HERE / "windows.py"),
        "Implementation",
    )
    if cpu:
        check(form["models"] == ["linear", "tree"], "Learners")
    else:
        check(key == "trained" + str(form["seed"]) and record["report"]["epochs"] == 20, "Member")
    check(set(record["artifacts"]) == {"weights.npz", "predictions.npy"}, "Missing files")
    verify(folder, record["artifacts"])
    raw = np.load(folder / "predictions.npy", allow_pickle=False)
    dims = (cal["n_test"], 13, 4)
    check(
        raw.shape == ((*dims, 2) if cpu else dims) and raw.dtype.str == ("<f8" if cpu else "<f4"),
        "Format",
    )
    check(
        record["prediction"] == array_id(raw, raw.dtype.str) and np.isfinite(raw).all(), "Integrity"
    )
    check(((raw[:, :, 2:] >= 0) & (raw[:, :, 2:] <= 1)).all(), "Probability")
    seals[f"{key}/{year}"] = sha(path)
    return raw.astype(np.float64, copy=False)


def average(root, forest, year, cal, seals):
    dense = read_forecast(forest, "fitted", year, cal, seals)
    seeds = [read_forecast(root, f"trained{k}", year, cal, seals) for k in SEEDS]
    return np.stack((dense[:, :, :, 1], dense[:, :, :, 0], sum(seeds) / len(seeds), *seeds), axis=1)


def matrix(f, ncol):
    return np.zeros((f, ncol, 6, 13, 4), dtype="<f8")


def exclusion(z):
    # A disturbed hour at t-25+j excludes j possible entry times starting with t.
    return np.max((z[:, 0, -24:] <= -50) * np.arange(24), axis=1)


def choice_rows(writer, sq, year, ok, block, v):
    early = v + 4 < hour(year, 12, 5)
    for old, new in PAIR:
        ids = [NAMES.index(f"h{old}"), *[NAMES.index(f"h{old}_{new}{k}") for k in "DWB"]]
        known = ok[:, LEADS.index(old)]
        check(known.dtype == bool, "Older input status")
        code = known * 40 + block * 2 + early
        for token in np.unique(code):
            flag = code == token
            state, part = divmod(int(token), 40)
            b, use = divmod(part, 2)
            slices = sq[flag, :3][:, :, ids].sum(axis=0)
            head = (year, old, new, state, b, use, int(flag.sum()))
            for j, name in enumerate(MODELS[:3]):
                for t, task in enumerate(GROUPS):
                    writer.writerow([*head, name, task, *slices[j, :, t].tolist()])


def one_year(raw, year, forecast, state, writer):
    i = year - START
    train, v, cut = grid(year)
    x, k = raw
    y = labels(x, k, v)
    observed = history(x, v)
    flags = complete(observed)
    square = (forecast - y[:, None, None, :]) ** 2
    older = labels(x[:cut], k[:cut], train)
    persistence = observed[:, 0, [23, 47, 71]]
    controls = np.column_stack(((y - older.mean(axis=0)) ** 2, (persistence - y[:, :1]) ** 2))
    block = (v - hour(year)) // (28 * 24)
    for b in np.unique(block):
        sub = block == b
        state["n"][i, b] = sub.sum()
        state["squares"][i, b] = square[sub].sum(0)
        state["events"][i, b] = y[sub, 2:].sum(0)
        state["controls"][i, b] = controls[sub].sum(0)
    # Eight natural completeness patterns plus independent sensitivity subsets.
    token = (flags * np.array([4, 2, 1])).sum(1)
    excluded = exclusion(observed)
    state["excluded"][i] = np.bincount(excluded, minlength=24)
    cuts = [token == q for q in range(8)] + [v % 24 == 0, excluded == 0, excluded > 0]
    for j, sub in enumerate(cuts):
        state["subset_n"][i, j] = sub.sum()
        state["subset_sq"][i, j] = square[sub].sum(0)
        state["subset_events"][i, j] = y[sub, 2:].sum(0)
        state["subset_controls"][i, j] = controls[sub].sum(0)
    check(state["n"][i].sum() == state["subset_n"][i, :8].sum() == len(v), "Calendar")
    choice_rows(writer, square, year, flags, block, v)


def studies(n):
    return dict(
        n=np.zeros((n, 14), "<i8"),
        events=np.zeros((n, 14, 2), "<i8"),
        squares=matrix(n, 14),
        controls=np.zeros((n, 14, 7), "<f8"),
        subset_n=np.zeros((n, 11), "<i8"),
        subset_events=np.zeros((n, 11, 2), "<i8"),
        subset_sq=matrix(n, 11),
        subset_controls=np.zeros((n, 11, 7), "<f8"),
        excluded=np.zeros((n, 24), "<i8"),
    )


def derive(a):
    check(
        sha(HERE / "choice.md") == CHOICE and a.first == START and a.last in (2025, 2026), "Design"
    )
    raw = archive(a)
    state = studies(a.last - START + 1)
    seals = {}
    tasks = {}
    a.out.mkdir(parents=True, exist_ok=False)
    bundle = a.out / "cells.csv"
    with bundle.open("x", encoding="ascii", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(FIELDS)
        for y in range(START, a.last + 1):
            cal = arrays(raw, y)[-1]
            tasks[y] = cal
            forecast = average(a.network, a.tabular, y, cal, seals)
            one_year(raw, y, forecast, state, writer)
    results = a.out / "losses.npz"
    deterministic(results, state)
    save(a.out / "clocks.json", tasks)
    save(a.out / "seals.json", seals)
    stats = dict(
        start=START,
        stop=a.last,
        protocol=PLAN,
        choice=CHOICE,
        names=NAMES,
        models=MODELS,
        targets=GROUPS,
        keys=int(state["n"].sum()),
        cells=sha(bundle),
        clocks=sha(a.out / "clocks.json"),
        entries={k: array_id(v, v.dtype.str) for k, v in state.items()},
    )
    save(a.out / "summary.json", stats)
    print(stats["keys"], len(seals), sha(a.out / "summary.json"))


if __name__ == "__main__":
    p = arguments(__doc__)
    p.add_argument("--tabular", type=Path, required=True)
    p.add_argument("--network", type=Path, required=True)
    derive(p.parse_args())
