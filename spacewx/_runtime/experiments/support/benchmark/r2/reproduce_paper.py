"""Rebuild the public references and paper results from an unpacked release."""

from argparse import ArgumentParser
from hashlib import sha256
import json
import os
from pathlib import Path, PurePosixPath
import subprocess
import sys


ROOT = Path(__file__).resolve().parent


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_package():
    entries = set()
    for line in (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ", 1)
        relative = PurePosixPath(name)
        if relative.is_absolute() or ".." in relative.parts or name in entries:
            raise ValueError(f"Invalid package checksum entry: {name}")
        if digest(ROOT / relative) != expected:
            raise ValueError(f"Package checksum differs: {name}")
        entries.add(name)
    if not {"paper_replay.py", "public_manifest.zip", "predictions/prediction_manifest.json"}.issubset(entries):
        raise ValueError("Incomplete paper release checksum manifest")


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--work", type=Path, required=True, help="New output directory")
    cli.add_argument("--source", type=Path, help="Previously downloaded public exact-source directory")
    cli.add_argument("--python-c1", type=Path, default=Path(sys.executable))
    cli.add_argument("--python-c2", type=Path, required=True)
    cli.add_argument("--python-figure", type=Path, default=Path(sys.executable))
    args = cli.parse_args()
    verify_package()
    work = args.work.resolve()
    work.mkdir(parents=True)
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    env.update(PYTHONNOUSERSITE="1", PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1",
               MPLCONFIGDIR=str(work / "mpl-config"))

    def run(python, *command):
        subprocess.run([str(python.resolve()), "-B", *map(str, command)], cwd=ROOT, env=env, check=True)

    manifest = ROOT / "public_manifest.zip"
    sources = args.source.resolve() if args.source else work / "public_downloads" / "exact"
    if not args.source:
        download = sources.parent
        run(args.python_c1, "fetch_public.py", "--scope", "public-subset", "--manifest", manifest, "--work", download)
        source_receipt = json.loads((download / "public_receipts.json").read_bytes())
        if len(source_receipt["rows"]) != 235 or source_receipt["exact_missing"]:
            raise ValueError("Required source versions are missing. See the public source receipt.")

    runs = work / "references"
    runs.mkdir()
    for task, python in (("c1", args.python_c1), ("c2", args.python_c2)):
        run(python, "rebuild_public_subset.py", "--task", task, "--manifest", manifest, "--candidate", ROOT / "toolkit",
            "--source", sources, "--expected", ROOT / "reports" / (task + ".json"),
            "--out", runs / (task + "_rebuild.json"), "--reference-out", runs / (task + "_reference.npz"))

    figures = work / "paper"
    run(args.python_figure, "paper_replay.py", "--c1-reference", runs / "c1_reference.npz",
        "--c2-reference", runs / "c2_reference.npz", "--expected", ROOT / "reports/registered_coverage_summary.json",
        "--out", figures)
    receipt = {
        "artifact_version": "1.0.0",
        "status": "verified",
        "source_mode": "existing public downloads reverified at rebuild" if args.source else "fresh public downloads",
        "public_origins": {task: json.loads((runs / (task + "_rebuild.json")).read_bytes())["n"]
                           for task in ("c1", "c2")},
        "package_manifest_sha256": digest(ROOT / "SHA256SUMS"),
        "prediction_manifest_sha256": digest(ROOT / "predictions/prediction_manifest.json"),
        "verified_outputs_sha256": {name: digest(figures / name) for name in
                                    ("coverage_bias.json", "coverage_bias.csv", "coverage_bias.pdf", "coverage_bias.png")},
    }
    (work / "verification.json").write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(receipt, ensure_ascii=False))


if __name__ == "__main__":
    main()
