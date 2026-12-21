"""Read and rebuild the archived numerical inputs. No executable is read from a ZIP."""

import csv
import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

HERE = Path(__file__).resolve().parent
LOCK = "2b85ea516b6a9c6ea038ccd0d0f915c4407f2d379068aad7d172f0b162b626e1"
MANIFEST = "25d9ee6b8591b102ff44af0033eb78eb5f461a517f1c55518e51596f77655f6e"
DAY = timedelta(days=1)
HOURS = (21, 45, 69)
SCALE = 10**10
START = date(2024, 1, 1)
LAST = date(2026, 9, 30)
N = (LAST - START).days + 1


def need(ok, reason):
    if not ok:
        raise ValueError(reason)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def manifest():
    need(digest(HERE / "design.md") == LOCK, "Study design has changed")
    need(digest(HERE / "inputs.json") == MANIFEST, "Source list has changed")
    return json.loads((HERE / "inputs.json").read_bytes())


def pack(main, materials, out):
    roots = {"main": main, "full-materials": materials}
    with ZipFile(out, "x", ZIP_DEFLATED) as archive:
        for key, (rel, expected) in sorted(manifest().items()):
            branch, path = rel.split("/", 1)
            content = (roots[branch] / path).read_bytes()
            need(sha256(content).hexdigest() == expected, rel)
            meta = ZipInfo(key, (2026, 12, 15, 0, 0, 0))
            meta.create_system = 3
            meta.external_attr = 0o100644 << 16
            archive.writestr(meta, content, ZIP_DEFLATED, 9)


class Archive:
    """Allow reads only from a bounded, pinned list. No extraction."""

    def __init__(self, path):
        self.path = Path(path)
        self.spec = manifest()
        self.seen = set()
        with ZipFile(path) as z:
            need(sorted(z.namelist()) == sorted(self.spec), "Archive roster")
            need(all(0 < x.file_size < 8_000_000 for x in z.infolist()), "Unexpected size")

    def read(self, name):
        with ZipFile(self.path) as z:
            data = z.read(name)
        need(sha256(data).hexdigest() == self.spec[name][1], name)
        self.seen.add(name)
        return data

    def rows(self, name):
        return csv.DictReader(StringIO(self.read(name).decode("utf8"), newline=""))


def save(path, values):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(values, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def write(path, records):
    it = iter(records)
    first = next(it)
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(first), lineterminator="\n")
        w.writeheader()
        w.writerow(first)
        w.writerows(it)


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def units(s):
    v = Decimal(s) * SCALE
    need(int(v) == v, "Not an exact ten-place score")
    return int(v)


def decimal(v, scale=SCALE):
    return format(Decimal(int(v)) / int(scale), ".10f")


def dates(first=START):
    for i in range((LAST - first).days + 1):
        yield first + DAY * i


def parse(s):
    return datetime.fromisoformat(s)


def upper(s):
    need(s.endswith(":00Z"), ("Minute expected", s))
    return s[:-3] + "59Z"


def dsd(source):
    y = {}
    for r in source.rows("daily.csv"):
        t = date.fromisoformat(r["date"])
        if t.year < 2023:
            continue
        at = max(r["modified_utc"], r["issue_upper_utc"])
        need(
            r["primary"] == "1"
            and t not in y
            and int(r["flux"]) > 0
            and str(t) + "T20:00:00Z" < at == r["eligible_utc"] <= "2026-12-13T15:09:54Z",
            ("Verification", t),
        )
        y[t] = (at, int(r["flux"]))
    need(set(y) == set(dates(date(2023, 1, 1))), "Missing or additional verification dates")
    return y


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    for field in ("main", "materials", "output"):
        p.add_argument(field, type=Path)
    args = p.parse_args()
    pack(args.main, args.materials, args.output)
    print("Checked", len(Archive(args.output).spec), "inputs")
