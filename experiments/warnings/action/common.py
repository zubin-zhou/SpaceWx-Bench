"""Deterministic I/O and common identifiers. No network or caller files are executed."""

import csv
import hashlib
import io
import json
import zipfile
from datetime import timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCK = json.loads((ROOT / "lock.json").read_bytes())
CUT = LOCK["cutoff"]
DAY = timedelta(days=1)
HOURS = (21, 45, 69)
SETS = ("recent", "printed", "earlier")
SPAN = {
    "recent": (2023, 2024, "2026-09-30"),
    "printed": (2023, 2024, "2026-09-30"),
    "earlier": (2013, 2015, "2022-12-29"),
}


def need(q, msg):
    if not q:
        raise ValueError(msg)


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    return sha(path.read_bytes())


def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(value, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf8", newline="") as f:
        n = 0
        for n, r in enumerate(rows, 1):
            if n == 1:
                keys = list(r)
                out = csv.DictWriter(f, keys, lineterminator="\n")
                out.writeheader()
            need(list(r) == keys, "Inconsistent columns " + path.name)
            out.writerow(r)
        need(n, "Empty " + path.name)
        return n


def original(data, stem):
    with zipfile.ZipFile(data / "inputs.zip") as z:
        text = z.read(stem + ".csv").decode("utf8")
    return csv.DictReader(io.StringIO(text), strict=True)


def money(n, d=1, p=9):
    return f"{n / d:.{p}f}"


def between(start, end):
    for i in range((end - start).days + 1):
        yield start + i * DAY


def season(stamp):
    return "2023-25" if stamp[:4] < "2026" else "2026"


def deadline(y):
    return f"{y - 1}-12-05T00:00:00Z"


def audit_inputs(data):
    need(digest(ROOT / "DESIGN.md") == LOCK["design"], "Design changed")
    for name, d in LOCK["inputs"].items():
        need(digest(data / name) == d, name)
    need(
        digest(data / "earlier.csv")
        == "f34d321cbcbbf9ae9db56ca6d2a959b15298041db95b13ea339f7eb97a2ebf9b",
        "Earlier section IV",
    )
