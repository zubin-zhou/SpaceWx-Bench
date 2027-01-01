"""Checkout interface to the registered warning replays."""
import argparse
import csv
import os
from pathlib import Path
import subprocess
import sys


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def run_warning(service, out, *, model=None):
    """Run one service or both independently, retaining all replay artifacts."""
    root = Path(__file__).resolve().parents[1]
    cli = root / "wxbench.py"
    if not cli.is_file():
        raise ValueError("Run from the GitHub checkout with python -m spacewx warning")
    tasks = {"R1": ["R1"], "R3": ["R3"], "BOTH": ["R1", "R3"]}.get(service.upper())
    if not tasks:
        raise ValueError("Choose R1, R3 or both")
    out = Path(out).resolve()
    if out.exists():
        raise ValueError("Choose a new output directory")
    model = Path(model or root / "examples/example.py").resolve()
    if not model.is_file():
        raise ValueError("Specify an existing trusted adapter")
    subprocess.run([sys.executable, "-B", str(cli), "replay", "--tasks", *tasks,
                    "--model", str(model), "--out", str(out)], check=True, cwd=root,
                   env=dict(os.environ, PYTHONUTF8="1", OPENBLAS_NUM_THREADS="1",
                            OMP_NUM_THREADS="1", MKL_NUM_THREADS="1"))
    summary = []
    for task in tasks:
        folder = out / task / "report"
        events = read(folder / "events.csv")
        for r in read(folder / "pairs.csv"):
            a, b = ("a", "b") if r["a"] == "entry" else ("b", "a")
            rows = [e for e in events if e["period"] == r["period"]]
            hits = {e["event"] for e in rows if e["entry_h"]}
            ref = {e["event"] for e in rows if e["reference_h"]}
            if (len(rows), len(hits), len(ref)) != tuple(int(r[k]) for k in
                    ("units", "full_" + a, "full_" + b)):
                raise ValueError("Event ledger differs from the registered scorer")
            summary.append(dict(service=task, period=r["period"], events=len(rows),
                reference=r[b], hits=len(hits), reference_hits=len(ref),
                gained=len(hits-ref), lost=len(ref-hits),
                false_unit="hours" if task == "R1" else "days",
                false=int(r["full_false_" + a]), reference_false=int(r["full_false_" + b])))
    path = out / "warnings.csv"
    with path.open("x", encoding="utf8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(summary[0]))
        writer.writeheader()
        writer.writerows(summary)
    return path


def main(argv):
    p = argparse.ArgumentParser(prog="spacewx warning", description=__doc__)
    p.add_argument("service", choices=["R1", "R3", "both"], help="storms, flare days or independent runs")
    p.add_argument("--out", required=True)
    p.add_argument("--model", help="Trusted file defining fit(service, train, validation). Default: examples/example.py")
    args = p.parse_args(argv)
    try:
        print(run_warning(args.service, args.out, model=args.model))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        p.error(str(exc))
