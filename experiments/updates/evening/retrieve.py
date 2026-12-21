"""Recover the two 22 UTC products from IEM. Compare decoded member identities, not ZIP metadata."""

import argparse
from datetime import datetime
from hashlib import sha256
import io
import json
from pathlib import Path
import re
from time import sleep
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
DIGEST = "da9c476e89daf8606c207e015a8b393e5242d0b2534689309dc90e597a873ff7"
REMOTE = "https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py"
PRODUCTS = {"DAYDSF": "FXXX01", "DAYPRE": "FXXX04"}
PERIODS = [
    ("2012-12-29" if y == 2013 else f"{y}-01-01", "2026-09-29" if y == 2026 else f"{y}-12-31")
    for y in range(2013, 2027)
]


def need(valid, reason):
    if not valid:
        raise ValueError(reason)


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def tasks():
    need(sha(HERE / "design.md") == DIGEST, "Protocol changed")
    for pil in PRODUCTS:
        for a, b in PERIODS:
            yield pil, a, b, f"{pil}_{a}_{b}.zip"


def records(data, pil, a, b):
    with ZipFile(io.BytesIO(data)) as z:
        size = z.infolist()
        need(len(size) < 9999 and sum(f.file_size for f in size) < 48_000_000, "Check archive size")
        for obj in size:
            tag = obj.filename
            need(re.fullmatch(pil + r"_\d{12}\.txt", tag) and 0 < obj.file_size < 100000, tag)
            wmo = datetime.strptime(tag[7:19], "%Y%m%d%H%M")
            need(a <= wmo.date().isoformat() <= b, "Out of period " + tag)
            data = z.read(obj)
            yield tag, sha256(data).hexdigest(), wmo, data


def fetch(session, pil, a, b):
    import requests

    params = dict(limit=9999, pil=pil, fmt="zip", sdate=a + "T00:00Z", edate=b + "T23:59Z")
    for n in range(4):
        sleep((1.2, 4, 10, 18)[n])
        try:
            with session.get(
                REMOTE, params=params, timeout=(15, 70), stream=True, allow_redirects=False
            ) as r:
                r.raise_for_status()
                data = r.raw.read(16_000_001, decode_content=True)
                need(
                    r.status_code == 200 and data.startswith(b"PK") and len(data) <= 16_000_000,
                    "Unexpected response",
                )
                return data
        except requests.RequestException:
            if n == 3:
                raise


def run(out, collect):
    import requests

    old = json.loads((HERE / "sources.json").read_bytes()) if not collect else None
    out.mkdir(exist_ok=True, parents=True)
    index = {}
    with requests.Session() as session:
        session.headers.update({"User-Agent": "SpaceWx-Bench/historical-forecast-replay"})
        for pil, a, b, name in tasks():
            p = out / name
            data = p.read_bytes() if p.exists() else fetch(session, pil, a, b)
            rows = sorted([key, h] for key, h, _, _ in records(data, pil, a, b))
            if old is not None:
                need(old[name] == rows, "Mismatching members " + name)
            if not p.exists():
                with p.open("xb") as f:
                    f.write(data)
            print(name, len(rows), flush=True)
            index[name] = rows
    if old is not None:
        need(index == old, "Expected full roster")
    report = out / "sources.json"
    if report.exists():
        need(json.loads(report.read_bytes()) == index, "Changed roster")
    else:
        with report.open("x", encoding="utf8", newline="\n") as f:
            f.write(json.dumps(index, indent=1, sort_keys=True) + "\n")
    print("Members", sum(map(len, index.values())), sha(report))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--collect",
        action="store_true",
        help="Initial inventory only. Do not use for a release replay.",
    )
    a = p.parse_args()
    run(a.out, a.collect)
