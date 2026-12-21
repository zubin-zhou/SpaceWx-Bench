"""Independently compare the issued tables with the dated WEKOUT message bodies."""

import argparse
import csv
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

BASE = Path(__file__).resolve().parent
MONTHS = dict(
    zip("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(), range(1, 13), strict=True)
)


def check(value, context):
    if not value:
        raise ValueError(context)


def stamp(t):
    return t.isoformat(timespec="seconds") + "Z"


def compare(root, file, out):
    inventory = json.loads((BASE / "sources.json").read_bytes())
    years = {m for m in inventory}
    check(len(years) == 5, "Periods")
    values = {}
    editions = {}
    raw = 0
    unusual = []
    delayed = []
    same_print = []
    for period, manifest in inventory.items():
        with ZipFile(root / period) as z:
            expected = dict(manifest)
            check(
                len(z.namelist()) == len(expected) == len(manifest)
                and set(z.namelist()) == set(expected),
                period,
            )
            for name in sorted(z.namelist()):
                body = z.read(name)
                tag = sha256(body).hexdigest()
                lines = body.decode("ascii").replace("\r", "").strip()
                (hdr,) = re.findall(r"^FXXX05\s+KWNP\s+(\d{6})\s*\nWEKOUT\s*\n", lines, re.M)
                check(
                    tag == expected[name] and hdr == name[13:19] and name.startswith("WEKOUT_"),
                    name,
                )
                wire = datetime.fromisoformat(name[7:15] + "T" + name[15:19])
                y, m, d, h, u = re.findall(
                    r":Issued:\s*(\d{4})\s+(\w{3})\s+(\d+)\s+(\d{2})(\d{2}) UTC", lines
                )[0]
                printed = datetime(int(y), MONTHS[m], int(d), int(h), int(u))
                first = date.fromisoformat(
                    re.findall(r"#\s+Issued\s+(\d{4}-\d{2}-\d{2})", lines)[0]
                )
                check(
                    first.isoweekday() == 1 and first <= wire.date() and first <= printed.date(),
                    name,
                )
                if wire.date() != first:
                    delayed.append(name)
                rows = re.findall(
                    r"^(\d{4}) +([A-Za-z]+) +(\d+) +(\d+) +(\d+) +(\d+) *$", lines, re.M
                )
                check(len(rows) == 27, name)
                track = []
                for j, (y, m, d, s, a, q) in enumerate(rows):
                    target = date(int(y), MONTHS[m], int(d))
                    check(target.toordinal() - first.toordinal() == j and 0 <= int(q) <= 9, name)
                    if int(s) > 1000:
                        unusual.append([name, str(target), int(s)])
                    track.append(q)
                    raw += 1
                    if target >= date(2026, 10, 1):
                        continue
                    key = name, str(target)
                    check(key not in values, "Row identity")
                    values[key] = [tag, str(first), stamp(printed), stamp(wire), q]
                if printed in editions:
                    check(editions[printed] == (first, track), "Contradictory reprint")
                    same_print.append(name)
                editions[printed] = first, track
    check(raw == 5535 and len(values) == 5481 and len(editions) == 203, "Bounds")
    check(len(unusual) == 1 and unusual[0][1:] == ["2026-09-01", 1151], "Unused field check")
    n = len(values)
    with file.open(encoding="utf8", newline="") as handle:
        for r in csv.DictReader(handle, strict=True):
            key = r["file"], r["target_date"]
            check(
                values.pop(key)
                == [r[k] for k in ("sha256", "week", "issued_utc", "wmo_utc", "largest_kp")],
                key,
            )
    check(
        not values and max(editions) + timedelta(days=1) < datetime(2026, 10, 1),
        "Unmatched records",
    )
    result = {
        "status": "passed",
        "messages": raw // 27,
        "rows": n,
        "outside": raw - n,
        "nonmonday_or_late": sorted(delayed),
        "same_print": sorted(same_print),
        "unused_flux": unusual,
        "sha256": sha256(file.read_bytes()).hexdigest(),
    }
    with out.open("x", encoding="utf8", newline="") as h:
        json.dump(result, h, sort_keys=True, indent=2)
        h.write("\n")
    print(result)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("csv", type=Path)
    p.add_argument("report", type=Path)
    a = p.parse_args()
    compare(a.cache, a.csv, a.report)
