"""Regression tests for warning times and CSV entry, using the standard library.

The default is fully synthetic. With --reference and --cache we also submit
the three native services as if they were new predictions and compare every
threshold and score with the corresponding result in the public tables.
"""

import argparse
from collections import Counter
import csv
import gzip
import json
from math import isclose
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from alerts import (
    HEADER,
    PANELS,
    calibration,
    decide,
    leads,
    opportunities,
    periods,
    read_service,
    require,
    statistics,
    template,
)


def boundaries():
    # Test decisions are spaced by three hours. An event on a right edge
    # only enters windows starting later. Year boundaries do not restart a stream.
    times = range(0, 49, 3)
    es, windows, mask = opportunities(times, [-1, 24, 71, 96])
    require(
        es == [24, 71] and list(windows[0]) == list(range(1, 9)) and list(windows[1]) == [16],
        "Half-open window",
    )
    require(not mask[0] and sum(mask) == 9, "Window count")
    all_on = [1.0] * len(times)
    raw, sent = decide(all_on, 0.5)
    require([i for i, b in enumerate(sent) if b] == [0, 8, 16], "Cooldown")
    require(leads(times, es, windows, raw, 24) == [21, 23], "Earliest issuance")
    for k in (24, 48, 72):
        first = leads(times, es, windows, sent, k)
        require(first == [k - 24, k - 1], "True lead")
        r = statistics(all_on, sent, mask, first, windows)
        require(
            (r["hits"], r["full_hits"], r["hits_0h"], r["hits_6h"], r["false_alarms"])
            == (2, 1, int(k == 24), 1 + int(k > 24), 1),
            "Unique events",
        )
    _, new, mask = opportunities(times, [0, 25])
    require(list(new[0]) == [0] and list(new[1]) == list(range(1, 9)), "Start included")
    # An unissued later score must never change an earlier action.
    s = [0, 1, 1, 0, 0, 0, 1, 1, 1, 1, 1]
    for j in range(1, len(s) + 1):
        require(decide(s, 0.0)[1][:j] == decide(s[:j], 0.0)[1], "Non-causal")
    # One permitted false positive, with ties at the threshold and all tied.
    for values, fp in (([0.9, 0.8, 0.8] + [0.1] * 17, 1), ([0.8] * 20, 0)):
        rec = calibration(range(20), [], values)
        require(rec["validation_fp"] == fp and rec["threshold"] == 0.8, "Threshold ties")
    for era in PANELS:
        origin, val, test = periods(era)
        require(
            val[-1] + 25 < (origin.replace(month=12, day=5) - origin).days * 24 < test[0] - 48,
            "Test overlap",
        )
        require(test[0] + 24 * 365 in test, "Continuous calendar")


def invalid(folder):
    era = "recent"
    file = folder / "malformed.csv"
    rows = template(era)
    header, first = next(rows), next(rows)
    first[-1] = ".04"
    types = Counter()

    def reject(trial, why):
        with file.open("w", encoding="utf8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerows(trial)
        try:
            read_service(era, file, None)
        except ValueError as err:
            require(why in str(err), f"Unexpected error for {why}: {err}")
            types[why] += 1
        else:
            raise ValueError("Invalid input accepted")

    reject([header[:-1]], "Header")
    for v in (
        "",
        "inf",
        "NaN",
        "-.1",
        "1.01",
        "+1e309",
        "1_0",
        " 0.1",
        "١",
        ".0001 ",
        "-1e-400",
        "1.00000000000000001",
        "0" * 65,
        "1e" + "9" * 50,
    ):
        reject([header, first[:-1] + [v]], "Probability")
    for j, v in enumerate(
        ["test", "48", "2023-01-03T00:00:01Z", "2023-01-02T00:00:00Z", "2023-01-04"]
    ):
        row = first.copy()
        row[j] = v
        reject([header, row], "key on row 2")
    reject([header, first, first], "key on row 3")
    reject([header, first], "key on row 3")
    reject([header, first + [""]], "key on row 2")

    def extra():
        for i, row in enumerate(template(era)):
            if i:
                row[-1] = "0"
            yield row
        yield first

    reject(extra(), "Unexpected extra row")
    return dict(types)


def verify_fixture(era, folder, reference, cache):
    base = reference / "outputs/entry"

    def expected(name):
        with (base / (name + ".csv")).open(encoding="utf8", newline="") as f:
            return [
                row for row in csv.DictReader(f) if row["era"] == era and row["service"] == "native"
            ]

    def same(x, y):
        return all(
            (v is None and y[k] == "")
            or (v is not None and isclose(float(v), float(y[k]), rel_tol=8e-12, abs_tol=1e-13))
            for k, v in x.items()
        )

    src = reference / "forecasts/rolling" / (era + ".csv.gz")
    with gzip.open(src, "rt", newline="", encoding="utf8") as f:
        pred = {
            (r["lead"], r["issue_utc"], r["target_utc"]): r["native"]
            for r in csv.DictReader(f)
            if r["task"] == "entry"
        }
    file = folder / (era + ".csv")
    with file.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(HEADER)
        keys = template(era)
        next(keys)
        n = 0
        for r in keys:
            r[-1] = pred.pop(tuple(r[1:4]))
            writer.writerow(r)
            n += 1
    out = folder / era
    subprocess.run(
        [
            sys.executable,
            "-IBS",
            HERE / "alerts.py",
            "--era",
            era,
            "--cache",
            cache,
            "--submission",
            file,
            "--out",
            out,
        ],
        check=True,
        stdout=subprocess.PIPE,
    )
    cfg = json.loads((out / "before-test.json").read_bytes())["thresholds"]
    thresholds = expected("thresholds")
    require(
        len(thresholds) == len(cfg) == 3 and all(same(cfg[r["end_h"]], r) for r in thresholds),
        "Threshold mismatch",
    )

    def key(r):
        return r["end_h"], r["cooldown_h"]

    ref = {key(r): r for r in expected("services")}
    with (out / "scores.csv").open(encoding="utf8", newline="") as f:
        scored = list(csv.DictReader(f))
    require(len(scored) == len(ref) == 6, "Score count")
    for r in scored:
        require(r.pop("era") == era and same(r, ref.pop(key(r))), "Wrong score")
    return dict(submitted=n, cutoffs=len(cfg), scores=len(scored))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", type=Path)
    p.add_argument("--cache", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if bool(a.reference) != bool(a.cache):
        p.error("Supply both --reference and --cache or neither")
    boundaries()
    a.out.mkdir(exist_ok=False, parents=True)
    report = dict(status="passed", rejections=invalid(a.out))
    if a.reference:
        report["services"] = {
            era: verify_fixture(era, a.out, a.reference, a.cache) for era in PANELS
        }
    with (a.out / "report.json").open("x", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(report)
