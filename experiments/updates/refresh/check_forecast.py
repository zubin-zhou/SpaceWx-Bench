"""Check the public model API on invented values and, optionally, two fitted runs."""

import csv
from pathlib import Path
import argparse
import numpy as np
from threadpoolctl import threadpool_limits

from forecast import Trained, DATE, DEFAULT, parse_target, sample, load_input
from windows import VIEWS, SEEDS, HERE, check, read, save, sha
from restore import extras, destination
from audit_weights import TOL


def audit(a):
    count = 0
    attempts = 0
    arrays = 0
    records = {}

    def reject(f, *args):
        nonlocal attempts
        attempts += 1
        try:
            f(*args)
        except ValueError:
            return
        raise RuntimeError("Unexpected acceptance")

    a.out.mkdir(exist_ok=False, parents=True)
    for text in (
        "2026-10-01T00:00:00Z",
        "2020-01-03T21:00:00Z",
        "2019-12-31T23:00:00Z",
        "2011-01-04T00:01:00Z",
        "2011-02-29T00:00:00Z",
        "2019-12-31 00:00:00",
        "1974-12-31T15:00:00Z",
    ):
        reject(parse_target, text)
    target = parse_target("2020-01-04T00:00:00Z")
    model = Trained(a.weights, target.year)
    for key in VIEWS:
        file = a.out / (key + ".csv")
        sample(file, target, key)
        x = load_input(file, target, key)
        check(np.isfinite(x).sum() == VIEWS[key].sum(), "Synthetic features")
        for learner in ("tree", "attention", "linear"):
            pred = model.predict(x, key, learner)
            check(
                pred.shape == (1, 4)
                and np.isfinite(pred).all()
                and (pred[:, 2:] >= 0).all()
                and (pred[:, 2:] <= 1).all(),
                "Predictions",
            )
            count += 1
        if key != DEFAULT:
            reject(model.predict, x, key, "attention", "intact")
        else:
            for learner in ("tree", "attention", "linear"):
                for method in ("intact", "dispersed"):
                    expected = np.mean(
                        [model.predict(x, key, learner, method, s) for s in SEEDS], axis=0
                    )
                    check(
                        np.array_equal(expected, model.predict(x, key, learner, method)),
                        "Seed mean",
                    )
                    count += 4
            flags = model.predict(x, key, "tree", "flags")
            edited = x.copy()
            edited[:, 1:, 48:] += 50
            check(
                np.array_equal(flags, model.predict(edited, key, "tree", "flags")),
                "Values entered presence control",
            )
            changed = x.copy()
            changed[:, 0, -1] = 0.0
            reject(model.predict, changed, key, "linear")
            edited[:, 0, 24] = np.nan
            reject(model.predict, edited, key, "tree")
            edited = x.copy()
            edited[:, 1, -1] = 9999.0
            reject(model.predict, edited, key, "attention")
            reject(model.predict, x, key, "attention", "flags")
        with file.open(encoding="ascii", newline="") as stream:
            rows = list(csv.reader(stream))
        before = (target).strftime(DATE)

        def wrong(changed):
            invalid = a.out / "rejected.csv"
            with invalid.open("w", encoding="ascii", newline="") as f:
                csv.writer(f).writerows(changed)
            reject(load_input, invalid, target, key)

        wrong(rows[:-1])
        wrong(rows + [rows[-1]])
        wrong([*rows[:1], *rows[2:], rows[1]])
        wrong([*rows[:-1], [before, *rows[-1][1:]]])
        wrong([*rows[:-1], [*rows[-1][:-1], "NaN"]])
        wrong([*rows[:1], [*rows[1][:1], "", *rows[1][2:]], *rows[2:]])
    for y in range(1975, 2027):
        model = Trained(a.weights, y)
        for tag in extras(y):
            arrays += len(model.load(tag))
        records[y] = model.receipts
    check(arrays == read(HERE / "weights.json")["arrays"], "Checkpoint inventory")
    result = dict(
        checked_arrays=arrays, rejected=attempts, synthetic_calls=count, parameters=records
    )
    if a.restored is not None:
        result["max_error"] = compare(a)
    print("Verified", arrays, "arrays", attempts, "rejections", result.get("max_error"))
    save(a.out / "checks.json", result)


def compare(a):
    check(all((a.network, a.tabular, a.fitted)), "Supply original reference directories")
    maxima = {label: np.zeros(4) for label in ("attention", "tabular", "stress")}
    n = 0
    flags = 0
    changed = []
    for year in range(1975, 2027):
        events = [[], []]
        for group in extras(year):
            dest = destination(a.restored, year, group)
            if group == "stress":
                tag, first, key = "stress", a.fitted / str(year), "natural.npy"
            elif group == "tabular":
                tag, first, key = "tabular", a.tabular / "fitted" / str(year), "predictions.npy"
            elif group.startswith("network"):
                tag, first, key = (
                    "attention",
                    a.network / ("trained" + group[-2:]) / str(year),
                    "predictions.npy",
                )
            else:
                continue
            check(sha(dest / "source.json") == sha(first / "sealed.json"), "Wrong source file")
            for root in (first, dest):
                check(
                    sha(root / key) == read(root / "sealed.json")["artifacts"][key],
                    "Prediction checksum",
                )
            source, rerun = [
                np.load(p / key, allow_pickle=False).astype(float) for p in (first, dest)
            ]
            check(source.shape == rerun.shape, "Dimensions")
            maximum = np.abs(source - rerun).max((0, 1))
            if tag == "tabular":
                maximum = maximum.max(axis=-1)
            if tag != "stress":
                for index, pred in enumerate((source, rerun)):
                    if tag == "tabular":
                        events[index].extend(pred[:, :, 2:, i] for i in (1, 0))
                    else:
                        events[index].append(pred[:, :, 2:])
            maxima[tag] = np.maximum(maxima[tag], maximum)
            n += source.size
        signs = []
        for dense, lin, *seeds in events:
            vals = np.stack([dense, lin, sum(seeds) / 3, *seeds], axis=1)
            signs.append(vals[..., 0] - vals[..., 1])
        flags += signs[0].size
        for k in np.argwhere((signs[0] > 0) != (signs[1] > 0)):
            item = tuple(k)
            first, second = (float(p[item]) for p in signs)
            check(abs(first - second) <= float(TOL[2:].sum()), "Large order change")
            changed.append(
                dict(
                    year=year,
                    row=int(k[0]),
                    model=int(k[1]),
                    view=list(VIEWS)[int(k[2])],
                    original=first,
                    replay=second,
                )
            )
    check(flags == 6 * 13 * 149960, "Nesting checks")
    for label, m in maxima.items():
        check((m < (TOL if label == "attention" else 2.0e-8)).all(), "Prediction drift")
    return dict(
        entries=n,
        nesting_checks=flags,
        changed=changed,
        **{k: v.tolist() for k, v in maxima.items()},
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("weights", "out", "restored", "network", "tabular", "fitted"):
        p.add_argument("--" + k, type=Path, required=k in ("weights", "out"))
    with threadpool_limits(limits=1):
        audit(p.parse_args())
