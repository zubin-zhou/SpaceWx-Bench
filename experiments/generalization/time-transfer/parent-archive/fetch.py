"""Retrieve the 79 dated SWEAP/SPC files fixed in the public study metadata."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path
import re
import time
from urllib.request import Request, urlopen

MANIFEST = "9316d741dd74ea997117e3d860a85ef8922a8a840a257ea88c98b5db0d71bfd0"
BASE = "https://spdf.gsfc.nasa.gov/pub/data/psp/sweap/spc/l3/l3i/"
CUTOFF = datetime.fromisoformat("2026-12-12T15:28:13+00:00")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def records(manifest):
    data = manifest.read_bytes()
    if sha(data) != MANIFEST:
        raise ValueError("Wrong NASA metadata")
    wanted = []
    for key, r in json.loads(data).items():
        if r["status"] != "eligible" or r["mission"] != "psp":
            continue
        if not r["url"].startswith(BASE + r["time"][:4] + "/" + key + "_v") or not re.fullmatch(
            r"psp_swp_spc_l3i_[0-9]{8}_v[0-9]+[.]cdf", r["url"].split("/")[-1]
        ):
            raise ValueError("Unexpected daily source")
        if datetime.fromisoformat(r["modified"]) > CUTOFF:
            raise ValueError("Modified after protocol cutoff")
        wanted.append(r)
    if len(wanted) != 79 or sum(r["bytes"] for r in wanted) != 133062493:
        raise ValueError("SPC screen changed")
    return wanted


def fetch(out, meta, expected):
    name = meta["url"].split("/")[-1]
    path = out / name
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Unexpected cache path for " + name)
    for attempt in range(3):
        try:
            if path.is_file():
                data = path.read_bytes()
            else:
                headers = {
                    "Accept-Encoding": "identity",
                    "User-Agent": "SpaceWx-Bench historical archive check",
                }
                if meta["etag"]:
                    headers["If-Match"] = meta["etag"]
                with urlopen(Request(meta["url"], headers=headers), timeout=40) as r:
                    if (
                        r.status != 200
                        or r.headers.get("ETag") != meta["etag"]
                        or r.url != meta["url"]
                    ):
                        raise ValueError("Object identity changed " + name)
                    if parsedate_to_datetime(r.headers["Last-Modified"]) != datetime.fromisoformat(
                        meta["modified"]
                    ):
                        raise ValueError("Product time changed " + name)
                    data = r.read(meta["bytes"] + 1)
            if len(data) != meta["bytes"]:
                raise ValueError("Product size changed " + name)
            tag = sha(data)
            if expected is not None and tag != expected[name]:
                raise ValueError("Product digest changed " + name)
            if not path.is_file():
                with path.open("xb") as f:
                    f.write(data)
            return name, tag
        except (OSError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def checksums(study):
    b = (study / "file-hashes.json").read_bytes()
    if sha(b) != "5b51ac98438ff2d1c082a4b44e1699b254208a6a4b7b7caa6420a64cec11cf36":
        raise ValueError("Wrong file hashes")
    return json.loads(b)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--study", type=Path, required=True)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--workers", type=int, choices=(1, 2, 3, 4), default=3)
    a = p.parse_args()
    selected = records(a.study / "objects.json")
    a.cache.mkdir(exist_ok=True, parents=True)
    expected = checksums(a.study)
    with ThreadPoolExecutor(a.workers) as pool:
        recovered = dict(pool.map(lambda r: fetch(a.cache, r, expected), selected))
    if recovered != expected:
        raise ValueError("File set differs")
    print("Checked", len(recovered), "SPC files")


if __name__ == "__main__":
    main()
