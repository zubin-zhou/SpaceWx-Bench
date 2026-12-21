"""Recompute all Appendix O panels in a temporary folder. No network or private path."""

import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import subprocess
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
MASK = HERE / "mask"


def read(p):
    with p.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def compare(path, expected):
    left, right = read(path), read(expected)
    assert len(left) == len(right) > 0
    for a, b in zip(left, right):
        assert a.keys() == b.keys()
        for k, v in a.items():
            if v != b[k]:
                assert k not in ("indices", "period", "key")
                assert abs(float(v) - float(b[k])) <= 1e-7, (path.name, k, v, b[k])


def check_weights():
    records = json.loads((MASK / "data/receipts.json").read_bytes())
    assert len(records) == 96
    assert {r["view"] for r in records.values()} == set("SMLH")
    for key, rec in records.items():
        if rec["view"] != "M":
            continue
        weight = MASK / "data/weights" / (key + ".npz")
        assert hashlib.sha256(weight.read_bytes()).hexdigest() == rec["weights"]
        with np.load(weight, allow_pickle=False) as w:
            assert "p" not in w.files and sum(w[k].size for k in w) == 19769
        assert rec["steps"] == 384 and rec["cpu_error"] < 3e-5
        for view in "SLH":
            assert rec["orders"] == records[key.replace("_M_", "_" + view + "_")]["orders"]
        for name, digest in rec["code"].items():
            assert hashlib.sha256((MASK / "training" / name).read_bytes()).hexdigest() == digest
    perf = read(HERE.parent / "episodes/results/storm/performance.csv")
    for row in read(MASK / "results/strata.csv"):
        if row["stratum"] not in ("all", "active"):
            continue
        (old,) = [
            r
            for r in perf
            if (r["period"], r["event"], r["group"])
            == (row["period"], row["event"], row["stratum"])
        ]
        assert (row["n"], row["positive"]) == (old["n"], old["positive"])
        assert all(abs(float(row[m]) - float(old["O" + m])) < 1e-7 for m in "SLH")


def execute(*args):
    subprocess.run([sys.executable, "-B", *args], cwd=HERE, check=True)


def main():
    if not __debug__:
        raise ValueError("Run without -O")
    check_weights()
    with TemporaryDirectory() as path:
        out = Path(path) / "audit"
        m = Path(path) / "mask"
        execute("audit.py", out, Path(path) / "input", "--profile")
        execute("compare.py", out)
        for name in ("greedy.csv", "delays.csv", "transfer.csv"):
            compare(out / name, HERE / "results" / name)
        assert json.loads((out / "rosters.json").read_bytes()) == json.loads(
            (HERE / "results/rosters.json").read_bytes()
        )
        execute("mask/summary.py", MASK / "data", m)
        for name in ("primary.csv", "strata.csv", "warnings.csv"):
            compare(m / name, MASK / "results" / name)
        print(
            "Verified 300 budget profiles, 36 clock scenarios, 135 choices, 24 M fits and aggregate intervals."
        )


if __name__ == "__main__":
    main()
