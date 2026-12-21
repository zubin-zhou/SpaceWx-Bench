"""Rebuild the nine training-support comparisons on a verified calendar replay."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main(args):
    if args.out.exists():
        raise FileExistsError("Use a new output directory")
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OMP_NUM_THREADS="1", LOKY_MAX_CPU_COUNT="1", PYTHONNOUSERSITE="1")
    shared = ["--run",args.run,"--out",args.out]
    for stage in ("fit_support.py","score_support.py","check.py","scheduled.py"):
        options = ["--cache",args.cache] if args.cache and stage in ("fit_support.py","check.py") else []
        subprocess.run([sys.executable,"-B",HERE/stage,*shared,*options],env=env,check=True)


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True,help="Verified calendar study including training folds")
    p.add_argument("--cache",type=Path,help="Defaults to RUN/inputs")
    p.add_argument("--out",type=Path,help="New output directory, default RUN/training")
    args=p.parse_args()
    if not args.out:
        args.out=args.run/"training"
    main(args)
