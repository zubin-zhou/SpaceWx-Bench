"""Retrieve the public historical inputs to a user's private reconstruction area.

The NOAA RSGA archive is the dataset accompanying Camporeale and Berger (2025).
Only selected NOAA reports are retained. Never execute any archive member.
"""

import argparse
from datetime import date
from hashlib import sha256, md5
import io
import json
from pathlib import Path
import re
from time import sleep
from zipfile import ZipFile, ZIP_DEFLATED
import requests
from fetch import HERE, MAIL, need, digest

ZENODO = "https://zenodo.org/api/records/16620803/files/data.zip/content"
WDC = "https://datapub.gfz.de/download/10.5880.Kp.0001/Kp_definitive/"
FIRST = date(2009, 12, 31)
LAST = date(2022, 12, 30)
ZENODO_SIZE = 54538100
ZENODO_MD5 = "7c119557dd25620405edd62ceb83e640"


def reports(z):
    records = {}
    for member in z.infolist():
        path = Path(member.filename)
        match = re.fullmatch(r"([0-9]{8})RSGA\.txt", path.name)
        if not match or not path.parent.name.endswith("_RSGA"):
            continue
        t = match[1]
        day = date(int(t[:4]), int(t[4:6]), int(t[6:]))
        if FIRST <= day <= LAST:
            need(
                path.name not in records and 0 < member.file_size < 100000,
                "Duplicate or oversized report",
            )
            records[path.name] = z.read(member)
    return records


def fingerprint(records):
    h = sha256()
    for k in sorted(records):
        h.update((k + " " + digest(records[k]) + "\n").encode())
    return h.hexdigest()


def get(session, url, size, spec=None):
    response = None
    for attempt in range(4):
        sleep((0.3, 3, 7, 20)[attempt])
        try:
            headers = {} if spec is None else {"Range": f"bytes={spec[0]}-{spec[1]}"}
            with session.get(url, headers=headers, timeout=(15, 90), stream=True) as r:
                r.raise_for_status()
                if spec is not None:
                    need(
                        r.status_code == 206
                        and r.headers.get("Content-Range")
                        == f"bytes {spec[0]}-{spec[1]}/{ZENODO_SIZE}",
                        "Wrong archive range",
                    )
                body = bytearray()
                for chunk in r.iter_content(65536):
                    body.extend(chunk)
                    need(len(body) <= size, "Oversized response")
                return bytes(body)
        except requests.RequestException as err:
            response = err
    raise RuntimeError("Failed to acquire " + url) from response


def archive(session, spec):
    try:
        raw = get(session, ZENODO, ZENODO_SIZE)
        need(len(raw) == ZENODO_SIZE and md5(raw).hexdigest() == ZENODO_MD5, "Dataset identity")
        with ZipFile(io.BytesIO(raw)) as z:
            values = reports(z)
    except (ValueError, RuntimeError):
        # Web caches can refuse full-file downloads. Verify the published contiguous
        # report ranges and central directory separately, then every selected file.
        data = bytearray(ZENODO_SIZE)
        for a, b, h in spec["ranges"]:
            data[a : b + 1] = q = get(session, ZENODO, b - a + 1, (a, b))
            need(len(q) == b - a + 1 and digest(q) == h, "Wrong range")
        with ZipFile(io.BytesIO(data)) as z:
            values = reports(z)
    need(fingerprint(values) == spec["reports"], "NOAA report identities")
    return values


def retained(name, data):
    if name != "Kp_def2026.wdc":
        return data
    # Ignore all appends. The original byte identity covers the 273 WDC rows.
    lines = [
        s
        for s in data.splitlines()
        if s and not s.startswith(b"#") and int(s[:2]) == 26 and int(s[2:4]) <= 9
    ]
    need(len(lines) == 273, "Incomplete WDC 2026")
    return b"\n".join(lines) + b"\n"


def specifications():
    return json.loads((HERE / "history.json").read_bytes())


def run(out):
    spec = specifications()
    out.mkdir(exist_ok=True, parents=True)
    with requests.Session() as session:
        session.headers["User-Agent"] = "SpaceWx-Bench/1 historical index reconstruction"
        path = out / "rsga.zip"
        if not path.exists():
            items = archive(session, spec)
            with ZipFile(path, "x", compression=ZIP_DEFLATED) as f:
                for name, data in sorted(items.items()):
                    f.writestr(name[:4] + "_RSGA/" + name, data)
        with ZipFile(path) as z:
            need(fingerprint(reports(z)) == spec["reports"], "Reports")
        for category, base in [("mail", MAIL), ("indices", WDC)]:
            for name, h in spec[category].items():
                p = out / name
                if not p.exists():
                    raw = get(session, base + name, 400000)
                    data = retained(name, raw)
                    need(digest(data) == h, "Source changed " + name)
                    p.write_bytes(data)
                need(digest(retained(name, p.read_bytes())) == h, "Input " + name)
    print("Verified historical reports and WDC identities")


if __name__ == "__main__":
    r = argparse.ArgumentParser(description=__doc__)
    r.add_argument("out", type=Path)
    run(r.parse_args().out)
