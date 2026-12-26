"""Portable input/output for the record study. All times are UTC unless noted."""

import csv
import io
import json
from datetime import date, datetime, timedelta
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile, ZipInfo, ZIP_BZIP2

HERE = Path(__file__).resolve().parent
DAY = timedelta(days=1)
ISO = date.fromisoformat
PANELS = ("N96", "B01", "B13", "N15", "N24")
FULL = tuple(range(2, 14))
SPARSE = (2, 7, 13)
YEARS = (2022, 2023, 2024, 2025)
RATES = (0, 1, 5, 10, 25, 100)
GATES = (0, 2, 4, 7, 10, 13, 50)
START = date(2021, 4, 27)
FIRST = date(2022, 1, 1)
STOP = date(2026, 1, 1)
GB = ("NDFD", "INDO")
REF = "6652b8506d8d8b3d1757cea05bc77ce678426d98153565aec673afd5911d6230"
CREDIT = "CREDIT.txt"


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def sha(b):
    return sha256(b).hexdigest()


def load(f):
    return json.loads(f.read_bytes())


def canonical(data):
    return (
        json.dumps(data, sort_keys=True, ensure_ascii=False, indent=2, allow_nan=False)
        + "\n"
    ).encode()


def check_lock():
    check(sha((HERE / "lock.json").read_bytes()) == REF, "study design")
    meta = load(HERE / "lock.json")
    for f, h in meta["files"].items():
        check(sha((HERE / f).read_bytes()) == h, "design component " + f)
    for f, h in meta["solar"].items():
        check(sha((HERE / "solar" / f).read_bytes()) == h, "parent component " + f)


def save(p, b):
    with p.open("xb") as file:
        file.write(b)
    return sha(b)


def table(data):
    it = iter(data)
    first = next(it)
    keys = list(first)
    s = io.StringIO(newline="")
    w = csv.writer(s, lineterminator="\n")
    w.writerow(keys)
    w.writerow(first.values())
    for row in it:
        check(list(row) == keys, "table fields")
        w.writerow(row.values())
    return s.getvalue().encode()


def parse(b):
    return csv.DictReader(io.StringIO(b.decode(), newline=""))


def write(path, rows):
    return save(path, table(rows))


def pack(path, parts):
    with ZipFile(path, "x") as z:
        for k, b in sorted(parts.items()):
            z.writestr(ZipInfo(k), b, compress_type=ZIP_BZIP2)
    return {k: sha(b) for k, b in parts.items()}


def unpack(path, index, members=None):
    wanted = sorted(index if members is None else members)
    with ZipFile(path) as z:
        check(sorted(z.namelist()) == sorted(index), "package identity")
        data = {}
        for k in wanted:
            b = z.read(k)
            check(sha(b) == index[k], k + " identity")
            data[k] = b
        return data


def source_data(members):
    check_lock()
    return unpack(HERE / "inputs.zip", load(HERE / "inputs.json"), members)


def days(a, b):
    return (a + i * DAY for i in range((b - a).days))


def stamp(t):
    return t.isoformat(timespec="seconds") + "Z"


def clock(t):
    u = datetime.strptime(t, "%Y-%m-%dT%H:%M:%SZ")
    check(stamp(u) == t, "UTC timestamp")
    return u


def rounded(num, den=1):
    return "" if not den else format(int(num) / int(den), ".8f")


def credit(root):
    save(root / CREDIT, (HERE / CREDIT).read_bytes())


def manifest(root):
    return {
        f.relative_to(root).as_posix(): sha(f.read_bytes())
        for f in sorted(root.rglob("*"))
        if f.is_file()
    }
