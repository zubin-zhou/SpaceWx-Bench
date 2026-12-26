"""Recompute the D2 coverage and substitution checks in a fresh private workspace."""
import argparse
import csv
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def equal(a, b):
    if a == b:
        return True
    try:
        return math.isclose(float(a), float(b), abs_tol=1e-8, rel_tol=1e-9)
    except ValueError:
        return False


def compare(a, b):
    def read(p):
        with p.open(encoding="utf8", newline="") as f:
            return list(csv.reader(f))
    x, y = read(a), read(b)
    if len(x) != len(y):
        raise ValueError(f"Row count changed in {a.name}")
    for i, (u, v) in enumerate(zip(x, y), 1):
        if len(u) != len(v) or not all(equal(k, l) for k, l in zip(u, v)):
            raise ValueError(f"{a.name} differs at row {i}")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument("--prepared", type=Path, help="Prepared local/D2 directory with grid and folds")
    source.add_argument("--originals", type=Path, help="Directory of 16 pinned OMNI2 and Kyoto Dst annual files")
    wind = p.add_mutually_exclusive_group(required=True)
    wind.add_argument("--wind", type=Path, help="Directory of pinned SuryaBench train.csv, test.csv and README.md")
    wind.add_argument("--download-wind", action="store_true", help="Download and verify these three files")
    p.add_argument("--out", required=True, type=Path, help="Fresh private directory outside the checkout")
    args = p.parse_args()
    out = args.out.resolve()
    if out.exists() or out.is_relative_to(ROOT):
        p.error("Choose a new private directory outside this checkout.")
    if sys.version_info[:2] != (3, 11) or not __debug__:
        p.error("Use Python 3.11 with assertions enabled.")
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="2", MKL_NUM_THREADS="1", PYTHONDONTWRITEBYTECODE="1")
    def run(script, *argv, cwd=None):
        subprocess.run([sys.executable, "-B", str(script), *map(str, argv)], cwd=cwd or out, env=env, check=True)
    if args.prepared:
        if not (args.prepared/"dst-grid/inputs/grid.csv").is_file() or not (args.prepared/"folds").is_dir():
            p.error("Expected the prepared D2 directory with dst-grid/inputs/grid.csv and folds/. See docs/ACCESS.md.")
        if out.is_relative_to(args.prepared.resolve()):
            p.error("Keep the output outside the prepared input folder.")
    else:
        run(ROOT/"analysis/tools/benchmark.py", "inputs", "--tasks", "D2", "--d2", args.originals.resolve(), "--local-only", cwd=ROOT)
    files = ("train.csv", "test.csv", "README.md")
    if args.wind:
        pins = json.loads((HERE/"sources.json").read_bytes())
        for name in files:
            f = args.wind/name
            if not f.is_file() or hashlib.sha256(f.read_bytes()).hexdigest() != pins[name]["sha256"]:
                p.error(f"Missing or mismatched wind file {name}. Check sources.json.")
    import numpy, lightgbm
    if numpy.__version__ != "2.2.6" or lightgbm.__version__ != "4.6.0":
        p.error("Use numpy==2.2.6 and lightgbm==4.6.0.")
    start = time.monotonic()
    out.mkdir(parents=True)
    if args.prepared:
        shutil.copytree(args.prepared, out/"local/D2")
    else:
        run(ROOT/"analysis/tools/benchmark.py", "inputs", "--tasks", "D2", "--d2", args.originals.resolve(), "--local-only", "--prepare", out/"local")
    if args.wind:
        dest = out/"external-results/vendor"
        dest.mkdir(parents=True)
        for name in files:
            shutil.copyfile(args.wind/name, dest/name)
    else:
        run(HERE/"fetch.py", "--speed-only")
    run(HERE.parent/"code/factorial.py", "D2")
    run(HERE/"solar.py")
    run(HERE/"control.py")
    for name in ("clock", "speed", "dst", "fields", "uncertainty", "substitute", "thinning"):
        compare(HERE/(name+".csv"), out/"external-results"/(name+".csv"))
        print("Matched", name)
    print(f"Verified 7 tables in {time.monotonic()-start:.1f} s. Keep the workspace private.")


if __name__ == "__main__":
    main()
