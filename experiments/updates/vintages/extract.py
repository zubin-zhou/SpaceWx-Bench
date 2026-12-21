"""Parse both NOAA sections in every retained bulletin, including later IEM messages.

Use only forecast objects. No observation or scoring data are read.
Source roots are the NCEI 2023-25, 2026 and IEM archive directories.
"""

import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
KP = HERE.parent / "kp"
DESIGN = "665b40db66c43761a719f3ed7374c4c806bbf098b4b2844c20bbf27f71686676"
STOP = "2026-12-13T15:09:54Z"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
START = datetime(2023, 1, 1)
END = datetime(2026, 10, 1)
TICK = timedelta(hours=12)
META = "archive member sha256 scheduled_utc issued_utc stamp_utc evidence status".split()
COLUMNS = [
    f"d{d}_{name}" for d in [1, 2] for name in [f"kp{h:02d}" for h in range(0, 24, 3)] + ["r3"]
]
LOCKS = {
    "sources.json": "62961c7dfb263692b21e898b04af93b68352df56c0990933e5c1cfbf9e9aebb0",
    "data-2026/updates.json": "7fd4d1d9b085cdaedbbf9b2e012a62a5381431a81002dd0298b0cf6afeda5d49",
    "wire_sources.json": "14c1492a069552ef390d8e96d9b5e6577e93c040fc180a860c4ec2d5dbdac907",
    "wire.csv": "87c1fbff7821cdf4df550fe78c561e5d369e95f5decf138157abe359d8851c1c",
}


