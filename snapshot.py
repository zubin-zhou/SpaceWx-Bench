"""Restore the pinned Wind/PSP snapshot and optionally complete the benchmark cache."""
import argparse
import csv
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

ROOT = Path(__file__).resolve().parent
NAME = "SpaceWx-Wind-PSP.zip"
SHA = "928f461e5f68b793fd76b22a7d2059b63cb8d1a585cea74406b745464269ce7f"
URL = "https://raw.githubusercontent.com/zubin-zhou/SpaceWx-Bench/main/kits/" + NAME


def digest(data):
    return hashlib.sha256(data).hexdigest()


def restore(blob, cache):
    if digest(blob) != SHA:
        raise ValueError("Unexpected snapshot SHA-256. Get the archive matching this script.")
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        rows = list(csv.DictReader(z.read("manifest.csv").decode().splitlines()))
        entries = {r["path"]: z.read(r["path"]) for r in rows}
        if len(entries) != 227 or any(digest(entries[r["path"]]) != r["sha256"] for r in rows):
            raise ValueError("Snapshot member verification failed.")
        for name in z.namelist():
            if name.endswith("_receipt.json"):
                entries[name] = z.read(name)
    pending = []
    for name, data in entries.items():
        path = cache / name
        if not path.resolve().is_relative_to(cache):
            raise ValueError(f"Cache link points outside cache: {name}")
        if path.exists():
            if path.read_bytes() != data and not name.endswith("_receipt.json"):
                raise ValueError(f"Conflicting edition: {name}. Use a fresh cache.")
        else:
            pending.append((path, data))
    for path, data in pending:
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as stream:
            stream.write(data)
    print(f"Verified 227 observations. Installed {len(pending)} files including receipts.", flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--archive", type=Path, default=ROOT / "kits" / NAME)
    p.add_argument("--download", action="store_true", help="Download the snapshot if absent")
    p.add_argument("--fetch", action="store_true", help="Complete D1-D3 from providers if needed")
    p.add_argument("--proxy", action="store_true", help="Also check proxy inputs. Add --fetch to retrieve.")
    p.add_argument("--check-all", action="store_true", help="Verify D1-D3 even without --fetch")
    a = p.parse_args()
    cache = a.cache.resolve()
    blob = None
    if a.archive.is_file():
        blob = a.archive.read_bytes()
    elif a.download:
        try:
            with urllib.request.urlopen(URL, timeout=90) as response:
                blob = response.read(15000000)
        except OSError:
            if not a.fetch:
                raise
            print("Snapshot unavailable. Trying original providers.", flush=True)
    if blob is not None:
        restore(blob, cache)
    elif not a.fetch:
        p.error("Supply --archive PATH or enable --download.")
    if a.fetch or a.check_all or a.proxy:
        cache.mkdir(parents=True, exist_ok=True)
        audit = Path(tempfile.mkdtemp(prefix="audit-", dir=cache))
        print("Audit directory:", audit, flush=True)
        def check(cmd, *args):
            subprocess.run([sys.executable, str(ROOT / "wxbench.py"), cmd, *args,
                            "--audit", str(audit / (cmd + ".json"))] +
                           (["--fetch"] if a.fetch else []), check=True)
        check("data", "--cache", str(cache))
        if a.proxy:
            check("proxy", "--source", str(cache / "proxy"), "--reuse-d2", str(cache))
    print("Ready:", cache)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
