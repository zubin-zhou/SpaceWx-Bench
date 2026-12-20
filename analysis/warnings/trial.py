"""Verify a matched replay from a Python adapter through a second CSV run."""
import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def run(script, *args):
    subprocess.run([sys.executable, "-B", str(script), *map(str, args)], check=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    data = parser.add_mutually_exclusive_group(required=True)
    data.add_argument("--omni", action="store_true", help="Retrospective inputs included in the kit")
    data.add_argument("--source", type=Path, help="Folder of 154 registered proxy files")
    data.add_argument("--study", type=Path, help="Reuse the study folder from an earlier proxy trial")
    parser.add_argument("--model", type=Path, help="Trusted Python adapter (default: shipped example)")
    parser.add_argument("--out", type=Path, required=True, help="New local directory outside the kit")
    a = parser.parse_args()
    out = a.out.resolve()
    check(sys.flags.optimize == 0, "Run Python without -O")
    check(not out.exists() and ROOT not in out.parents, "Choose a new --out outside the kit")
    model = (a.model or HERE / "example.py").resolve()
    check(model.is_file(), f"Model file missing: {model}")
    for folder in (a.source, a.study):
        if folder:
            check(folder.is_dir(), f"Missing directory: {folder}. See analysis/history/REBUILD.md")
    if a.source:
        manifest = ROOT / "analysis/history/data/input_manifest.csv"
        missing = [r["file"] for r in rows(manifest) if not (a.source / r["file"]).is_file()]
        check(not missing, f"Missing {len(missing)} inputs, starting with {missing[:3]}. See {manifest}")
    os.environ.update(OPENBLAS_NUM_THREADS="1", OMP_NUM_THREADS="1", MKL_NUM_THREADS="1")
    out.mkdir(parents=True)
    if a.source:
        a.study = out / "study"
        run(ROOT / "analysis/history/rebuild.py", "prepare", "--source", a.source, "--out", a.study)
    args = ["--omni"] if a.omni else ["--study", a.study, "--against", "History"]
    first, second = out / "model", out / "csv"
    run(HERE / "matched.py", *args, "--stress", "--model", model, "--out", first)
    options = rows(first / "options.csv")
    check(len(options) == len({r["id"] for r in options}) == 29868, "Check prediction IDs")
    reverse = out / "reversed.csv"
    with reverse.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, ["id", "p"])
        writer.writeheader()
        writer.writerows(reversed(options))
    run(HERE / "matched.py", *args, "--stress", "--csv", reverse, "--out", second)
    receipts = {}
    for table in ("scores", "thresholds", "events", "endpoints", "changes"):
        name = table + ".csv"
        raw = (first / name).read_bytes()
        check(raw == (second / name).read_bytes(), f"Adapter and CSV disagree in {name}")
        receipts[name] = hashlib.sha256(raw).hexdigest()
    scores = {r["model"]: [int(r["H"]), int(r["F"])] for r in rows(first / "scores.csv")
              if r["year"] == "all"}
    if not a.model:
        check(scores["User"] == ([23, 894] if a.omni else [36, 1818]), "Example scores changed")
    minima = [r for r in rows(first / "endpoints.csv")
              if (r["runs"], r["metric"], r["side"]) == ("4", "H", "min")]
    ledger = rows(first / "changes.csv")
    for right in (["User"] if a.omni else ["User", "History"]):
        checks = [r for r in minima if r["right"] == right]
        check(sorted(r["year"] for r in checks) == ["2025", "2026"], "Incomplete outage replay")
        for r in checks:
            events = [x for x in ledger if all(x[k] == r[k] for k in ("year", "runs", "left", "right"))]
            for side in ("left", "right"):
                hits = sum(int(x[side + "_outage_h"]) >= 12 for x in events)
                check(hits == int(r[side + "_H"]), "Inconsistent replay ledger")
        pair = [sum(int(r[side + "_H"]) for r in checks) for side in ("left", "right")]
        if right == "History":
            check(pair == [28, 26], "Unexpected four-run witness")
        print("Four-run minimum, coverage for", checks[0]["left"], "and", right, pair)
    receipt = dict(feed="OMNI" if a.omni else "proxy", option_ids=len(options),
                   coverage_and_false_hours=scores, four_run_minima=minima, matched_sha256=receipts)
    (out / "verified.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print("Verified model, CSV and outage replay.", out / "verified.json")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