def need(q, why):
    if not q:
        raise ValueError(why)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def utc(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def read(path):
    with path.open("r", encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def dump(path, obj):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def bulletin(data, scheduled, desired=None):
    text = " ".join(data.decode("ascii").split())
    issued = re.findall(
        r":?Issued:\s+(\d{4})\s+([A-Z][a-z]{2})\s+(\d{1,2})\s+(\d{2})(\d{2}) UTC", text
    )
    need(len(issued) == 1, "Printed time")
    year, m, d, h, minute = issued[0]
    issue = datetime(int(year), MONTHS.index(m) + 1, int(d), int(h), int(minute))
    if desired:
        need(utc(issue) == desired, "Wire date")
    if scheduled is None:
        return utc(issue), []
    need(
        scheduled - timedelta(hours=1) <= issue < scheduled + 2 * TICK
        or desired
        and abs(scheduled - issue) < TICK / 2,
        "Wrong date",
    )
    days = [scheduled.replace(hour=0, minute=0) + timedelta(days=i) for i in range(3)]
    key = " ".join(MONTHS[y.month - 1] + f" {y.day:02d}" for y in days)
    lines = [" ".join(s.split()) for s in data.decode("ascii").splitlines() if s.strip()]

    def section(prefix):
        ids = [i for i, s in enumerate(lines) if s.startswith(prefix)]
        need(len(ids) == 1, "Section " + prefix)
        pos = ids[0]
        need(lines[pos].endswith(str(days[-1].year)) and lines[pos + 1] == key, "Column dates")
        return lines[pos + 2 :]

    kp = section("NOAA Kp index breakdown")
    radio = section("Radio Blackout Forecast for")
    need(radio[0].startswith("R1-R2 "), "Distinct probabilities")
    p = re.fullmatch(r"R3 or greater \d{1,3}% (\d{1,3})% (\d{1,3})%", radio[1])
    need(p is not None, "Missing probability")
    values = [[], []]
    for j, row in enumerate(kp[:8]):
        parts = re.sub(r"\s*\(G[1-5]\)", "", row).split()
        need(parts[0] == f"{3 * j:02d}-{(3 * j + 3) % 24:02d}UT" and len(parts) == 4, "Bin layout")
        for column, raw in zip(values, parts[2:]):
            x = Decimal(raw)
            third = round(x * 3)
            need(0 <= x <= 9 and abs(x * 3 - third) <= Decimal("0.03"), "Kp precision")
            column.append(third)
    for u, v in enumerate(values):
        v.append(int(p.group(u + 1)))
        need(len(v) == 9 and 0 <= v[-1] <= 100, "Task domain")
        if not START <= days[u + 1] < END:
            v[:] = [""] * 9
    return utc(issue), values[0] + values[1]


def reconstruct(first, later, wire, out):
    need(digest(HERE / "protocol.md") == DESIGN, "Experiment design")
    for k, h in LOCKS.items():
        need(digest(KP / k) == h, "Archive inventory")
    messages = {}
    for era, root in zip(["sources.json", "data-2026/updates.json"], [first, later]):
        inv = json.loads((KP / era).read_bytes())
        for member, h in inv["files"].items():
            if not member.endswith("three_day_forecast.txt") or not h:
                continue
            adjusted = member[:12].replace("202301061203", "202301061230")
            slot = datetime.strptime(adjusted, "%Y%m%d%H%M")
            need(slot.minute == 30 and slot.hour in (0, 12), "Nominal slot")
            data = (root / member).read_bytes()
            need(sha256(data).hexdigest() == h, "NCEI version")
            stamp = utc(parsedate_to_datetime(inv["modified"][member]).astimezone(timezone.utc))
            issue, values = bulletin(data, slot)
            row = ["ncei", member, h, utc(slot), issue, stamp, "modified", "retained"] + values
            need(messages.setdefault(("ncei", member), row) == row, "Conflicting boundary copy")
    need(len(messages) == 2178, "NCEI roster")
    registry = {(r["member"], r["sha256"]): r for r in read(KP / "wire.csv")}
    wanted = json.loads((KP / "wire_sources.json").read_bytes())
    for name, inventory in wanted.items():
        seen = []
        with ZipFile(wire / name) as z:
            for f in z.infolist():
                need(0 < f.file_size < 100000, "Unexpected message size")
                data = z.read(f)
                key = f.filename, sha256(data).hexdigest()
                seen.append(key)
                r = registry.pop(key)
                at = r["scheduled_utc"]
                t = datetime.fromisoformat(at[:-1]) if at else None
                issue, values = bulletin(data, t, r["issued_utc"])
                stamp = utc(datetime.strptime(f.filename[7:19], "%Y%m%d%H%M"))
                need(stamp == r["wmo_utc"] and stamp >= issue, "Heading time")
                if t:
                    for j, x in enumerate(values):
                        if x != "" and j % 9 != 8:
                            col = f"day{1 + j // 9}_h{3 * (j % 9):02}"
                            need(x == int(r[col]), "Kp reparse")
                else:
                    values = [""] * 18
                row = ["iem", *key, at, issue, stamp, "wmo", r["state"]] + values
                identity = ("iem", *key)
                need(identity not in messages, "Repeated wire object")
                messages[identity] = row
        need(sorted(seen) == sorted(tuple(q) for q in inventory), "Container members")
    need(not registry and len(messages) == 4243, "Wire completeness")
    data = sorted(messages.values(), key=lambda r: (r[0], r[5], r[2]))
    need(all(r[4] <= STOP and r[5] <= STOP for r in data), "Archive cutoff")
    out.mkdir(parents=True, exist_ok=False)
    table = out / "messages.csv"
    with table.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(META + COLUMNS)
        w.writerows(data)
    obj = dict(
        design=DESIGN,
        cutoff=STOP,
        hashes=LOCKS,
        messages=digest(table),
        states=Counter(x[7] for x in data),
        cells=sum(int(x != "") for r in data for x in r[8:]),
    )
    dump(out / "seal.json", obj)
    print(obj["messages"], len(data), obj["states"], obj["cells"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["first", "later", "wire", "out"]:
        p.add_argument(k, type=Path)
    a = p.parse_args()
    reconstruct(a.first, a.later, a.wire, a.out)
