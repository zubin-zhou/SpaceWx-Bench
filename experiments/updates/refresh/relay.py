"""Zero-shot transfer of the new W observations. No verification or MagNet indices."""

import os

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"

from pathlib import Path
import csv
import io
import time
from zipfile import ZipFile

import numpy as np
from threadpoolctl import threadpool_limits

from windows import HERE, check, arguments, archive, grid, read, save, sha, array_id, receipt
from masks import original, models, predict
from shock import inspect, first_estimators, read_models
from aggregate import deterministic
from transit import BURSTS, GATES, LAGS, DESIGN, INPUTS, PATHS, ROUTES


def external(folder):
    spec = read(HERE / "streams-inputs.json")
    source = folder / "private.zip"
    check(
        sha(HERE / "streams-inputs.json") == INPUTS and sha(source) == spec["archives"]["private"],
        "MagNet checksum",
    )
    minute = {
        k: np.full(((end - begin) * 60, 4), np.nan) for k, (begin, end, _, _) in BURSTS.items()
    }
    seen = {k: np.zeros(len(v), dtype=bool) for k, v in minute.items()}
    with ZipFile(source) as z, z.open("private/solar_wind.csv") as f:
        rows = csv.reader(io.TextIOWrapper(f, encoding="ascii", newline=""), strict=True)
        head = next(rows)
        ix = [head.index(v) for v in ("speed", "density", "bz_gsm", "bt")]
        for row in rows:
            segment, stamp = row[:2]
            days, _, clock = stamp.split()
            h, m, s = map(int, clock.split(":"))
            pos = int(days) * 1440 + h * 60 + m
            check(
                0 <= h < 24 and 0 <= m < 60 and s == 0 and 0 <= pos < len(minute[segment]),
                "Minute key",
            )
            values = [float(row[j] or "nan") for j in ix]
            if seen[segment][pos]:
                check(
                    np.array_equal(minute[segment][pos], values, equal_nan=True),
                    "Conflicting minute",
                )
            minute[segment][pos] = values
            seen[segment][pos] = True
    for k, x in minute.items():
        ref = spec["segments"][k]
        valid = np.isfinite(x).all(1)
        check(
            valid.sum() == ref["joint"]
            and seen[k].sum() == ref["minutes"]
            and not np.isinf(x).any(),
            "Minute totals",
        )
        n = valid.reshape(-1, 60).sum(1)
        x[~valid] = 0.0
        vals = x.reshape(-1, 60, 4).sum(1) / np.maximum(n, 1)[:, None]
        data = {}
        for limit in GATES:
            y = np.where(n[:, None] >= limit, vals, np.nan)
            check(
                array_id(y) == ref["inputs"]["M" + str(limit)]["sha256"],
                "Previously checked hourly panel",
            )
            data[limit] = y
        print(k, ref["hours"], "hours match", flush=True)
        yield k, data


def inputs(x, v):
    # Build only h48_24W. No older lead and no D update enter these columns.
    past = x[v[:, None] - np.arange(73, 49, -1)]
    update = x[v[:, None] - np.arange(49, 25, -1), 1:]
    return past, update


def features(prior, new):
    return np.hstack(
        [
            prior[:, :, 0],
            np.concatenate([prior[:, :, 1:], new], axis=1)
            .transpose(0, 2, 1)
            .reshape(len(prior), 192),
        ]
    )


def annual(a, x, z, series, y, calendar):
    left, right, _, _ = BURSTS[z]
    dates = grid(y)[1]
    times = (dates - 73 >= left) & (dates + 3 <= right)
    v = dates[times]
    check(len(v) > 0 and v.min() - 73 >= left and v.max() + 3 <= right, "Segment")
    past, new = inputs(x, dates)
    home, typical = original(a.tabular, y, features(past, new))
    base = inspect(a.fitted, y, calendar)
    old, d = first_estimators(a.tabular, y, calendar)
    loaded = [("W", models(home, 216)), *read_models(a.fitted / str(y) / "models.npz")]
    check(tuple(q[0] for q in loaded) == ROUTES, "Learners")
    past = past[times]
    new = new[times]
    count = np.zeros((len(v), 3, 2, 4), dtype="u1")
    predictions = np.empty((len(v), 3, 2, 4, 8, 4))
    seen = {}
    for g, gate in enumerate(GATES):
        for lag_index, lag in enumerate(LAGS):
            index = v[:, None] - left - lag - np.arange(49, 25, -1)
            check(index.min() >= 0 and np.all(index[:, -1] + left + 2 <= v - 24), "Arrival")
            other = series[gate][index]
            both = np.isfinite(other) & np.isfinite(new)
            target = [new, np.where(both, new, np.nan), np.where(both, other, np.nan), other]
            for p, source in enumerate(target):
                flags = np.isfinite(source)
                count[:, g, lag_index, p] = flags.sum((1, 2))
                numeric = features(past, source)
                presence = features(past, flags)
                for j, (key, model) in enumerate(loaded):
                    matrix = presence if key == "flags" else numeric
                    code = (key, array_id(matrix))
                    if code not in seen:
                        seen[code] = predict(model, matrix)
                    predictions[:, g, lag_index, p, j] = seen[code]
    check(np.array_equal(count[:, :, :, 1], count[:, :, :, 2]), "Presence matched")
    check(np.array_equal(predictions[:, :, :, 1, 1], predictions[:, :, :, 2, 1]), "Flags only")
    check(
        np.allclose(predictions[:, :, :, 0, 0], typical[times, None, None], rtol=0.0, atol=1.0e-12)
        and np.allclose(
            predictions[:, :, :, 0, 1:], base[times, None, None], rtol=0.0, atol=1.0e-12
        ),
        "O forecasts",
    )
    if z == "test_a":
        check(not count[:, 2, :, 1:].any(), "Empty case")
    return dict(keys=v, coverage=count, forecasts=predictions, old=old[times], D=d[times])


def run(a):
    check(sha(HERE / "transfer.md") == DESIGN and a.last >= 2020, "Time scope")
    raw, _ = archive(a)
    calendar = read(a.data / "clocks.json")
    a.out.mkdir(exist_ok=False, parents=True)
    first = time.monotonic()
    outputs = {}
    for k, series in external(a.magnet):
        left, right, begin, end = BURSTS[k]
        available = 0
        for y in range(begin, end + 1):
            d = annual(a, raw, k, series, y, calendar)
            available += len(d["keys"])
            f = a.out / f"{k}_{y}.npz"
            deterministic(f, d)
            outputs[f.name] = {name: array_id(val, val.dtype.str) for name, val in d.items()}
            print(k, y, available, int(time.monotonic() - first), flush=True)
    save(
        a.out / "transfer.json",
        dict(
            plan=DESIGN,
            source=INPUTS,
            keys=outputs,
            routes=ROUTES,
            feeds=PATHS,
            code=sha(Path(__file__)),
            schema=sha(HERE / "transit.py"),
            files=receipt(a.out, [a.out / k for k in outputs]),
        ),
    )


if __name__ == "__main__":
    p = arguments(__doc__)
    for field in ("fitted", "tabular", "data", "magnet"):
        p.add_argument("--" + field, type=Path, required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
