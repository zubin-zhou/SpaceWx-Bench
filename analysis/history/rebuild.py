"""Reproduce the history study from registered local inputs. No network access."""
import argparse
import csv
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
DATA = HERE / "data"
SCRIPTS = HERE / "pipeline"


def read(file):
    with file.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def inputs(source):
    files = read(DATA / "input_manifest.csv")
    assert len(files) == 108
    errors = []
    for r in files:
        file = source / r["file"]
        try:
            raw = file.read_bytes()
            if file.suffix == ".gz":
                raw = gzip.decompress(raw)
            if len(raw) != int(r["bytes"]) or hashlib.sha256(raw).hexdigest() != r["sha"]:
                errors.append((file.name, "different edition"))
        except (OSError, EOFError) as exc:
            errors.append((file.name, type(exc).__name__))
    if errors:
        for file, reason in errors[:5]:
            print(file, reason)
        sys.exit(f"Could not match {len(errors)} of 108 files. See data/input_manifest.csv.")
    print("Matched all 108 historical inputs.", flush=True)


def compare(work, name, fields, metrics, generated=None):
    """Only compare the published subset when the scorer includes extra controls."""
    def key(r):
        return tuple(r[x] for x in fields.split())

    saved = read(DATA / (name + ".csv"))
    computed = read(work / ((generated or name) + ".csv"))
    lookup = {key(r): r for r in computed}
    assert len(computed) == len(lookup)
    for r in saved:
        other = lookup[key(r)]
        for col in metrics.split():
            if not math.isclose(float(r[col]), float(other[col]), abs_tol=1e-9, rel_tol=0):
                raise ValueError(f"{name} {key(r)} {col} changed from {r[col]} to {other[col]}")
    print("Matched", name, len(saved), "rows", flush=True)


def main():
    if not __debug__:
        sys.exit("Use Python without -O")
    parser = argparse.ArgumentParser(description=__doc__)
    subs = parser.add_subparsers(dest="step", required=True)
    for step in ("inputs", "interactions", "prepare", "fit", "score"):
        p = subs.add_parser(step)
        if step in ("prepare", "inputs"):
            p.add_argument("--source", type=Path, required=True, help="Folder of registered editions")
        if step in ("interactions", "prepare"):
            p.add_argument("--out", type=Path, required=True, help="New output folder")
        if step in ("fit", "score"):
            p.add_argument("--work", type=Path, required=True, help="Folder created by prepare")
        if step in ("prepare", "fit", "score"):
            p.add_argument("--repo", type=Path, default=HERE.parents[1],
                           help="SpaceWx-Bench checkout or matching starter")
    opt = parser.parse_args()
    if opt.step in ("inputs", "prepare"):
        inputs(opt.source.resolve())
        if opt.step == "inputs":
            return
    env = dict(os.environ, OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1", OMP_NUM_THREADS="1",
               PYTHONUTF8="1", PYTHONDONTWRITEBYTECODE="1", CUDA_VISIBLE_DEVICES="-1",
               HIP_VISIBLE_DEVICES="-1")
    if opt.step != "interactions":
        repo = opt.repo.resolve()
        if not (repo / "analysis/primary/bridge.py").is_file() or not (repo / "spacewx/core.py").is_file():
            sys.exit("Use --repo to specify the matching starter or repository root.")
        env["REP"] = str(repo)
    work = (opt.out if hasattr(opt, "out") else opt.work).resolve()

    def run(script, *args):
        subprocess.run([sys.executable, "-B", str(script), *map(str, args)],
                       cwd=work, env=env, check=True)

    if opt.step in ("interactions", "prepare"):
        if work.exists():
            sys.exit("Choose a new --out directory.")
        work.mkdir(mode=0o700, parents=True)
        files = (["inputs.csv", "block_sums.csv"] if opt.step == "interactions"
                 else ["input_manifest.csv", "annual_model.json"])
        for file in files:
            shutil.copyfile(DATA / file, work / file)
    if opt.step == "interactions":
        run(SCRIPTS / "interactions.py")
        compare(work, "interaction", "task panel span", "gain lo hi p adjusted stable")
    elif opt.step == "prepare":
        run(SCRIPTS / "schedule.py")
        run(SCRIPTS / "observation.py", opt.source.resolve())
        compare(work, "coverage", "split h product", "calls complete empty")
        compare(work, "annual", "year h", "n complete reissued max_error")
        run(repo / "analysis/primary/try_forecast.py", "--replay", "--templates", "--out", work / "walk")
    elif opt.step == "fit":
        if (work / "run").exists() or not (work / "walk/option_index.csv").is_file():
            sys.exit("Use a completed prepare directory with no previous run.")
        run(SCRIPTS / "models_rich.py")
        run(SCRIPTS / "backup_forecast.py")
        records = {x.name: digest(x) for x in (work / "run").glob("*.npz")}
        assert len(records) == 26
        (work / "sealed.json").write_text(json.dumps(records, indent=2), encoding="utf8")
    else:
        if not (work / "sealed.json").is_file():
            sys.exit("Finish the fit step before scoring.")
        seal = json.loads((work / "sealed.json").read_bytes())
        assert len(seal) == 26
        for name, expected in seal.items():
            assert Path(name).name == name and name.endswith(".npz")
            if digest(work / "run" / name) != expected:
                sys.exit("Changed predictions in " + name)
        for command in ("evaluate", "events", "attribution", "linked_replay"):
            run(SCRIPTS / (command + ".py"))
        folder = work / "results"
        cfg = "product family arm"
        compare(folder, "brier", cfg + " year h", "n positive brier")
        compare(folder, "gains", "product family reference entry year h span", "gain lo hi p adjusted")
        compare(folder, "source_change", "current alternative family arm year h span", "gain lo hi p adjusted")
        compare(folder, "thresholds", cfg, "negative cap used q24 q48")
        compare(folder, "services", cfg + " rule year", "hits false_h total_notice_h u48")
        compare(folder, "event_effects", cfg + " rule year ref_product ref_family ref_arm",
                "added lost u48_change u48_change_lo u48_change_hi")
        compare(folder, "scalar_control", cfg + " rule year ref_product ref_family ref_arm",
                "net_hits u48_change u48_change_lo u48_change_hi", "event_effects")
        compare(folder, "lead_decomposition", "model leads", "hits false_h u48")
        compare(folder, "source_event_change", "old new arm year", "hits hits_lo hits_hi u48 u48_lo u48_hi")
        compare(folder, "event_family", cfg, "delta_u48 p adjusted")
        compare(folder, "conditional", "control metric", "observed mean share_at_least")
        compare(folder, "linked_bounds", cfg + " year objective", "intact lo hi")


if __name__ == "__main__":
    main()
