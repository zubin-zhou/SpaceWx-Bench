"""Test complete paired submissions, including the published native forecasts."""

import csv
import itertools
import json
from pathlib import Path
import argparse
import sys
import subprocess

import submit


def trial(reader, msg):
    try:
        submit.validate(iter(reader))
    except ValueError as err:
        if msg not in str(err):
            raise
        return 1
    raise AssertionError("Malformed submission accepted")


def negative():
    head = submit.HEAD
    first, second = itertools.islice(submit.schedule(), 2)
    row = first + ["-7.5", "0"]
    other = second + ["4", "1"]
    n = trial([head + ["test"], row], "Header") + trial([head, row, other], "row 4")
    for bad in [
        other,
        row[:-1],
        row + [""],
        [row[0], "72", *row[2:]],
        ["test_c", *row[1:]],
        [*row[:2], second[2], *row[3:]],
        [*row[:3], second[3], *row[4:]],
    ]:
        n += trial([head, bad], "row 2")
    n += trial([head, row, row], "row 3")
    for k in (4, 5):
        for v in ("", "nan", "INF", "1e399", "1e-99999", "0,5", "1_2", "1 " * 4, "１", "9" * 65):
            copy = row.copy()
            copy[k] = v
            n += trial([head, copy], "Prediction")
    return n


def check(out, tables):
    def data(path):
        with path.open("r", newline="", encoding="ascii") as f:
            return list(csv.DictReader(f))

    def key(r):
        return r["segment"], r["lead"], r["labels"], r.get("feed", "M45-O")

    aligned = {
        key(r): r
        for r in data(tables / "services.csv")
        if r["backup"] == "native" and r["feed"] in submit.SIDES
    }
    aligned.update(
        {
            key(r): r
            for r in data(tables / "contrasts.csv")
            if r["feed_a"] == "M45" and r["backup"] == "native"
        }
    )
    direct = {key(r): r for r in data(tables / "leads.csv") if r["feed"] in submit.SIDES}
    count = 0
    for k, d, expected in [("leads", direct, 36), ("comparisons", aligned, 54)]:
        records = data(out / (k + ".csv"))
        submit.need(len(records) == len(d) == expected, "Coverage")
        for r in records:
            ref = d.pop(key(r))
            for field, x in r.items():
                if field in ref:
                    submit.need(ref[field] == x, ("Inconsistent", key(r), field))
                    count += 1
    return count


def run(artifact, hours, magnet, dirs, tables, out):
    out.mkdir(exist_ok=False, parents=True)
    n = negative()

    def launch(*args, pure=False):
        subprocess.run(
            [
                sys.executable,
                "-IBS" if pure else "-B",
                str(submit.HERE / "submit.py"),
                *map(str, args),
            ],
            check=True,
        )

    sample = out / "official.csv"
    launch("--baseline", artifact, "--out", sample, pure=True)
    launch("--submission", sample, pure=True)
    actual = out / "actual"
    launch(
        "--submission",
        sample,
        "--magnet",
        magnet,
        "--hours",
        hours,
        "--out",
        actual,
        *[k for d in dirs for k in ("--omni", d)],
    )
    count = check(actual, tables)

    def extra():
        with sample.open("r", encoding="ascii", newline="") as f:
            lines = csv.reader(f)
            yield from lines
        yield [""] * 6

    n += trial(extra(), "Trailing rows")
    report = dict(
        status="passed",
        rejected=n,
        compared_fields=count,
        horizon_rows=36,
        aligned_rows=54,
        **json.loads((actual / "sealed.json").read_bytes()),
    )
    with (out / "report.json").open("xb") as f:
        f.write((json.dumps(report, indent=2) + "\n").encode())
    print(report)
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "hours", "magnet", "tables", "out"):
        p.add_argument("--" + name, type=Path, required=True)
    p.add_argument("--omni", type=Path, action="append", required=True)
    a = p.parse_args()
    run(a.reference, a.hours, a.magnet, a.omni, a.tables, a.out)
