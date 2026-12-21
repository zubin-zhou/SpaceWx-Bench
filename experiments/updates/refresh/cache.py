"""Verify local provider files. Only --fetch requests missing objects, with locked dates and digests."""

import argparse
import calendar
import hashlib
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlsplit
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime

HERE = Path(__file__).resolve().parent
LIMIT = datetime(2026, 12, 13, 15, 9, 54, tzinfo=timezone.utc)
PRIOR = "Wed, 25 Nov 2026 19:08:39 GMT"
MAGNET = "https://zenodo.org/records/8197443/files/private.zip"
OMNI = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/"
YEARS = "249172671cb598b6c96defc61a403c46bcfe85e421dd37ff040aafd522a5bf63"
STREAMS = "71d3a4a03ded8d21ffa601211ad9b01355a68c35c126a1d44f019d6748cd8e59"


def need(x, k):
    if not x:
        raise ValueError(k)


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def sources():
    ref = (HERE / "years.json").read_bytes()
    data = (HERE / "streams-inputs.json").read_bytes()
    need(digest(ref) == YEARS and digest(data) == STREAMS, "Source definitions")
    for y, expected in json.loads(ref).items():
        file = f"omni2_{y}.dat"
        special = y == "2026"
        count = 273 if special else 365 + int(calendar.isleap(int(y)))
        yield (
            "omni2_2026_Jan-Sep.dat" if special else file,
            OMNI + file,
            expected,
            328 * 24 * count,
            special,
        )
    yield "private.zip", MAGNET, json.loads(data)["archives"]["private"], 112217628, False


def obtain(url, n, prefix):
    headers = {"Accept-Encoding": "identity", "User-Agent": "SpaceWx-Bench/observations"}
    if url.startswith(OMNI):
        headers["If-Unmodified-Since"] = PRIOR if prefix else "Sun, 13 Dec 2026 15:09:54 GMT"
    with urlopen(Request(url, headers=headers), timeout=120) as r:
        parsed = urlsplit(r.geturl())
        need(
            parsed.scheme == "https"
            and parsed.hostname == urlsplit(url).hostname
            and r.status == 200,
            "Unexpected source response",
        )
        if url.startswith(OMNI):
            stamp = r.getheader("Last-Modified")
            need(stamp and parsedate_to_datetime(stamp) <= LIMIT, "Source outside lock")
            if prefix:
                need(stamp == PRIOR, "Historical prefix unavailable from this object")
        return r.read(n if prefix else n + 1)


def run(cache, fetch):
    total = 0
    size = 0
    if fetch:
        cache.mkdir(exist_ok=True, parents=True)
    for name, url, expected, n, prefix in sources():
        file = cache / name
        if file.exists():
            need(
                file.is_file()
                and file.stat().st_size == n
                and digest(file.read_bytes()) == expected,
                "Incorrect pinned file " + name,
            )
        else:
            need(
                fetch,
                "Missing "
                + name
                + ". Supply the pinned research cache or use the offline release.",
            )
            try:
                payload = obtain(url, n, prefix)
            except OSError as exc:
                raise RuntimeError(
                    f"Cannot retrieve {name}. Keep the old edition or use the offline data."
                ) from exc
            need(
                len(payload) == n and digest(payload) == expected,
                "Refuse another edition of " + name,
            )
            with file.open("xb") as f:
                f.write(payload)
        total += 1
        size += n
        print(name, expected, flush=True)
    print(total, "pinned files", size, "bytes")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument(
        "--fetch", action="store_true", help="Explicitly retrieve missing locked targets"
    )
    a = p.parse_args()
    run(a.cache, a.fetch)
