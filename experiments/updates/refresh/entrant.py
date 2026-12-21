"""Enter an issue-level forecaster on the original annual D2 grid.

Only the assigned view reaches the forecasting function. Each call carries
one case. Training inputs and all label arrays are copies. Use a trusted
research environment. No security or blindness guarantee is made.
"""

import argparse
import csv
import hashlib
import io
from pathlib import Path

import numpy as np
from threadpoolctl import threadpool_limits

from windows import (
    GROUPS,
    HERE,
    NAMES,
    VIEWS,
    YEARS,
    array_id,
    check,
    digest,
    grid,
    hour,
    labels,
    read,
    save,
    sha,
    stamp,
    test_stop,
)
from inference import dump, generate, ranges, scales
from report import statistics

PANEL = HERE / "data" / "panel"
HEADER = [
    "view",
    "target_utc",
    "issue_utc",
    "last_input_start_utc",
    "fit_cutoff_exclusive",
    *GROUPS,
]
FILL = [99999, 9999, 999.9, 999.9, 999.9]
BASES = ["tree", "linear", "attention"]
# Per-prediction reissue tolerances. A Brier difference is bounded by twice
# the maximum probability difference. RMSE is 1-Lipschitz in the maximum error.
NEURAL = (0.003, 0.0002, 0.00004, 0.00004)
WIDTH = 328


def yearly(cache, year):
    keys = HERE / "years.json"
    check(sha(keys) == YEARS, "Source list")
    name = "omni2_2026_Jan-Sep.dat" if year == 2026 else f"omni2_{year}.dat"
    data = (Path(cache) / name).read_bytes()
    check(
        len(data) == WIDTH * (test_stop(year) - hour(year))
        and digest(data) == read(keys)[str(year)],
        "Need original pinned source " + name,
    )
    return data


