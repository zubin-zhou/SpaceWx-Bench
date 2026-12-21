"""Regenerate the capture crosswalk inputs from frozen *local* originals.
The public analysis normally starts from digests.csv and captures.csv.
The optional raw path accepts the earlier RSGA archive, the recent RSGA ZIP,
one or more folders with NCEI bulletin files, and the saved dated CDX indexes.
Never treats a current website response as a historical product.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import base64
import hashlib
import json
import zipfile
from datetime import datetime

from common import need, original, read, sha, write
from early import originals

HEAD = {
    "sgarf": b":Product: Report of Solar-Geophysical Activity",
    "3-day-forecast": b":Product: 3-Day Forecast",
}


def ident(raw):
    return base64.b32encode(hashlib.sha1(raw, usedforsecurity=False).digest()).decode()


def title(raw, product):
    need(raw.startswith((b":Product:", b"Product:")) and b"\n" in raw, "No product header")
    cut = raw.index(b"\n")
    return HEAD[product] + raw[cut - int(raw[cut - 1 : cut] == b"\r") :]


def raw_files(data, earlier, recent, dirs):
    legacy = originals(earlier)
    for r in read(data / "earlier.csv"):
        n = r["date"].replace("-", "") + "RSGA.txt"
        yield "sgarf", "earlier", n, r["doc"], legacy[n]
    with zipfile.ZipFile(recent) as z:
        for r in original(data, "documents"):
            if r["kind"] == "RSGA":
                yield "sgarf", "recent", r["filename"], r["sha256"], z.read(r["filename"])
    for r in original(data, "messages"):
        if r["archive"] == "ncei":
            n = r["member"]
            need(Path(n).name == n, n)
            copies = [(d / n).read_bytes() for d in dirs if (d / n).is_file()]
            matches = [b for b in copies if sha(b) == r["sha256"]]
            need(matches, n)
            yield "3-day-forecast", "ncei", n, r["sha256"], matches[0]


def generate(data, earlier, recent, dirs):
    for product, group, name, digest, raw in raw_files(data, earlier, recent, dirs):
        need(sha(raw) == digest, name)
        endpoint = title(raw, product)
        yield dict(
            product=product,
            group=group,
            member=name,
            original_sha256=digest,
            endpoint_sha256=sha(endpoint),
            cdx_digest=ident(endpoint),
        )


def metadata(folder):
    for key in HEAD:
        for era in ("earlier", "cdx", "timemap"):
            rows = json.loads((folder / (key + "-" + era)).read_bytes())
            arc = "IA"
            if era == "timemap":
                arc = "PT"
                rows = [
                    (r["tstamp"], r["originalURL"], str(r["statusCode"]), r["digest"])
                    for r in rows["response_items"]
                    if r["statusCode"] == 200
                ]
            else:
                need(rows.pop(0) == ["timestamp", "original", "statuscode", "digest"], "CDX schema")
            for stamp, url, status, tag in rows:
                need(
                    stamp[:8] <= "20260930"
                    and status == "200"
                    and url.endswith("/text/" + key + ".txt"),
                    "Unexpected index",
                )
                dt = datetime.strptime(stamp, "%Y%m%d%H%M%S")
                p = folder / (key + "-" + stamp)
                near = (
                    dt.hour == 22 if key == "sgarf" else dt.hour in (0, 12) and 30 <= dt.minute < 35
                )
                raw = ""
                if p.is_file():
                    block = p.read_bytes()
                    need(
                        ident(block) == tag and block.startswith(HEAD[key]),
                        "Historical replay at " + stamp,
                    )
                    raw = sha(block)
                yield dict(
                    archive=arc,
                    product=key,
                    stamp=dt.isoformat() + "Z",
                    url=url,
                    digest=tag,
                    near=int(near),
                    direct_sha256=raw,
                )


if __name__ == "__main__":
    data, folder, earlier, recent, out, *dirs = map(Path, sys.argv[1:])
    d = list(generate(data, earlier, recent, dirs))
    c = list(metadata(folder))
    print("originals", len(d), "HTTP 200 entries", len(c))
    write(out / "digests.csv", d)
    write(out / "captures.csv", c)
