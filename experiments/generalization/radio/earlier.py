"""Extract just the earlier NOAA reports for optional timing verification.

Source: E. Camporeale (2025), doi:10.5281/zenodo.16620803, CC BY 4.0.
Never extracts paths from the supplied file. No notebooks are run.
"""

from argparse import ArgumentParser
from hashlib import sha256, md5
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile, ZIP_DEFLATED

sys.path.insert(0, str(Path(__file__).resolve().parent))
from raw_review import HISTORY, history, check

URL = "https://zenodo.org/api/records/16620803/files/data.zip/content"
SIZE = 54538100


def project(f):
    with ZipFile(f) as z:
        rows = {}
        for item in z.infolist():
            p = Path(item.filename)
            if not p.parent.name.endswith("_RSGA"):
                continue
            name = p.name
            if (
                not re.fullmatch(r"\d{8}RSGA\.txt", name)
                or not "20091231" <= name[:8] <= "20221230"
            ):
                continue
            check(name not in rows and 0 < item.file_size < 100000 and not item.flag_bits & 1, name)
            rows[name] = z.read(item)
    signature = "".join(name + " " + sha256(rows[name]).hexdigest() + "\n" for name in sorted(rows))
    check(
        len(rows) == 4735 and sha256(signature.encode()).hexdigest() == HISTORY,
        "Earlier NOAA reports",
    )
    return rows


def get():
    import requests

    with requests.get(URL, stream=True, timeout=(12, 120)) as r:
        r.raise_for_status()
        data = bytearray()
        for block in r.iter_content(65536):
            data.extend(block)
            check(len(data) <= SIZE, "Size")
    check(
        len(data) == SIZE
        and md5(data, usedforsecurity=False).hexdigest() == "7c119557dd25620405edd62ceb83e640",
        "Release identity",
    )
    return BytesIO(data)


def ranges():
    # Some caches only return the complete RSGA section and directory in pieces.
    import requests

    f = Path(__file__).resolve().parents[1] / "dispatch/history.json"
    content = f.read_bytes()
    check(
        sha256(content).hexdigest()
        == "4245230dc383c0ec02b202de616263a661debf3d2b0e6ec9f2cfdaf88121a918",
        "Range specification",
    )
    out = bytearray(SIZE)
    for first, last, want in json.loads(content)["ranges"]:
        with requests.get(
            URL,
            headers={"Range": f"bytes={first}-{last}", "Accept-Encoding": "identity"},
            stream=True,
            timeout=(12, 120),
        ) as reply:
            reply.raise_for_status()
            check(
                reply.status_code == 206
                and reply.headers.get("Content-Range") == f"bytes {first}-{last}/{SIZE}",
                "Range response",
            )
            buf = reply.raw.read(last - first + 2)
            check(len(buf) == last - first + 1 and sha256(buf).hexdigest() == want, "Range hash")
            out[first : last + 1] = buf
    return BytesIO(out)


def run(a):
    rows = project(a.archive if a.archive else ranges() if a.ranges else get())
    with ZipFile(a.out, "x", compression=ZIP_DEFLATED) as z:
        for k, v in sorted(rows.items()):
            z.writestr(k[:4] + "_RSGA/" + k, v)
    check(len(list(history(a.out))) == 3642, "Reopened archive")
    print(len(rows), HISTORY)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--archive", type=Path, help="Zenodo data.zip or the selected rsga.zip")
    group.add_argument("--download", action="store_true", help="Download the named Zenodo release")
    group.add_argument(
        "--ranges",
        action="store_true",
        help="Retrieve the four locked ranges of the same Zenodo file",
    )
    p.add_argument("--out", type=Path, required=True)
    run(p.parse_args())
