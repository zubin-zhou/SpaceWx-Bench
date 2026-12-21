"""Exercise nominal cutoff semantics and verify service scores against the numerical replay."""

from argparse import ArgumentParser
from datetime import timedelta
import csv
import json
from math import isclose
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from submit import HEADER, create, participant, run, choose
from calendar_x import DATES, LEADS, DAY, stamp, need, digest, parse


def subset(file, head, rows):
    with file.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(head)
        w.writerows(rows)


def rejection(root):
    d = DATES[0]
    t = d - DAY
    s = t - timedelta(seconds=1)
    good = [stamp(t), stamp(d), "48", stamp(s), stamp(s), "0.40"]
    bad = [
        (HEADER, [good, good]),
        (HEADER[:-1], [good]),
        (HEADER, [good + [1]]),
        (HEADER, [good[1:]]),
        (HEADER + ["event"], [good + [0]]),
        (HEADER, [[]]),
    ]
    for i, changes in enumerate(
        [
            ["", stamp(d), stamp(s), "2012-12-31", "2012-12-31T00:00:00+00:00"],
            [stamp(t), stamp(d + DAY), "2013-02-29T00:00:00Z"],
            ["48.0", "72", "048", " 48"],
            [stamp(t), stamp(d), "", "Fixed", "2012-12-30T23:59:60Z"],
            [stamp(d), stamp(s - timedelta(seconds=1)), "", stamp(s) + " "],
            [
                "1.00000000000000000001",
                "0.30 ",
                "-.00001",
                "-1e-501",
                "1e-499",
                str("9" * 65),
                "1_0e-1",
                "０",
                "nan",
                "inf",
                "-inf",
                "",
            ],
        ]
    ):
        for value in changes:
            row = good.copy()
            row[i] = value
            bad.append((HEADER, [row]))
    for n, (h, rows) in enumerate(bad):
        path = root / f"invalid-{n}.csv"
        subset(path, h, rows)
        try:
            participant(path)
        except ValueError:
            continue
        raise AssertionError("Accepted invalid row " + str(n))
    file = root / "sparse.csv"
    late = good.copy()
    late[4] = stamp(t)
    subset(file, HEADER, [late])
    _, values = participant(file)
    need(choose(values, d, 48, t) == (0, None, 0.05), "At cutoff is late")
    need(choose(values, d, 24, d) == (48, t, 0.4), "Later acceptance")
    need(choose(values, d + DAY, 24, d + DAY) == (0, None, 0.05), "Different target")
    return len(bad)


def read(file):
    with file.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def check(root, tables):
    root.mkdir(parents=True, exist_ok=False)
    invalid = rejection(root)
    baseline = {}
    if tables:
        for r in read(tables / "midnight.csv"):
            if r["product"] == "DAYPRE" and r["choice"] == "first" and r["skip"] == "0":
                left, right = r["study"].split("-")
                for role, name in (("a", left), ("b", right)):
                    key = (r["period"], r["slot"], name)
                    value = r[role + "_brier"]
                    need(baseline.setdefault(key, value) == value, "Inconsistent reference")
    p = root / "example.csv"
    create(p, "demo")
    run(p, root / "example", "DAYPRE")
    ledger = root / "example/decisions.csv"
    receipt = json.loads((root / "example/issued.json").read_bytes())
    need(
        receipt["submission"] == digest(p) and receipt["decisions"] == digest(ledger),
        "Unbound predictions",
    )
    logs = read(ledger)
    need(len(logs) == len(DATES) * 3 == 15063, "Calendar")
    for i, r in enumerate(logs):
        d, h = DATES[i // 3], LEADS[i % 3]
        cut = d + DAY - timedelta(hours=h)
        need(
            r["target_utc"] == stamp(d) and r["origin_utc"] == stamp(cut) and int(r["end_h"]) == h,
            "Keys",
        )
        need(
            int(r["source_end_h"]) == (48 if h == 24 else 72) and parse(r["source_posted"]) < cut,
            "Late forecast",
        )
        need(float(r["candidate"]) == (0.03 if h == 24 else 0.06), "Current vs old")
        for field in ("all", "evening", "twice"):
            t = r[field + "_available"]
            need((parse(t) < cut if t else float(r[field]) == 0.05), "Eligibility")
    compared = 0
    for r in read(root / "example/scores.csv"):
        if r["support"] == "complete" and tables:
            expected = baseline[r["period"], r["end_h"], r["ref"]]
            need(isclose(float(expected), float(r["ref_brier"]), abs_tol=1e-12), "Reference score")
            compared += 1
        if r["support"] == "paired_current" and r["end_h"] != "72":
            need(r["n"] == "0" and not r["brier"], "No current pairs")
    need(compared == (36 if tables else 0), "Score coverage")
    report = dict(
        status="passed",
        decisions=len(logs),
        rejections=invalid,
        reference_scores=compared,
        decisions_sha256=digest(ledger),
        scores_sha256=digest(root / "example/scores.csv"),
    )
    with (root / "report.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument(
        "--tables",
        type=Path,
        help="Directory containing evening/midnight.csv, e.g. reference/outputs/evening",
    )
    a = p.parse_args()
    check(a.out, a.tables)
