"""Run from the extracted ML folder or a repository checkout."""
import argparse
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
NAME = "SpaceWx-Bench-Start.zip"
SHA = "9f9fa9347eced3b1fc540b1eca2e7963a14803eaa7b7043719ae4a8590ec74b6"


def unpack(folder):
    archive = next((f for f in (HERE / NAME, HERE.parent.parent / "kits" / NAME)
                    if f.is_file()), HERE / NAME)
    if not archive.exists():
        raise SystemExit(f"Missing {NAME}. Extract the complete ML ZIP or restore kits/{NAME}. "
                         "No download attempted.")
    if hashlib.sha256(archive.read_bytes()).hexdigest() != SHA:
        raise SystemExit(f"Checksum mismatch for {archive}. Use the Starter from this same edition.")
    with zipfile.ZipFile(archive) as z:
        z.extractall(folder)

    def run(*args):
        subprocess.run([sys.executable, "-B", "wxbench.py", *args], cwd=folder, check=True)
    return run


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--task", choices=[f"D{i}" for i in range(1, 8)], default="D7")
    p.add_argument("--model", type=Path, default=HERE / "mlp.py")
    p.add_argument("--out", type=Path, default=Path("run-" + str(time.time_ns())))
    p.add_argument("--calendars", type=Path)
    a = p.parse_args()
    if a.task in ("D1", "D2", "D3") and not a.calendars:
        p.error("Run prepare.py for this task and pass --calendars DATA/scalar/calendars")
    if a.out.exists() or not a.model.is_file():
        p.error("Choose an existing trusted model and a NEW output directory")
    start = time.perf_counter()
    with tempfile.TemporaryDirectory() as folder:
        run = unpack(folder)
        args = ["--model", a.model.resolve(), "--out", a.out.resolve()]
        if a.task == "D7":
            run("link", *args)
        else:
            if a.calendars:
                args.extend(["--calendars", a.calendars.resolve()])
            run("run", "--tasks", a.task, *args)
    from compare import summarize
    summarize(a.out.resolve(), a.task)
    print(f"Completed in {time.perf_counter()-start:.1f}s. Results in {a.out.resolve()}")
