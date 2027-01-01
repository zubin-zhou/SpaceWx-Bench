"""Read the pinned kit, reference outputs and ephemerides from a public GitHub ZIP.

The digest of each wanted file is pinned in the source checkout. GitHub can
repack archives, so no trust is placed in the ZIP name or compression bytes.
"""
import argparse
import hashlib
from http.client import IncompleteRead
import json
from pathlib import Path
import re
import stat
import sys
from tempfile import TemporaryDirectory
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
from zipfile import ZipFile

from check_references import inputs
from compare_results import identities
from fetch_release import REGISTRY

REVISION = "0a1e337420a216eac8a866370d43d25fda178049"
REPOSITORY = "ZubinZhou/SpaceWx-Bench"
MAX_ZIP = 64_000_000
MAX_FILE = 8_000_000

# Exact public JSON containers. The original verifiers separately check the vector contents.
VECTORS = {
    "spacecraft/psp_orbits.json": "ffd75099d558c6801708a1db41b4909cc32a9ed413f2134c475ebe49e4fcd6de",
    "spacecraft/solo_orbits.json": "a26052b5b33c53969178b63c54194ddbaaa09106933ff523ec41e0fdba791a78",
    "transfer/solo_later_orbits.json": "b56fa7dd9ee12c6096cf1babf1f8e9ad4b10ad12653298086c8f119ed9e08599",
}


def required_files():
    core = json.loads(REGISTRY.read_bytes())["core"]
    paths = {"releases/"+core["file"]: ("release.zip", core["sha256"])}
    for path, checksum in inputs().values():
        paths["companions/"+path] = ("references/"+path, checksum)
    for path, checksum in identities(True, near_first=True).items():
        paths["companions/time-transfer/outputs/"+path] = ("expected/"+path, checksum)
    for path, checksum in VECTORS.items():
        paths["companions/horizons-vectors/"+Path(path).name] = (path, checksum)
    if len(paths) != 86 or len({x[0] for x in paths.values()}) != 86:
        raise ValueError("Incomplete or ambiguous file list")
    return paths


def retrieve(url, target):
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": "SpaceWx-Bench/replay"}), timeout=75) as r:
                if r.status != 200:
                    raise ValueError("Unexpected HTTP response")
                size = r.headers.get("Content-Length")
                with target.open("wb") as f:
                    while block := r.read(256 * 1024):
                        if f.tell() + len(block) > MAX_ZIP:
                            raise ValueError("Materials ZIP exceeds size limit")
                        f.write(block)
                    if size is not None and f.tell() != int(size):
                        raise ConnectionError("Truncated materials ZIP")
            return
        except (ConnectionError, TimeoutError, URLError, IncompleteRead) as exc:
            transient = not isinstance(exc, HTTPError) or exc.code in {408, 429, 500, 502, 503, 504}
            if attempt == 2 or not transient:
                raise
            print("Interrupted GitHub ZIP transfer. Retrying.", file=sys.stderr)
            time.sleep(2**attempt)


def unpack(archive, staged, revision, subset=None):
    selection = {k: v for k, v in required_files().items()
                 if subset is None or v[0] in subset}
    if not selection or (subset is not None and len(selection) != len(subset)):
        raise ValueError("Unknown or empty materials subset")
    unpack_selected(archive, staged, revision, selection)


def unpack_selected(archive, staged, revision, selection):
    """Extract a local allowlist of archive members and verify every content digest."""
    if not selection or len({record[0] for record in selection.values()}) != len(selection):
        raise ValueError("Empty or ambiguous selection")
    if archive.stat().st_size > MAX_ZIP:
        raise ValueError("Materials ZIP exceeds size limit")
    root = "SpaceWx-Bench-" + revision + "/"
    wanted = {root+k: v for k, v in selection.items()}
    found = set()
    with ZipFile(archive) as z:
        for item in z.infolist():
            if item.filename not in wanted:
                continue
            relative, expected = wanted[item.filename]
            if (item.filename in found or stat.S_ISLNK(item.external_attr >> 16)
                    or item.file_size > MAX_FILE):
                raise ValueError("Duplicate, link or oversized file: " + relative)
            target = staged / relative
            if not target.resolve().is_relative_to(staged.resolve()):
                raise ValueError("Output outside staging directory")
            data = z.read(item)
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError("Wrong digest: " + relative)
            target.parent.mkdir(parents=True, exist_ok=True)
            with target.open("xb") as f:
                f.write(data)
            found.add(item.filename)
    if found != set(wanted):
        raise ValueError("Missing archive member: " + sorted(set(wanted) - found)[0])


def prepare(out, revision=REVISION, archive=None, subset=None):
    # The compact layout places the registry inside reproduce/, while the
    # starter, installed package and portable export have a shared parent.
    support = Path(__file__).resolve().parents[1]
    root = support.parents[1] if support.name == "support" and support.parent.name == "experiments" else support
    local = {k: (support / "companions/horizons-vectors" / Path(k).name, v) for k,v in VECTORS.items()}
    local["release.zip"] = (root / "kits/calendar-input.zip", json.loads(REGISTRY.read_bytes())["core"]["sha256"])
    if subset and set(subset) <= set(local) and archive is None and revision == REVISION:
        for key in sorted(subset):
            src, expected = local[key]
            data = src.read_bytes()
            if hashlib.sha256(data).hexdigest() != expected:
                raise ValueError(key)
            target = out/key
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as dest:
                dest.write(data)
        return
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Specify a full commit ID")
    if out.exists() or out.is_symlink():
        raise FileExistsError("Use a new directory for public materials")
    out.parent.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=out.parent) as tmp:
        staged = Path(tmp) / "verified"
        if archive is None:
            archive = Path(tmp) / "materials.zip"
            retrieve(f"https://codeload.github.com/{REPOSITORY}/zip/{revision}", archive)
        unpack(archive, staged, revision, subset)
        if out.exists() or out.is_symlink():
            raise FileExistsError(out)
        staged.rename(out)
    if subset is None:
        print("Verified 1 kit, 3 vector tables, 7 historical checks and 75 result files from", revision, flush=True)
    else:
        print("Verified", len(subset), "public file(s) from", revision, flush=True)


def primary_vectors(cache):
    """Stage only the two D3 tables. Existing containers are checked by retrieve.py."""
    subset = {k for k in VECTORS if k.startswith("spacecraft/") and not (cache/k).exists()}
    if not subset:
        return
    cache.mkdir(exist_ok=True, parents=True)
    with TemporaryDirectory(dir=cache) as tmp:
        stage = Path(tmp) / "vectors"
        prepare(stage, subset=subset)
        for k in sorted(subset):
            dest = cache/k
            dest.parent.mkdir(exist_ok=True, parents=True)
            if dest.exists() or dest.is_symlink():
                raise FileExistsError(dest)
            (stage/k).rename(dest)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True, help="New directory for verified inputs")
    p.add_argument("--archive", type=Path, help="Use the public ZIP already downloaded")
    p.add_argument("--revision", default=REVISION, help="Full materials commit")
    a = p.parse_args()
    prepare(a.out, a.revision, a.archive)
