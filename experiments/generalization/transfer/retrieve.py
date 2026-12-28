"""Optional source reconstruction. No request is made by the packaged replay."""

import hashlib
import json
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from archive_id import HERE, logical_id, match, sha


ZENODO_API = "https://zenodo.org/api/records/16620803/files/data.zip/content"
ZENODO_WEB = "https://zenodo.org/records/16620803/files/data.zip?download=1"


def transient(error):
    import requests
    from urllib3.exceptions import ReadTimeoutError

    if isinstance(error, requests.HTTPError):
        return error.response is not None and error.response.status_code in (502, 503, 504)
    # requests wraps a timeout during iter_content in ConnectionError.
    return isinstance(error, requests.Timeout) or (
        isinstance(error, requests.ConnectionError)
        and any(isinstance(arg, ReadTimeoutError) for arg in error.args)
    )


def fetch(url, limit, interval=None):
    import requests

    try:
        return fetch_once(url, limit, interval)
    except requests.RequestException as error:
        if url not in (ZENODO_API, ZENODO_WEB) or not transient(error):
            raise
        alternate = ZENODO_WEB if url == ZENODO_API else ZENODO_API
        print("Retrying the same Zenodo file via", alternate, interval, flush=True)
        return fetch_once(alternate, limit, interval)


def fetch_once(url, limit, interval=None):
    import requests

    hosts = {
        "raw.githubusercontent.com",
        "vo-tap.oma.be",
        "mesonet.agron.iastate.edu",
        "www.ngdc.noaa.gov",
        "zenodo.org",
    }
    p = urlsplit(url)
    if p.scheme != "https" or p.hostname not in hosts:
        raise ValueError("unsupported source")
    headers = {"Accept-Encoding": "identity"}
    if interval:
        headers["Range"] = "bytes=%d-%d" % tuple(interval)
    time.sleep(1)
    with requests.get(url, headers=headers, timeout=(16, 90), stream=True) as r:
        r.raise_for_status()
        if not r.url.startswith("https://"):
            raise ValueError("insecure redirect")
        if interval:
            a, b = interval
            if r.status_code != 206 or not r.headers.get("Content-Range", "").startswith(
                f"bytes {a}-{b}/"
            ):
                raise ValueError("range unsupported")
        body = bytearray()
        for piece in r.iter_content(65536):
            body.extend(piece)
            if len(body) > limit:
                raise ValueError("unexpected size")
    return bytes(body)


def chunked(url, limit, interval):
    import requests

    try:
        return fetch(url, limit, interval)
    except requests.RequestException as error:
        if not transient(error):
            raise
        if not interval or interval[1] - interval[0] < 600000:
            raise
        a, b = interval
        m = (a + b) // 2
        return chunked(url, limit, (a, m)) + chunked(url, limit, (m + 1, b))


def full_verification():
    record = json.loads((HERE / "extra_checks.json").read_bytes())["zenodo"]
    body = fetch(record["url"], record["bytes"])
    good = (
        sha(body) == record["sha256"]
        and hashlib.md5(body, usedforsecurity=False).hexdigest() == record["md5"]
    )
    if not good:
        raise ValueError("full Zenodo version")
    return body


def run(dest, whole=False, restore_tap=False):
    from sidc_fetch import download

    specs = json.loads((HERE / "archives.json").read_bytes())
    canonical = json.loads((HERE / "canonical.json").read_bytes())
    obj = full_verification() if whole else None
    for k, item in specs.items():
        if k.startswith("sidc/"):
            continue
        out = dest / k
        if out.exists():
            if logical_id(k, out.read_bytes()) != canonical[k]:
                raise ValueError(k)
            continue
        interval = item.get("range")
        if interval and obj is not None:
            contents = obj[interval[0] : interval[1] + 1]
        else:
            contents = chunked(item["url"], 30000000, interval)
        if k == "pre/sidc_202609.csv" and restore_tap:
            from table_versions import recover

            print("Live TAP SHA-256", sha(contents), flush=True)
            contents, count = recover(contents)
            print("Restored frozen TAP, changed rows", count, "SHA-256", sha(contents), flush=True)
        if logical_id(k, contents) != canonical[k]:
            raise ValueError("source drift: " + k)
        out.parent.mkdir(parents=True, exist_ok=True)
        with out.open("xb") as fp:
            fp.write(contents)
        print("Verified", k, flush=True)
    download(dest / "sidc")
    print(match(dest))


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--whole-zenodo", action="store_true")
    parser.add_argument(
        "--restore-tap",
        action="store_true",
        help="Apply a bounded, disclosed repair to recover the exact frozen table",
    )
    args = parser.parse_args()
    run(args.folder, args.whole_zenodo, args.restore_tap)
