"""Reproduce storm depth, model choice and shared bulletin outages on CPU."""

import argparse
import hashlib
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ[key] = "1"
try:
    import numpy as np
except ImportError:
    sys.exit("Install NumPy first: python -m pip install -r requirements.txt")


def verify(banks):
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        digest, name = line.split("  ", 1)
        file = ROOT / name
        if hashlib.sha256(file.read_bytes()).hexdigest() != digest:
            raise ValueError(f"{name} failed its checksum. Extract a fresh copy.")
        if banks != ROOT / "banks" and name.startswith("banks/"):
            path = banks / file.name
            if file.suffix == ".npy":
                np.testing.assert_allclose(np.load(file), np.load(path), rtol=0, atol=2e-14)
            else:
                with np.load(file) as a, np.load(path) as b:
                    if sorted(a.files) != sorted(b.files):
                        raise ValueError("Different fields in " + file.name)
                    for key in a.files:
                        if a[key].dtype.kind == "f":
                            np.testing.assert_allclose(a[key], b[key], rtol=0, atol=2e-14)
                        else:
                            np.testing.assert_array_equal(a[key], b[key])


def main():
    from depth import depth
    from outages import outages
    from replay import Replay, table10
    from services import YEARS, read, table9

    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--out", type=Path, default=Path("results"), help="New output folder")
    cli.add_argument("--full", action="store_true", help="Also run 10,000 shared gaps per design")
    cli.add_argument("--omni", type=Path, help="Private directory of pinned 2023-25 OMNI2 files")
    cli.add_argument(
        "--fetch-omni", action="store_true", help="Download missing files into --omni"
    )
    cli.add_argument(
        "--banks", type=Path, default=ROOT / "banks", help="Compare and use banks from prepare.py"
    )
    args = cli.parse_args()
    if args.fetch_omni and args.omni is None:
        cli.error("--fetch-omni requires --omni CACHE_DIRECTORY")
    if args.out.exists():
        cli.error("Output already exists. Use --out with a new folder name.")
    started = time.perf_counter()
    if args.omni and args.out.resolve() in [args.omni.resolve(), *args.omni.resolve().parents]:
        cli.error("Use separate directories for --omni and --out.")
    verify(args.banks)
    depth(args.out, args.omni, args.fetch_omni)
    storms = [read(args.banks, "storm", y) for y in YEARS]
    flares = [read(args.banks, "flare", y) for y in YEARS]
    table9(args.out, read(args.banks, "storm", 2024), storms)
    service = Replay(storms, flares, np.load(args.banks / "quiet.npy"))
    table10(args.out, service)
    if args.full:
        outages(args.out, service)
    scope = "depth from local observations" if args.omni else "depth from frozen event scores"
    mode = "all outage checks" if args.full else "isolated outages only"
    message = f"PASS ({scope}, {mode})"
    (args.out / "PASS.txt").write_text(message + "\n", encoding="utf-8")
    print(message, f"in {time.perf_counter() - started:.1f}s", args.out)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, AssertionError) as e:
        sys.exit(f"Check failed: {e}")
