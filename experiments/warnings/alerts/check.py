"""Rebuild and audit warning scores and aggregate paired-orbit evidence."""

import sys
import subprocess
import os
import hashlib
import zipfile
import json
from pathlib import Path

base = Path(__file__).resolve().parent
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
if not __debug__ or sys.version_info[:2] != (3, 11):
    raise RuntimeError("Use CPython 3.11 without optimization")
out = Path(sys.argv[1]).resolve()
out.mkdir(parents=True)
source = (
    base / "SpaceWx-Bench-Fractions.zip" if len(sys.argv) == 2 else Path(sys.argv[2])
)
assert sha(source) == "934f89b5fb99b39b553f2b044c04e5bb97e5aa68e60e1818dca6c1c719dcacb4"
with zipfile.ZipFile(source) as z:
    assert z.testzip() is None
    z.extractall(out / "legacy")


def run(name, *args):
    subprocess.run(
        [sys.executable, "-IB", base / name, *args],
        check=True,
        env=dict(
            os.environ,
            OPENBLAS_NUM_THREADS="1",
            OMP_NUM_THREADS="1",
            MKL_NUM_THREADS="1",
        ),
    )


for tag in ("route", "score", "audit"):
    run(tag + ".py", out / "legacy", out / "study")
run("geometry.py", base / "results/orbit.csv")
outputs = {}
for name in ["freeze.json", "roc.csv", "frozen.csv"]:
    outputs[name] = sha(out / "study" / name)
    assert outputs[name] == sha(base / "results" / name)
import numpy

record = dict(
    platform=sys.platform,
    python=sys.version.split()[0],
    numpy=numpy.__version__,
    outputs=outputs,
    scope="D4/D5 from pinned archive, D3 from released orbit totals",
)
(out / "receipt.json").write_text(json.dumps(record, sort_keys=True, indent=2))
print("Reproduction passed", record)
