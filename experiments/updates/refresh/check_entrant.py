"""Validate keyed entries, clock bounds and resistance to changing unoffered values.

Without --cache, use invented data only. With --cache supply the 13 pinned
files ending in --year. The extra checks need no fitted models or network.
"""

import argparse
import csv
from datetime import datetime, timedelta
import io
from pathlib import Path
from unittest.mock import patch
import numpy as np

import entrant as api
from audit_data import views
from windows import check, save


def specifications():
    n = 0
    for name, mask in views().items():
        limit = int(np.flatnonzero(mask.any(0))[-1])
        lead = 97 - limit - 2
        for year in range(1975, 2027):
            tr, test, cutoff = api.grid(year)
            check(tr[-1] + 4 < cutoff < test[0] - 72, "Training bound")
            check(np.array_equal(api.VIEWS[name], mask), "Offered columns")
            check(np.all(np.diff(test) == 3), "Grid interval")
            first = datetime(year, 1, 4)
            end = datetime(year, 10, 1) if year == 2026 else datetime(year + 1, 1, 1)
            for v, expected in [(test[0], first), (test[-1], end - timedelta(hours=3))]:
                row = api.key(year, name, v)
                date = lambda s: s.strftime("%Y-%m-%dT%H:%M:%SZ")
                check(
                    row
                    == [
                        name,
                        date(expected),
                        date(expected - timedelta(hours=lead)),
                        date(expected - timedelta(hours=lead + 2)),
                        date(datetime(year - 1, 12, 5)),
                    ],
                    "Timestamp",
                )
            n += len(test)
    check(n == 149960 * 13, "Key count")
    return n


def changed_inputs():
    # Alter the complete future and every withheld value for the same issue.
    count = 0
    year = 2024
    for name, mask in views().items():
        v = api.grid(year)[1][0]
        offset = v - api.hour(year - 1) - 97
        hours = api.hour(year + 1) - api.hour(year - 1)
        fake = np.arange(hours * 5, dtype=np.float64).reshape(-1, 5)
        measure = np.zeros_like(fake, dtype=bool)
        measure[offset : offset + 72] = mask.T

        def case(full):
            split = api.hour(year) - api.hour(year - 1)

            def decode(data, y):
                return full[:split] if y < year else full[split:]

            with patch.object(api, "yearly", return_value=b""), patch.object(api, "unpack", decode):
                return next(api.scheduled(".", year, name))[1]

        first = case(fake)
        second = case(np.where(measure, fake, -99))
        check(np.array_equal(first, second, equal_nan=True), "Unavailable input changed history")
        check(np.isnan(first[~mask]).all() and np.isfinite(first[mask]).all(), "Offer mask")
        check(first.flags.owndata and first.base is None, "Exposed buffer")
        check(np.array_equal(first[mask], fake[offset : offset + 72].T[mask]), "Time or channel")
        count += 1
    return count


def rejection():
    y = 2026
    view = "h48_24W"
    rows = [api.HEADER] + [api.key(y, view, v) + ["-10", "2", "0.1", "0.2"] for v in api.grid(y)[1]]

    def parse(items):
        stream = io.StringIO()
        csv.writer(stream, lineterminator="\n").writerows(items)
        stream.seek(0)
        return api.read_submission(stream, y, view)

    check(parse(rows).shape == (2160, 4), "Valid entry")
    reject = [
        rows[:-1],
        rows + [rows[-1]],
        [rows[0], rows[2], rows[1], *rows[3:]],
        [rows[0], rows[1], *rows[1:]],
        rows[1:],
        [rows[0][:-1], *rows[1:]],
        [rows[0], rows[1] + [""], *rows[2:]],
    ]
    for i, k in enumerate(
        (
            "all",
            "2026-01-04T03:00:00Z",
            "2026-01-03T03:00:00Z",
            "2026-01-03T00:00:00Z",
            "2025-12-05T01:00:00Z",
            "inf",
            "1e300",
            "-0.1",
            "1.01",
        )
    ):
        bad = rows[1].copy()
        bad[i] = k
        reject.append([rows[0], bad, *rows[2:]])
    for k in ["NaN", "1e309", "", "abc"]:
        reject.append([rows[0], rows[1][:-1] + [k], *rows[2:]])
    for trial in reject:
        try:
            parse(trial)
        except ValueError:
            continue
        raise AssertionError("Malformed submission accepted")
    return len(reject)


def provider(cache, y):
    ref = api.clock(y)
    n = 0
    for name, mask in views().items():
        train, answers = api.fit_examples(cache, y, name)
        check(
            train.shape == (ref["n_fit"], 5, 72) and np.isnan(train[:, ~mask]).all(),
            "Training rows",
        )
        check(
            answers.shape == (len(train), 4) and (answers[:, 2] <= answers[:, 3]).all(), "Targets"
        )
        check(train.flags.owndata and answers.flags.owndata, "Indirect access")
        del train, answers
        total = sum(1 for key, x in api.scheduled(cache, y, name))
        check(total == ref["n_test"], "Missing rows")
        n += total
    return dict(year=y, views=len(views()), train_per_view=ref["n_fit"], test_across_views=n)


def run(out, cache=None, year=2024):
    stats = dict(keys=specifications(), counterfactuals=changed_inputs(), invalid=rejection())
    if cache is not None:
        stats["pinned"] = provider(cache, year)
    save(out, stats)
    print(stats)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--year", type=int, default=2024)
    a = p.parse_args()
    run(a.out, a.cache, a.year)