def unpack(raw, start, verify=False):
    # Kp is unnecessary for inference. Use a separate call in training or grading.
    cols = [0, 1, 2, 40, 24, 23, 16, 8] + ([38] if verify else [])
    z = np.loadtxt(io.BytesIO(raw), usecols=cols, ndmin=2)
    rows = np.arange(len(z))
    check(
        len(z) * WIDTH == len(raw)
        and (z[:, 0] == start).all()
        and (z[:, 1] == rows // 24 + 1).all()
        and (z[:, 2] == rows % 24).all(),
        "Unexpected hourly identifiers",
    )
    v = z[:, 3:8].copy()
    v[v == FILL] = np.nan
    check(np.isfinite(v[:, 0]).all() and not np.isinf(v).any(), "Dst or wind")
    if not verify:
        return v
    k = np.rint(z[:, 8] * 0.3)
    check((k >= 0).all() and (k <= 27).all() and (np.rint(k * 10 / 3) == z[:, 8]).all(), "Kp")
    return np.column_stack((v, k / 3))


def clock(year):
    path = PANEL / "clocks.json"
    check(sha(path) == read(PANEL / "summary.json")["clocks"], "Calendar file")
    return read(path)[str(year)]


def fit_examples(cache, year, view):
    # The first 72 h issue follows the first input. Include the previous December.
    tr, _, cutoff = grid(year)
    parts = []
    for y in range(year - 12, year):
        stop = min(hour(y + 1), cutoff)
        data = yearly(cache, y)[: (stop - hour(y)) * WIDTH]
        parts.append(unpack(data, y, verify=True))
    full = np.vstack(parts)
    at = tr - hour(year - 12)
    x = full[at[:, None] - np.arange(97, 25, -1), :5].transpose(0, 2, 1).copy()
    truth = labels(full[:, :5], full[:, 5], at)
    ref = clock(year)
    check(
        tr[-1] + 4 < cutoff < hour(year)
        and array_id(x) == ref["fit_inputs"]
        and array_id(tr, "<i8") == ref["fit_keys"]
        and array_id(truth) == ref["train_labels"],
        "Training identities",
    )
    x[:, ~VIEWS[view]] = np.nan
    return x, truth.copy()


def issued(v, mask):
    last = v - 97 + int(np.flatnonzero(mask.any(axis=0))[-1])
    return last + 2, last


def key(year, view, v):
    t, last = issued(v, VIEWS[view])
    return [view, stamp(v), stamp(t), stamp(last), stamp(hour(year - 1, 12, 5))]


def scheduled(cache, year, view):
    mask = VIEWS[view]
    _, targets, _ = grid(year)
    _, last = issued(targets[-1], mask)
    old = unpack(yearly(cache, year - 1), year - 1)
    end = (last + 1 - hour(year)) * WIDTH
    new = unpack(yearly(cache, year)[:end], year)
    records = np.vstack((old, new))
    features, cols = np.where(mask)
    h = hashlib.sha256()
    for v in targets:
        # Index only the allowed channel and hour pairs. Nothing else is exposed.
        x = np.full((5, 72), np.nan)
        x[features, cols] = records[v - 97 + cols - hour(year - 1), features]
        z = x[mask].astype("<f8")
        z[np.isnan(z)] = np.nan
        h.update(z.tobytes())
        yield key(year, view, v), x
    check(h.hexdigest() == clock(year)["test_views"][view], "View checksum")


def valid(values):
    a = np.array(values, dtype=float, copy=True)
    check(
        a.shape == (4,) and np.isfinite(a).all() and (a[2:] >= 0).all() and (a[2:] <= 1).all(),
        "Supply two finite point forecasts and two probabilities",
    )
    with np.errstate(over="ignore"):
        check(np.isfinite(np.square(a) * 10000).all(), "Loss outside numeric range")
    return a


def predict(cache, year, view, file, factory):
    """Call factory(year, view_name, offered, x_train, y_train) and then its predictor.
    Each predictor call takes a single (5, 72) input in Dst, V, density, Bz, |B| order.
    """
    data, truth = fit_examples(cache, year, view)
    one = factory(year, view, VIEWS[view].copy(), data, truth)
    return emit(cache, year, view, file, one)


def emit(cache, year, view, file, one):
    with Path(file).open("x", encoding="ascii", newline="") as fp:
        writer = csv.writer(fp, lineterminator="\n")
        writer.writerow(HEADER)
        n = 0
        for info, x in scheduled(cache, year, view):
            writer.writerow([*info, *valid(one(x)).tolist()])
            n += 1
    print(year, view, n, sha(Path(file)))


def read_submission(stream, year, view):
    rows = csv.reader(stream, strict=True)
    check(next(rows, None) == HEADER, "Forecast columns")
    result = []
    for v in grid(year)[1]:
        row = next(rows, None)
        check(row and len(row) == len(HEADER) and row[:5] == key(year, view, v), "Forecast key")
        result.append(valid(row[5:]))
    check(next(rows, None) is None, "Extra forecast row")
    return np.array(result)


def grade(cache, year, view, file, destination):
    # Freeze and validate all predictions before computing the verification.
    blob = Path(file).read_bytes()
    with io.StringIO(blob.decode("ascii"), newline="") as stream:
        submitted = read_submission(stream, year, view)
    targets = grid(year)[1]
    raw = unpack(yearly(cache, year), year, verify=True)
    y = labels(raw[:, :5], raw[:, 5], targets - hour(year))
    check(y.shape == submitted.shape, "Outcomes")
    blocks = (targets - hour(year)) // (28 * 24)
    n = np.bincount(blocks, minlength=14)
    losses = (submitted - y) ** 2
    sums = np.stack([losses[blocks == b].sum(0) for b in range(14)])
    _, reference = statistics(PANEL)
    i, j = year - 1975, NAMES.index(view)
    check(np.array_equal(n, reference["n"][i]), "Scored grid")
    events = np.stack([y[blocks == b, 2:].sum(0) for b in range(14)])
    check(np.array_equal(events, reference["events"][i]), "Events")
    original = reference["squares"][i, :, :3, j, :]
    together = np.concatenate((sums[:, None, :], original), axis=1)
    scores = []
    for span in (28, 56):
        values, unit, annual = generate(n[None, :], together[None, :], span)
        native = scales(values)
        contrast = ranges(
            native[:, :1] - native[:, 1:], unit[:, :1] - unit[:, 1:], annual[:, :1] - annual[:, 1:]
        )
        for b, base in enumerate(BASES):
            for q, task in enumerate(GROUPS):
                eps = (NEURAL[q] if base == "attention" else 2.0e-8) * (1 if q < 2 else 2)
                gap = contrast[b * 4 + q]
                scores.append(
                    dict(
                        year=year,
                        view=view,
                        n=len(targets),
                        span=span,
                        task=task,
                        metric="RMSE" if q < 2 else "Brier",
                        score=native[0, 0, q],
                        comparator=base,
                        baseline=native[0, b + 1, q],
                        reissue_tolerance=eps,
                        within_tolerance=int(abs(gap["delta"]) <= eps),
                        **gap,
                    )
                )
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    dump(destination, "scores", scores)
    save(
        destination / "report.json",
        dict(
            year=year,
            view=view,
            rows=len(targets),
            submission=digest(blob),
            nesting_violations=int((submitted[:, 2] > submitted[:, 3]).sum()),
            scores=sha(destination / "scores.csv"),
        ),
    )
    print("Issue scores", year, view, len(targets), native[0, 0].tolist())
    return scores


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("command", choices=("example", "score"))
    p.add_argument("file", type=Path)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--year", type=int, required=True, choices=range(1975, 2027), metavar="YEAR")
    p.add_argument("--view", choices=NAMES, required=True)
    p.add_argument("--weights", type=Path)
    p.add_argument("--learner", choices=BASES, default="linear")
    p.add_argument("--out", type=Path)
    a = p.parse_args()
    if a.command == "example":
        check(a.weights is not None and a.out is None, "Set --weights for the example")
        from forecast import Trained

        fixed = Trained(a.weights, a.year)
        emit(
            a.cache, a.year, a.view, a.file, lambda x: fixed.predict(x[None], a.view, a.learner)[0]
        )
    else:
        check(a.out is not None and a.weights is None, "Set --out to score forecasts")
        grade(a.cache, a.year, a.view, a.file, a.out)


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        main()
