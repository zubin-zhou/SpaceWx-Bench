"""Rebuild the fixed WEKOUT archive. By default read local files only."""

import argparse
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from time import sleep
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
API = "https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py"
STOP = datetime(2026, 10, 1)
LOCK = {
    "protocol.md": "706c56b7b5d31fa5cb54d79e041fd06f4d718ef94c56c8a7e3a7b1b3ad593e0d",
    "curation.md": "791107247a2cd290d113616219a0f33bb58b8537c3d29e78de48fefa1c0d6b89",
    "sources.json": "985e7c99ae3f6ced38aad04deb1b948a6aba56c3e21c41ec5337d3b213fb0b8c",
}
MONTH = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
SEC = "%Y-%m-%dT%H:%M:%SZ"


def need(test, msg):
    if not test:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def validate(lock):
    for key, h in lock.items():
        need(digest(HERE / key) == h, "Different version of " + key)


def fetch(lo, hi):
    import requests

    params = dict(limit=9999, pil="WEKOUT", fmt="zip", sdate=lo + "T00:00Z", edate=hi + "T23:59Z")
    for i in range(3):
        try:
            sleep(1 + i * 2)
            r = requests.get(API, params=params, timeout=(15, 60))
            r.raise_for_status()
            need(r.content.startswith(b"PK") and len(r.content) < 8_000_000, "Unexpected response")
            return r.content
        except requests.RequestException:
            if i == 2:
                raise


def check_zip(archive, expected):
    from io import BytesIO

    with ZipFile(BytesIO(archive)) as z:
        need(
            len(z.infolist()) == len(expected) < 9999
            and all(f.file_size < 50000 for f in z.infolist()),
            "ZIP size",
        )
        actual = [[f.filename, sha256(z.read(f)).hexdigest()] for f in z.infolist()]
        need(sorted(actual) == expected, "Different WEKOUT versions")


def messages(root, download=False):
    validate(LOCK)
    known = json.loads((HERE / "sources.json").read_bytes())
    seen = set()
    for year in range(2022, 2027):
        a = max(f"{year}-01-01", "2022-12-01")
        b = min(f"{year}-12-31", "2026-09-29")
        key = f"{a}-{b}.zip"
        path = root / key
        if download and not path.exists():
            root.mkdir(exist_ok=True, parents=True)
            data = fetch(a, b)
            check_zip(data, known[key])
            with path.open("xb") as fp:
                fp.write(data)
        check_zip(path.read_bytes(), known[key])
        with ZipFile(path) as z:
            for name, h in known[key]:
                need(name not in seen and re.fullmatch(r"WEKOUT_\d{12}\.txt", name), name)
                seen.add(name)
                sent = datetime.strptime(name[7:19], "%Y%m%d%H%M")
                need(a <= sent.date().isoformat() <= b, name)
                yield name, h, sent, z.read(name).decode("ascii")


def day(y, m, d):
    return datetime(int(y), 1 + MONTH.index(m), int(d))


def decode(name, h, sent, text):
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    header = next(s for s in lines if s.startswith("FXXX"))
    need(header.split() == ["FXXX05", "KWNP", sent.strftime("%d%H%M")] and "WEKOUT" in lines, name)
    (printed,) = [s.split() for s in lines if s.startswith(":Issued:")]
    need(len(printed) == 6 and printed[5] == "UTC" and len(printed[4]) == 4, name)
    issued = day(*printed[1:4]).replace(hour=int(printed[4][:2]), minute=int(printed[4][2:]))
    (first,) = [
        datetime.fromisoformat(s.split()[-1]) for s in lines if s.startswith("#") and "Issued " in s
    ]
    need(first.weekday() == 0 and first <= issued < STOP and first <= sent < STOP, name)
    need(any("Kp Index" in s for s in lines) and any("Largest" in s for s in lines), name)
    dates = [s.split() for s in lines if re.match(r"\d{4}\s", s)]
    need(len(dates) == 27, name)
    for ix, cells in enumerate(dates):
        need(len(cells) == 6 and all(i.isdigit() for i in cells[3:]), name)
        target = day(*cells[:3])
        peak = int(cells[5])
        # Flux and Ap are not inputs. Do not filter on the unused flux anomaly (2026-09-01).
        need(target == first + timedelta(days=ix) and 0 <= peak <= 9, name)
        if target < STOP:
            yield dict(
                file=name,
                sha256=h,
                week=first.date().isoformat(),
                issued_utc=issued.strftime(SEC),
                wmo_utc=sent.strftime(SEC),
                target_date=target.date().isoformat(),
                largest_kp=peak,
            )


def write_csv(path, records):
    need(records, "Empty " + path.name)
    with path.open("x", encoding="utf8", newline="") as f:
        out = csv.DictWriter(f, fieldnames=list(records[0]), lineterminator="\n")
        out.writeheader()
        out.writerows(records)


def build(root, out, download=False):
    rows = [r for msg in messages(root, download) for r in decode(*msg)]
    print(
        "Transmissions",
        len({r["file"] for r in rows}),
        "table weeks",
        len({r["week"] for r in rows}),
    )
    write_csv(out, rows)
    print(len(rows), digest(out))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("output", type=Path)
    p.add_argument("--download", action="store_true")
    a = p.parse_args()
    build(a.cache, a.output, a.download)
