"""Run the pinned CPU studies bundled with a GitHub checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1] / "reproduction"
KITS = {
    "audit": ("SpaceWx-Audit", "8cdad17737b907ac4347104a2f9d6a51cee46fb45b9a9c73ea07b1faa8721e31",
              "Robustness, solar flux, Dst crossings and matched costs"),
    "frozen": ("SpaceWx-Bench-Frozen", "9cdbc89004e9c0cd592c721a4f6ac1316fea9c461babdaadcd60716981a609c9",
               "Forecast rankings and storm coverage with and without Dst"),
    "warnings": ("SpaceWx-Warnings", "abbac69a5f192976cb0bdfb8bf3a45fc6a4bc038946a5d6e1a6484941fbb19b4",
                 "Storm depth, model choice, shared bulletins and Brier interval"),
}


def run(study, out, full=False):
    import numpy as np

    if sys.version_info[:2] != (3, 11) or np.__version__ != "2.2.6":
        raise ValueError("Use Python 3.11 and python -m pip install numpy==2.2.6")
    if full and study not in ("warnings", "frozen"):
        raise ValueError("--full applies to warnings or frozen individually")
    selected = list(KITS) if study == "all" else [study]
    files = {}
    for name in selected:
        stem, digest, _ = KITS[name]
        path = ROOT / "kits" / (stem + ".zip")
        if not path.is_file():
            raise ValueError(f"Missing {path.name}. Run from a full GitHub checkout.")
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Checksum mismatch for {path.name}")
        files[name] = path
    if out.exists():
        raise ValueError("Choose a fresh --out directory")
    out.mkdir(parents=True)
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1",
               MKL_NUM_THREADS="1", PYTHONUTF8="1", PYTHONOPTIMIZE="")
    receipt = dict(python=sys.version.split()[0], numpy=np.__version__, studies={})
    for name, path in files.items():
        print(f"Running {name}", flush=True)
        with tempfile.TemporaryDirectory() as tmp:
            with zipfile.ZipFile(path) as archive:
                archive.extractall(tmp)
            cwd = Path(tmp) / path.stem
            dest = out / name
            args = ["run.py", "--out", str(dest)]
            if full:
                args.append("--full" if name == "warnings" else "--all-pairs")
            commands = [args]
            if name == "warnings":
                shutil.copyfile(ROOT / "tools/brier.py", cwd / "brier.py")
                commands.append(["brier.py"])
            with (out / (name + ".log")).open("x", encoding="utf8") as log:
                for command in commands:
                    result = subprocess.run([sys.executable, "-B", *command], cwd=cwd,
                                            env=env, stdout=subprocess.PIPE,
                                            stderr=subprocess.STDOUT, encoding="utf8")
                    log.write(result.stdout)
                    print(result.stdout, end="")
                    result.check_returncode()
            receipt["studies"][name] = dict(archive=path.name, sha256=KITS[name][1],
                                              commands=commands)
    (out / "run.json").write_text(json.dumps(receipt, indent=2), encoding="utf8")
    print("Completed:", out)


def main(argv):
    parser = argparse.ArgumentParser(prog="spacewx reproduce", description=__doc__)
    parser.add_argument("study", nargs="?", choices=[*KITS, "all"])
    parser.add_argument("--list", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--full", action="store_true", help="Extra outage draws or all frozen pairs")
    args = parser.parse_args(argv)
    if args.list:
        for name, (_, _, desc) in KITS.items():
            print(f"{name:10} {desc}")
        print("all        Run the three standard checks without --full")
        return
    if not args.study or not args.out:
        parser.error("Use --list or provide a study and --out DIR")
    try:
        run(args.study, args.out.resolve(), args.full)
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main(sys.argv[1:])
