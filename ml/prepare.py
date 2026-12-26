"""Prepare arrays locally. Read RIGHTS.md before using --fetch."""
import argparse
from importlib.util import find_spec
from pathlib import Path
import shutil
import subprocess
import tempfile
import time

from train import unpack


def main():
    p = argparse.ArgumentParser(description=__doc__)
    selection = p.add_mutually_exclusive_group()
    selection.add_argument("--tasks", nargs="+", choices=[f"D{i}" for i in range(1, 8)],
                           default=["D4", "D5", "D6", "D7"])
    selection.add_argument("--all", action="store_true", help="Seven tasks plus proxy trial")
    p.add_argument("--proxy", action="store_true", help="Include the separate proxy trial")
    p.add_argument("--fetch", action="store_true", help="Retrieve missing provider inputs")
    p.add_argument("--check-only", action="store_true", help="Verify inputs without building arrays")
    p.add_argument("--cache", type=Path, default=Path("observations"))
    p.add_argument("--out", type=Path, default=Path("data"))
    a = p.parse_args()
    out, cache = a.out.resolve(), a.cache.resolve()
    tasks = [f"D{i}" for i in range(1, 8)] if a.all else list(dict.fromkeys(a.tasks))
    scalar = [t for t in tasks if t in ("D1", "D2", "D3")]
    proxy = a.all or a.proxy
    if not a.check_only:
        if out.exists():
            p.error(f"{out} exists. Choose a fresh --out or use --check-only.")
        if out in cache.parents or cache == out:
            p.error("Use separate --cache and --out folders.")
        needed = ["numpy"]
        if scalar or proxy:
            needed += ["scipy", "sklearn", "pandas", "requests", "xarray"]
        missing = [n for n in needed if find_spec(n) is None]
        if missing:
            p.error("Missing " + ", ".join(missing) +
                    ". Run python -m pip install -r requirements-scalar.txt")
    fetch = ["--fetch"] if a.fetch else []
    start = time.monotonic()
    print("Tasks:", *tasks, "| Proxy:", proxy, "| Provider downloads:", a.fetch)
    print("Cache:", cache, "| Existing files are never replaced.", flush=True)
    stage = "starter verification"
    try:
        with tempfile.TemporaryDirectory() as folder:
            run = unpack(folder)
            audits = {}
            if scalar or proxy:
                cache.mkdir(exist_ok=True, parents=True)
                receipts = Path(tempfile.mkdtemp(prefix="audit-", dir=cache))
                print("Input reports:", receipts, flush=True)

            def step(name, *args):
                nonlocal stage
                stage = name
                print(f"\n[{time.monotonic()-start:.0f}s] {name}", flush=True)
                run(*args)

            if scalar and not a.fetch and not a.check_only and set(scalar) & {"D1", "D3"}:
                step("Restore packaged inputs", "offline", "--cache", cache)
            if scalar:
                audits["scalar-inputs.json"] = receipts/"scalar-inputs.json"
                step("Verify " + ", ".join(scalar), "data", "--tasks", *scalar,
                     "--cache", cache, *fetch, "--audit", audits["scalar-inputs.json"])
            if proxy:
                source = cache/"proxy"
                reuse = ["--reuse-d2", cache] if (cache/"D2").is_dir() else []
                audits["proxy.json"] = receipts/"proxy.json"
                step("Verify 108 proxy inputs", "proxy", "--source", source,
                     *reuse, *fetch, "--audit", audits["proxy.json"])
            if a.check_only:
                print("Starter and requested inputs verified. No arrays built.")
                return
            out.mkdir(parents=True)
            for name, path in audits.items():
                shutil.copyfile(path, out/name)
            calendars = []
            if scalar:
                step("Build scalar calendars and reference scores", "run", "--tasks", *scalar,
                     "--cache", cache, "--out", out/"scalar")
                calendars = ["--calendars", out/"scalar"/"calendars"]
            step("Export train, validation and test arrays", "export", "--tasks", *tasks,
                 *calendars, "--format", "npz", "--out", out/"arrays")
            if proxy:
                step("Run proxy trial", "trial", "--source", source, "--out", out/"trial")
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt) as exc:
        hint = ("Select a new --out and reuse --cache." if out.exists() else
                "Retry the same command. Use --fetch for missing files after reading RIGHTS.md.")
        reason = str(exc) if isinstance(exc, OSError) else "See the messages above."
        raise SystemExit(f"Stopped during {stage}. {reason}\n{hint}\n"
                         "For different editions, keep your files and use a separate cache.") from None
    print(f"\nReady in {time.monotonic()-start:.1f}s. Arrays: {out/'arrays'}")
    target = "D7" if "D7" in tasks else tasks[0]
    extra = f' --calendars "{out / "scalar" / "calendars"}"' if target in scalar else ""
    print(f"With PyTorch installed: python train.py --task {target}{extra}")


if __name__ == "__main__":
    main()
