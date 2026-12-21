"""Reproduce both inspection studies and their verification. Python 3.11, offline."""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
REFERENCE = {
    "orders/seal.json": "abdc0984be51d20e477de49db4c8385b3da4ecb53378acf07537ab8c8f0b1c0d",
    "lower.json": "90fac3f3d8a9ef775b8841bcdb646af3e23b07e9c417f4f3a3b9109ddbe6c151",
    "primary/report.json": "705982eab067678594496fe7be45655c565dcfc7e4e49fb82a717737edf91c92",
    "secondary/report.json": "c7ed1dad886528de7d5780fcd7a4706b7c16d1a2c4285853b23d8b837418e7c0",
    "audit.json": "c20e718e69715d366e8afb056d038330d89a3653302dd2d857e2fb343efd8d0b",
    "audit-budgets.json": "39f840845b90992b9883fb215ffc306e2d2f9ba5af8c556a538ed91a7c4834a2",
}


def read(p):
    return json.loads(p.read_bytes())


def checksum(p):
    return sha256(p.read_bytes()).hexdigest()


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def fixtures(root):
    out = root / "examples"
    out.mkdir()
    with (root / "primary/orders.csv").open(encoding="utf8", newline="") as f:
        costs = {r["name"]: int(r["joint"]) for r in csv.DictReader(f) if r["rule"] == "normalized"}
    evidence = read(root / "lower.json")["results"]
    samples = {}
    for name in ("time_total/2026/23", "kp_bin/2026/23"):
        folder = out / name.split("/")[0]
        folder.mkdir()
        call(folder, "submit.py", "--name", name, "--export", "--out", "masked.json")
        # Both stand-alone programs see just one view.
        call(folder, "example.py", "--view", "masked.json", "--out", "order.json")
        call(folder, "budget.py", "--view", "masked.json", "--out", "lower.json")
        call(folder, "submit.py", "--name", name, "--score", "order.json", "--out", "score.json")
        sample = read(folder / "score.json")
        cap = read(folder / "lower.json")
        check(dict(view=sample["view"], **cap) in evidence, "Different budget")
        check(sample["name"] == name and sample["joint"] == costs[name], "Example discrepancy")
        samples[name] = dict(
            cost=sample["joint"],
            minimum_budget=cap["joint"],
            hashes={k.name: checksum(k) for k in sorted(folder.iterdir())},
        )
    return samples


def call(cwd, script, *args):
    path = (HERE / script).resolve()
    subprocess.run([sys.executable, "-IBS", str(path), *args], cwd=cwd, check=True)


def run(root):
    check(sys.version_info[:2] == (3, 11), "Use Python 3.11 for the frozen permutations")
    root.mkdir(parents=True, exist_ok=False)
    # Freeze both sets of order-independent inputs before scoring.
    call(root, "study.py", "--seal", "--out", "orders")
    call(root, "followup.py", "--seal", "--out", "lower.json")
    for k in ("orders/seal.json", "lower.json"):
        check(checksum(root / k) == REFERENCE[k], k)
    call(root, "study.py", "--orders", "orders", "--out", "primary")
    call(root, "followup.py", "--bounds", "lower.json", "--out", "secondary")
    call(root, "../vintages/precision.py", "--out", "reference/outputs/precision")
    call(
        root,
        "audit.py",
        "--orders",
        "orders",
        "--results",
        "primary",
        "--reference",
        "reference",
        "--out",
        "audit.json",
    )
    call(
        root,
        "check_budget.py",
        "--bounds",
        "lower.json",
        "--results",
        "secondary",
        "--primary",
        "primary",
        "--out",
        "audit-budgets.json",
    )
    call(root, "test_inspection.py")
    for k, v in REFERENCE.items():
        check(checksum(root / k) == v, k)
    examples = fixtures(root)
    report = dict(
        status="passed",
        artifacts=REFERENCE,
        examples=examples,
        sources={k.name: checksum(k) for k in sorted(HERE.glob("*.py"))},
    )
    dest = root / "replay.json"
    with dest.open("x", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=2, sort_keys=True)
        f.write("\n")
    print("Inspection verified", checksum(dest))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", required=True, type=Path)
    run(p.parse_args().out.resolve())
