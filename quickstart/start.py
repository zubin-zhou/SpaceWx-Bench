"""Run from the Quickstart folder. Default uses the four bundled tasks."""
import argparse
import hashlib
from importlib import metadata
import os
from pathlib import Path
import subprocess
import sys
import time
from urllib.request import Request, urlopen

from spacewx_data import INPUTS, INPUTS_SHA, check_inputs, install_inputs, reuse_offline
from spacewx_data import ROOT, ML, LOCAL, call, prepare, OFFLINE, OFFLINE_SHA

URL = "https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/b50f642161e482db51318057ada492858cd6d747/kits/"


def download(name, expected, size):
    target = ROOT / name
    if target.is_file():
        if hashlib.sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Different file at {target}. Move it aside before retrying.")
        return target
    partial = target.with_suffix(".zip.part")
    for attempt in range(5):
        offset = partial.stat().st_size if partial.exists() else 0
        try:
            if offset < size:
                headers = {"Range": f"bytes={offset}-"} if offset else {}
                with urlopen(Request(URL + name, headers=headers), timeout=45) as r:
                    resume = r.status == 206
                    if resume and not r.headers.get("Content-Range", "").startswith(f"bytes {offset}-"):
                        raise ValueError("Incorrect download offset")
                    with partial.open("ab" if resume else "wb") as f:
                        while block := r.read(262144):
                            if f.tell() + len(block) > size:
                                raise ValueError("Unexpected archive size")
                            f.write(block)
            if partial.stat().st_size < size:
                raise OSError("Truncated download")
            if hashlib.sha256(partial.read_bytes()).hexdigest() != expected:
                raise ValueError(f"Bad checksum. Move {partial} aside and retry.")
            partial.rename(target)
            return target
        except OSError:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def dependencies(full):
    pins = (ML / "requirements-scalar.txt").read_text().splitlines() if full else ["numpy==2.2.6"]
    for pin in pins:
        name, version = pin.split("==")
        try:
            if metadata.version(name) == version:
                continue
        except metadata.PackageNotFoundError:
            pass
        print("Installing required packages in this folder only.", flush=True)
        call("-m", "pip", "install", "--disable-pip-version-check", "--target", LOCAL, "--upgrade", "--only-binary=:all:", *pins)
        if str(LOCAL) not in sys.path:
            sys.path.insert(0, str(LOCAL))
            os.environ["PYTHONPATH"] = str(LOCAL) + os.pathsep + os.environ.get("PYTHONPATH", "")
        break


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    modes = ap.add_mutually_exclusive_group()
    modes.add_argument("--all", action="store_true", help="Fetch provider data for D1-D7 and the proxy after reading README.md")
    modes.add_argument("--check-inputs", action="store_true", help="Download and check inputs without training")
    ap.add_argument("--providers", action="store_true", help="Use original provider route instead of Inputs ZIP")
    modes.add_argument("--offline", action="store_true", help="Download the D3 and wind-only R1 kit for offline use")
    modes.add_argument("--images", action="store_true", help="Download the verified Linux image evaluation kit")
    modes.add_argument("--frozen", action="store_true", help="Download the standalone ranking and warning replay")
    modes.add_argument("--data-only", action="store_true", help="Prepare D4-D7 without fitting")
    args = ap.parse_args()
    if args.providers and not (args.all or args.check_inputs):
        ap.error("--providers requires --all or --check-inputs")
    if args.offline:
        print("Verified Offline ZIP:", download(OFFLINE, OFFLINE_SHA, 59223012))
        return
    if args.images or args.frozen:
        name, digest, size = ("Images", "e48b8d3408ccdffb4f87fef116b39a5f615f1c9398c1d09c8be022603dd51727", 42419989) if args.images else ("Frozen", "9cdbc89004e9c0cd592c721a4f6ac1316fea9c461babdaadcd60716981a609c9", 7794839)
        print("Verified. Extract and follow the enclosed README:", download("SpaceWx-Bench-" + name + ".zip", digest, size))
        return
    if sys.version_info[:2] not in [(3, 11), (3, 12)]:
        raise ValueError("Use Python 3.11 or 3.12 with pip.")
    if args.check_inputs or (args.all and not (ROOT / "full/READY").is_file()):
        if args.providers:
            reuse_offline(ROOT / "observations")
        else:
            folders = (ROOT, ROOT.parent, ROOT / "kits", ROOT.parent / "kits")
            archive = next((d / INPUTS for d in folders if (d / INPUTS).is_file()), None)
            if archive is None:
                print("Downloading SpaceWx-Inputs.zip (58.8 MB) from GitHub...", flush=True)
                archive = download(INPUTS, INPUTS_SHA, 58775347)
            install_inputs(archive, ROOT / "observations")
        if args.check_inputs:
            check_inputs()
            return
    dependencies(args.all)
    base = prepare(args.all)
    print("Ready:", base / "arrays", flush=True)
    if not args.data_only:
        from spacewx_data import load_dataset, score_d7
        from example import candidates
        data = load_dataset()
        predict = candidates("D7")["smoothed_outlook"](data.train)
        result = score_d7(predict(data.test))
        print(f"D7 storm probability | {result['verified']} verified forecasts at 24 h | Brier loss {float(result['score']):.6f} (lower is better)")
        print("Explore Quickstart.ipynb or use: from spacewx_data import load_dataset")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, ImportError, subprocess.CalledProcessError) as exc:
        sys.exit(f"{exc}\nCheck the messages above and rerun the same command. Keep verified observations.")
