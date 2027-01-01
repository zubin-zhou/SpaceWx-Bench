"""Restore the 16 official OMNI2 inputs required for exact D2 readout replay."""

from argparse import ArgumentParser
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from zipfile import ZipFile

import requests


MANIFEST_SHA = "9a89c168fe7cd6ef31ffc3a527ca08c7c39bad97d5e5578e0c6259703e403577"
MIRRORS = {"cdaweb.gsfc.nasa.gov": "spdf.gsfc.nasa.gov", "spdf.gsfc.nasa.gov": "cdaweb.gsfc.nasa.gov"}


def resolve(record, cache, sources):
    name = f"omni2_{record['year']}.dat"
    expected = record["sha256"]
    target = cache / name
    if target.is_file():
        if sha256(target.read_bytes()).hexdigest() != expected:
            raise ValueError(f"Existing output has the wrong identity: {name}")
        return {"file": name, "sha256": expected, "source": "existing exact cache", "verified": True}

    attempts = []
    for root in sources:
        path = root / name
        if path.is_file():
            data = path.read_bytes()
            actual = sha256(data).hexdigest()
            attempts.append({"source": "local candidate", "sha256": actual})
            if len(data) == record["size"] and actual == expected:
                target.write_bytes(data)
                return {"file": name, "sha256": expected, "source": "local candidate", "verified": True}

    url = record["url"]
    host = url.split("/")[2]
    alternatives = [url, url.replace(host, MIRRORS[host], 1)]
    with requests.Session() as session:
        session.trust_env = False
        for endpoint in alternatives:
            try:
                with session.get(endpoint, timeout=(8, 25), stream=True, allow_redirects=False,
                                 headers={"Accept-Encoding": "identity"}) as response:
                    reply = {"url": endpoint, "status": response.status_code,
                             "last_modified": response.headers.get("Last-Modified")}
                    attempts.append(reply)
                    if response.status_code != 200:
                        continue
                    data = response.raw.read(record["size"] + 1)
                    actual = sha256(data).hexdigest()
                    reply.update(bytes=len(data), sha256=actual)
                    if len(data) == record["size"] and actual == expected:
                        tmp = target.with_suffix(".part")
                        tmp.write_bytes(data)
                        tmp.replace(target)
                        return {"file": name, "sha256": expected, "source": endpoint, "verified": True,
                                "attempts": attempts}
            except (requests.RequestException, OSError) as error:
                attempts.append({"url": endpoint, "error": str(error)})
    return {"file": name, "sha256": expected, "verified": False, "attempts": attempts}


def main():
    cli = ArgumentParser(description=__doc__)
    cli.add_argument("--manifest", required=True, type=Path)
    cli.add_argument("--source", type=Path, action="append", default=[])
    cli.add_argument("--out", required=True, type=Path)
    args = cli.parse_args()
    if sha256(args.manifest.read_bytes()).hexdigest() != MANIFEST_SHA:
        raise ValueError("Original R2 public manifest has a different identity")
    with ZipFile(args.manifest) as source:
        entries = json.loads(source.read("c2_scalar_raw_file_manifest.json"))["OMNI2_and_Kyoto_Dst"]
    entries = [entry for entry in entries if 2010 <= entry["year"] <= 2025]
    if sorted(entry["year"] for entry in entries) != list(range(2010, 2026)):
        raise ValueError("Wrong registered annual OMNI inventory")
    directory = args.out / "omni"
    directory.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        receipts = list(pool.map(lambda entry: resolve(entry, directory, args.source), entries))
    done = sum(record["verified"] for record in receipts)
    with (args.out / "recovery.json").open("w", encoding="utf-8") as output:
        json.dump({"verified_exact_files": done, "required": len(entries), "records": receipts}, output, indent=2)
    print(f"Verified {done}/{len(entries)} exact D2 files", flush=True)
    if done != len(entries):
        sys.exit(1)


if __name__ == "__main__":
    main()
