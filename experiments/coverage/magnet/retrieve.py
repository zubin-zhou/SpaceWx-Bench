"""Fetch the two public V1 MagNet ZIPs and verify the pinned contents."""

import argparse
from pathlib import Path
import time
import requests

from prepare_panel import hashes

URL = "https://zenodo.org/records/8197443/files/"
FILES = {
    "private.zip": dict(
        bytes=112217628,
        md5="ed5cdc66cf63608490e00e3166180811",
        sha256="91da0ee5bc82e9040029ecfafc4407a279e85a5b6fc5556fec7621d443cd8227",
    ),
    "public.zip": dict(
        bytes=287399979,
        md5="3f9b3ef7fa405dc67ab0f7b50a1736f9",
        sha256="0e26ae15e32f89e8f29dd8a78807fe3c72de9bd8bc83de4b3618811b29a57569",
    ),
}
CHUNK = 50000000


def part(session, url, start, end, size):
    for attempt in range(4):
        try:
            with session.get(
                url,
                headers={"Range": f"bytes={start}-{end}", "Accept-Encoding": "identity"},
                stream=True,
                timeout=(15, 100),
            ) as r:
                if r.status_code in (429, 500, 502, 503, 504):
                    delay = r.headers.get("Retry-After", "")
                    if delay.isdigit() and int(delay) > 180:
                        raise ValueError("Retry later, following the provider's Retry-After")
                    if attempt == 3:
                        r.raise_for_status()
                    time.sleep(int(delay) if delay.isdigit() else 5 * (2**attempt))
                    continue
                r.raise_for_status()
                if (
                    r.status_code != 206
                    or r.headers.get("Content-Range") != f"bytes {start}-{end}/{size}"
                ):
                    raise ValueError(
                        "Zenodo did not return the expected range. Supply the two original ZIPs in the cache."
                    )
                body = bytearray()
                for block in r.iter_content(256 * 1024):
                    body.extend(block)
                    if len(body) > end + 1 - start:
                        raise ValueError("Oversized response")
                if len(body) != end + 1 - start:
                    raise ConnectionError("Transfer interrupted")
                return body
        except requests.HTTPError:
            raise
        except (OSError, requests.exceptions.ChunkedEncodingError):
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))
    raise RuntimeError("Range request failed")


def download(session, path, size):
    pending = path.with_suffix(".zip.partial")
    if pending.is_symlink() or (pending.exists() and not pending.is_file()):
        raise ValueError("Unexpected partial file")
    start = pending.stat().st_size if pending.exists() else 0
    if start > size:
        raise ValueError("Oversized partial file")
    with pending.open("ab") as out:
        while start < size:
            end = min(start + CHUNK, size) - 1
            block = part(session, URL + path.name + "?download=1", start, end, size)
            out.write(block)
            out.flush()
            start = end + 1
            print(path.name, start, "of", size, flush=True)
    if hashes(pending) != FILES[path.name]:
        raise ValueError("Archive digest mismatch, use a clean MagNet cache")
    if path.exists() or path.is_symlink():
        raise FileExistsError(path)
    pending.rename(path)


def verify(folder, offline):
    folder.mkdir(parents=True, exist_ok=True)
    with requests.Session() as session:
        for name, record in FILES.items():
            path = folder / name
            if path.is_symlink():
                raise ValueError("Use regular ZIP files")
            if not path.exists():
                if offline:
                    raise FileNotFoundError("Missing Zenodo ZIP " + name)
                download(session, path, record["bytes"])
            if not path.is_file() or hashes(path) != record:
                raise ValueError("Unexpected contents for " + name)
    print("Verified both V1 MagNet archives.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--offline", action="store_true")
    opts = parser.parse_args()
    verify(opts.cache, opts.offline)
