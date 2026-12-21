"""Replay the SPC study from the D3-only or full CPU release."""

import argparse
import hashlib
import json
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
REVISION = "1ab930596c1c2c7600b2f70724ba9308238f9bf1"
CONTROL = json.loads((HERE / "study-hashes.json").read_bytes())


def verify(directory):
    for k, v in CONTROL.items():
        path = directory / k
        if (
            path.is_symlink()
            or not path.is_file()
            or hashlib.sha256(path.read_bytes()).hexdigest() != v
        ):
            raise ValueError("Missing or incorrect SPC file " + k)


def unpack(archive, dest):
    if archive.stat().st_size > 64_000_000:
        raise ValueError("Oversized input archive")
    base = "SpaceWx-Bench-" + REVISION + "/companions/time-transfer/parent-archive/"
    dest.mkdir(parents=True, exist_ok=False)
    targets = {base + k: k for k in CONTROL}
    with ZipFile(archive) as z:
        for f in z.infolist():
            if f.filename not in targets:
                continue
            k = targets[f.filename]
            if (
                Path(k).name != k
                or k in (".", "..")
                or f.file_size > 1_000_000
                or stat.S_ISLNK(f.external_attr >> 16)
            ):
                raise ValueError("Invalid input " + k)
            with (dest / k).open("xb") as out:
                out.write(z.read(f))
    verify(dest)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True, help="Existing D3 or paper replay")
    p.add_argument("--out", type=Path, required=True, help="New output directory")
    p.add_argument("--cache", type=Path, required=True, help="Directory for the 79 NASA CDFs")
    p.add_argument("--offline", action="store_true", help="Use only local metadata and CDFs")
    p.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    source = p.add_mutually_exclusive_group()
    source.add_argument("--archive", type=Path, help="Offline materials ZIP at the pinned revision")
    source.add_argument("--study", type=Path, help="Offline study from main")
    a = p.parse_args()
    if a.offline and not (a.archive or a.study):
        p.error("Offline runs require --study or --archive")
    if not any((a.run / k / "input-grid/d3/ledger.csv").is_file() for k in ("calendar", "")):
        p.error("Supply the full replay or a single D3 replay")
    if a.out.exists():
        p.error("--out must be new")
    a.out.mkdir(parents=True)
    study = a.study
    if study:
        verify(study)
    else:
        study = a.out / "study"
        if a.archive:
            unpack(a.archive, study)
        else:
            sys.path.insert(0, str(HERE.parents[2] / "reproduce"))
            from public_materials import retrieve

            with TemporaryDirectory(dir=a.out) as tmp:
                archive = Path(tmp) / "materials.zip"
                retrieve(
                    "https://codeload.github.com/ZubinZhou/SpaceWx-Bench/zip/" + REVISION, archive
                )
                unpack(archive, study)

    def run(script, *opts):
        subprocess.run(
            [
                sys.executable,
                "-B",
                str(HERE / script),
                "--study",
                str(study),
                "--cache",
                str(a.cache),
                *map(str, opts),
            ],
            check=True,
        )

    if not a.offline:
        run("fetch.py", "--workers", a.workers)
    report = a.out / "report.json"
    run("audit.py", "--run", a.run, "--out", report)
    run("check.py", "--run", a.run, "--report", report, "--out", a.out / "check.json")
    for k in ("report.json", "check.json"):
        if (a.out / k).read_bytes() != (study / k).read_bytes():
            raise ValueError("Reference differs: " + k)
    print("Exactly reproduced the hourly audit and independent time conversion.")


if __name__ == "__main__":
    main()
