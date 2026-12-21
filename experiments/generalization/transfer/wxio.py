"""Immutable inputs, fixed keys and byte-stable reports. Python 3.11."""

import csv
import hashlib
import io
import json
import zipfile
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
DAY = timedelta(days=1)
ISO = date.fromisoformat
LOCK = json.loads((HERE / "lock.json").read_bytes())
LIMIT = LOCK["cutoff"]
PANELS = {
    "N96": ("1996-01-01", "2012-12-31"),
    "B01": ("2001-06-01", "2012-12-31"),
    "B13": ("2013-01-01", "2026-09-30"),
    "N15": ("2015-01-01", "2022-12-29"),
    "N24": ("2024-01-01", "2026-09-30"),
}
PAIRS = {
    "direction": ("x", "direction"),
    "capped": ("x", "capped"),
    "mid": ("x", "mid"),
    "raw": ("x", "raw"),
    "trend": ("x", "trend"),
    "vs_mid": ("mid", "direction"),
    "vs_trend": ("trend", "direction"),
}
CREDIT = (
    "SpaceWx-Bench, scientific use. Belgian fields from SIDC, RWC Belgium, Royal Observatory of Belgium, "
    "https://www.sidc.be/spaceweatherservices/managed/services/applications/archive/ and "
    "https://vo-tap.oma.be/tableinfo/sidc_f107_forecast.epn_core. See SOURCES.md for rights."
)


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def identity():
    for k, h in LOCK["sha256"].items():
        check(sha((HERE / k).read_bytes()) == h, k)
    check(LIMIT == "2026-12-13T15:09:54Z", "upper cutoff")


def days(a, b):
    for i in range((ISO(str(b)) - ISO(str(a))).days + 1):
        yield ISO(str(a)) + i * DAY


def encode(obj):
    return (
        json.dumps(obj, indent=2, sort_keys=True, ensure_ascii=False, allow_nan=False) + "\n"
    ).encode()


def dump(path, obj):
    with path.open("xb") as f:
        f.write(encode(obj))


def data_rows(blob):
    return list(csv.DictReader(io.StringIO(blob.decode("utf8"))))


def table(body):
    stream = io.StringIO()
    writer = None
    for row in body:
        if writer is None:
            writer = csv.DictWriter(stream, list(row), lineterminator="\n")
            writer.writeheader()
        check(set(row) == set(writer.fieldnames), "row shape")
        writer.writerow(row)
    check(writer is not None, "empty table")
    return stream.getvalue().encode("utf8")


def put(path, body):
    with path.open("xb") as stream:
        stream.write(table(body))


def archive(path, files):
    with zipfile.ZipFile(path, "x") as z:
        for k, v in sorted(files.items()):
            info = zipfile.ZipInfo(k, (2026, 12, 13, 0, 0, 0))
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, v, compress_type=zipfile.ZIP_DEFLATED, compresslevel=9)
    return {k: sha(v) for k, v in sorted(files.items())}


def load_bundle(path, expected=None):
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        check(len(set(names)) == len(names), "duplicate names")
        if expected is not None:
            check(set(names) == set(expected), "input keys")
        payload = {k: z.read(k) for k in names}
    if expected is not None:
        for k, b in payload.items():
            check(sha(b) == expected[k], "modified " + k)
    return payload


def index(folder):
    return {
        p.relative_to(folder).as_posix(): sha(p.read_bytes())
        for p in sorted(folder.rglob("*"))
        if p.is_file()
    }


def ratio(x, y):
    return f"{x / y:.8f}" if y else ""
