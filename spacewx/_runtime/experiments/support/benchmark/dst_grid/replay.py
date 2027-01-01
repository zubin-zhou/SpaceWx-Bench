"""Rebuild D2 on a fixed issue calendar using the official v1.1.0 kit and frozen OMNI2."""
from pathlib import Path
import argparse
import json
import os
import subprocess
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from dst_grid.commands import study
from dst_grid.evaluation import digest, expected_file, save

KIT_SHA = "d2a70b64d3cc59f2b371c4ef42af1bdddba33fa15a2039509c9927a7183bf9da"
LOCK = "3fe3d016c64e5f09c88cd096c998f7af96815090eeaad183c1369e0084a9c533"


def call(path, *args):
    env = os.environ.copy()
    for name in ("LOKY_MAX_CPU_COUNT", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
        env[name] = "1"
    env["PYTHONUTF8"] = "1"
    subprocess.run([sys.executable, "-B", path, *args], check=True, env=env)


def validate_kit(kit):
    manifest = kit / "SHA256SUMS"
    if digest(manifest) != KIT_SHA:
        raise ValueError("Use the unmodified release from reproduce/fetch_release.py core")
    for line in manifest.read_text(encoding="utf-8").splitlines():
        expected, name = line.split("  ",1)
        if digest(kit/name) != expected:
            raise ValueError(f"Modified archive input: {name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kit", type=Path, required=True, help="Extracted core kit")
    parser.add_argument("--run", type=Path, required=True, help="New D2 output directory")
    parser.add_argument("--omni", type=Path, help="Offline directory with the 16 pinned annual files")
    args = parser.parse_args()
    kit, run = args.kit.resolve(), args.run.resolve()
    validate_kit(kit)
    if digest(HERE/"protocol.md") != LOCK:
        parser.error("The frozen protocol changed")
    run.mkdir(parents=True, exist_ok=False)
    r2 = kit/"r2"
    manifest = r2/"public_manifest.zip"
    cache = run/"source"
    if args.omni:
        source = args.omni.resolve()
        cache.mkdir()
        annual = cache/"omni"
        annual.mkdir()
        with ZipFile(manifest) as z:
            records = json.loads(z.read("c2_scalar_raw_file_manifest.json"))["OMNI2_and_Kyoto_Dst"]
        for row in records:
            if not 2010 <= row["year"] <= 2025:
                continue
            src = source / ("omni2_%s.dat" % row["year"])
            if digest(src) != row["sha256"]:
                parser.error(f"OMNI2 byte mismatch for {src.name}")
            (annual / src.name).write_bytes(src.read_bytes())
        if len(list(annual.glob("*.dat"))) != 16:
            parser.error("Incomplete OMNI2 cache")
    else:
        call(HERE/"fetch_omni.py", "--manifest", manifest, "--out", cache)
    ref = run/"legacy.npz"
    call(r2/"rebuild_public_subset.py", "--task", "c2", "--candidate", r2/"toolkit", "--source", cache,
         "--manifest", manifest, "--expected", r2/"reports/c2.json", "--reference-out", ref,
         "--out", run/"legacy.json")
    call(HERE/"rebuild_d2_inputs.py", "--manifest", manifest, "--omni", cache/"omni",
         "--reference", ref, "--out", run/"inputs")
    call(HERE/"fit.py", "--kit", kit, "--omni", cache/"omni", "--reference", ref, "--out", run/"baselines")
    signatures = json.loads((HERE/"identities.json").read_bytes())
    for filename in signatures:
        expected_file(run, filename)
    study(run)
    save(run/"verification.json",dict(protocol_sha256=LOCK, original_kit_manifest_sha256=KIT_SHA,
         outputs=signatures, score_sha256=digest(run/"scores.csv"), python=sys.version.split()[0],
         scripts={s.name:digest(s) for s in sorted(HERE.glob("*.py"))}))
    print("Verified D2 calendar inputs and baselines. See scores.csv and study.json.")


if __name__=="__main__":
    main()
