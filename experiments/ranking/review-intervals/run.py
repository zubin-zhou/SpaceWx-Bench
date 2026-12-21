"""Run the one-reveal study using a completed 75-table paper replay."""

import argparse
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run(a):
    if a.out.exists():
        raise ValueError("Use a new output directory")

    def step(name, *args):
        subprocess.run([sys.executable, "-B", str(HERE / name), *map(str, args)], check=True)

    step("test_intervals.py")
    controls = ["--run", a.run, "--out", a.out]
    if a.cache:
        controls += ["--cache", a.cache]
    for name in ("choose", "score", "verify"):
        step(name + ".py", *controls)
    if a.reference:
        proof = json.loads(a.reference.read_bytes())
        choices = json.loads((a.out / "sealed.json").read_bytes())
        if choices["decisions"] != proof["decisions"]:
            raise ValueError("Different target choices")
        import hashlib

        for k in ("by-phase.csv", "summary.csv", "natural.csv"):
            if hashlib.sha256((a.out / k).read_bytes()).hexdigest() != proof["tables"][k]:
                raise ValueError("Different result table " + k)
        print("Selections and all three tables match the reference.")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path)
    p.add_argument("--reference", type=Path, help="Optional reference result hashes")
    run(p.parse_args())
