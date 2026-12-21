"""Generate frozen decisions without opening verification files."""

from pathlib import Path
from fractions import Fraction
import sys
import csv
import json
import hashlib
from collections import Counter

root = Path(sys.argv[1]).resolve()
out = Path(sys.argv[2])
sys.path.insert(0, str(root / "experiments/fractions"))
from issue import day_cases, FIELDS
from midnight import make


def limit(scores, pct):
    remaining = Fraction(len(scores) * pct, 100)
    for val, n in sorted(Counter(scores).items(), reverse=True):
        if n >= remaining:
            return [val, str(remaining / n)]
        remaining -= n
    raise ValueError("missing calibration data")


out.mkdir(parents=True)
series = {"Kp": [], "DSF_TDF": [], "PRE_TDF": []}
for data in (day_cases(root), make(root)):
    for case in data:
        r = dict(zip(FIELDS, case, strict=True))
        tag = r["comparison"]
        if r["task"] == "Kp" and tag == "P1":
            name = "Kp"
            path = list(map(int, r["offered"].split()))
            a, b = sum(path), 8 * max(path)
            assert len(path) == 8
        elif tag in ("DSF_TDF.48_24.cap", "PRE_TDF.48_24.cap"):
            name = tag.split(".")[0]
            a, b = int(r["baseline"]), int(r["offered"])
        else:
            continue
        for k in ("old", "new"):
            if r[k] != "-":
                time = r[k].split("/")[1]
                assert time <= r["issue"] and (name == "Kp" or time < r["issue"])
        series[name].append(
            [
                name,
                r["group"],
                r["date"],
                a,
                b,
                int(r["old"] != "-" or r["new"] != "-"),
                int(r["new"] != "-"),
            ]
        )
cal = {}
with (out / "schedule.csv").open("x", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow("service period date old new available changed_issue".split())
    for name, x in series.items():
        assert len(x) == len(set(t[2] for t in x)) == 5021
        w.writerows(x)
        for pct in [1, 5, 10]:
            for k in (3, 4):
                train = [t[k] for t in x if t[1] == "2013-19"]
                assert len(train) == 2556
                cal[f"{name}/{pct}/{k}"] = limit(train, pct)
record = dict(
    schedule=hashlib.sha256((out / "schedule.csv").read_bytes()).hexdigest(),
    thresholds=cal,
)
(out / "freeze.json").write_text(
    json.dumps(record, sort_keys=True, indent=2) + "\n", newline="\n"
)
print(record["schedule"])
