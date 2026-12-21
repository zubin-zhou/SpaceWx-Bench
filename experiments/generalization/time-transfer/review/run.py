"""Seal one-hour choices, evaluate them, then run the separate post hoc check."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run(args):
    out = args.out or args.run/"review"
    if out.exists():
        raise FileExistsError("Use a new review directory")
    env = dict(os.environ, LOKY_MAX_CPU_COUNT="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1", PYTHONHASHSEED="0", PYTHONNOUSERSITE="1")
    for stage in ("choose_hour","reveal","check","minimum"):
        subprocess.run([sys.executable,"-B",HERE/(stage+".py"),"--run",args.run,"--out",out,
                        *(["--cache",args.cache] if args.cache else [])],env=env,check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True,help="A verified CPU replay")
    p.add_argument("--cache",type=Path,help="Defaults to RUN/inputs")
    p.add_argument("--out",type=Path,help="Defaults to RUN/review")
    run(p.parse_args())
