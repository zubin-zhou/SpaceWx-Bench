"""Prepare local arrays. Review RIGHTS.md before enabling provider requests."""
import argparse
from pathlib import Path
import tempfile
from train import unpack


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tasks", nargs="+", choices=[f"D{i}" for i in range(1, 8)],
                   default=["D4", "D5", "D6", "D7"])
    p.add_argument("--all", action="store_true", help="All seven tasks and proxy replay")
    p.add_argument("--proxy", action="store_true")
    p.add_argument("--fetch", action="store_true", help="Retrieve missing observations")
    p.add_argument("--cache", type=Path, default=Path("observations"))
    p.add_argument("--out", type=Path, default=Path("data"))
    a = p.parse_args()
    out, cache = a.out.resolve(), a.cache.resolve()
    if out.exists():
        p.error("Choose a new --out. Reuse --cache after an interrupted download.")
    tasks = [f"D{i}" for i in range(1, 8)] if a.all else list(dict.fromkeys(a.tasks))
    scalar = [t for t in tasks if t in ("D1", "D2", "D3")]
    fetch = ["--fetch"] if a.fetch else []
    with tempfile.TemporaryDirectory() as folder:
        run = unpack(folder)
        out.mkdir(parents=True)
        calendars = []
        if scalar:
            run("run", "--tasks", *scalar, "--cache", cache, *fetch, "--out", out/"scalar")
            calendars = ["--calendars", out/"scalar"/"calendars"]
        run("export", "--tasks", *tasks, *calendars, "--format", "npz", "--out", out/"arrays")
        if a.proxy or a.all:
            source = cache/"proxy"
            reuse = ["--reuse-d2", cache] if (cache/"D2").is_dir() else []
            run("proxy", "--source", source, *reuse, *fetch,
                "--audit", out/"proxy.json")
            run("trial", "--source", source, "--out", out/"trial")
    print("Prepared", out)


if __name__ == "__main__":
    main()
