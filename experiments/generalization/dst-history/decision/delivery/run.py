"""Run the prespecified Dst delivery intervention on verified historical predictions."""
import argparse
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def run(args):
    out = args.out or args.run/"delivery"
    if out.exists():
        raise FileExistsError("Use a new delivery directory")
    env = dict(os.environ, LOKY_MAX_CPU_COUNT="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1",
               OPENBLAS_NUM_THREADS="1", PYTHONUTF8="1", PYTHONHASHSEED="0", PYTHONNOUSERSITE="1")
    for stage in ("lock_choices","evaluate","check"):
        subprocess.run([sys.executable,"-B",HERE/(stage+".py"),"--run",args.run,"--out",out,
                        *(["--cache",args.cache] if args.cache else []),
                        *(["--expected",args.expected] if args.expected else [])],env=env,check=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run",type=Path,required=True,help="A verified CPU replay")
    p.add_argument("--cache",type=Path,help="Defaults to RUN/inputs")
    p.add_argument("--expected",type=Path,help="Defaults to CACHE/expected")
    p.add_argument("--out",type=Path,help="Defaults to RUN/delivery")
    run(p.parse_args())
