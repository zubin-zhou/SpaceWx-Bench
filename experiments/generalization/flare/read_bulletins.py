"""Recover D5 probabilities only from the frozen D4 messages. Never open observations."""

import argparse
import csv
from collections import Counter
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
KP = HERE.parent / "kp"
DESIGN = "00404dfb68de1a39dc222eb75d87e0c9bba989d046dcbff52e74b0ca289c024d"
WIRE = "87c1fbff7821cdf4df550fe78c561e5d369e95f5decf138157abe359d8851c1c"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MONTH = {v: k + 1 for k, v in enumerate(MONTHS)}
FIRST = datetime(2023, 1, 1)
END = datetime(2026, 10, 1)
CUTOFF = "2026-12-13T15:09:54Z"


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(f):
    return sha256(f.read_bytes()).hexdigest()


def utc(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def save_csv(path, fields, data):
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(fields)
        w.writerows(data)


def lock():
    need(digest(HERE / "protocol.md") == DESIGN, "Changed study design")
    for d, cfg in [(KP / "data", "panel.json"), (KP / "data-2026", "later.json")]:
        need(
            digest(d / "updates.csv") == json.loads((KP / cfg).read_bytes())["updates.csv"],
            "D4 issuance calendar",
        )
    need(digest(KP / "wire.csv") == WIRE, "D4 second source")


def cycles():
    for day in range((END - FIRST).days):
        u = FIRST + timedelta(days=day)
        for j in range(4):
            t = u - timedelta(hours=47.5 - 12 * j)
            yield utc(u), j, utc(t), 2 - j // 2


def inventory():
    # Only read schedule metadata, never use a Kp value in the D5 forecast.
    original = {}
    for d in ["data", "data-2026"]:
        for r in rows(KP / d / "updates.csv"):
            if not r["issued_utc"]:
                continue
            key = r["scheduled_utc"]
            v = (r["file"], r["issued_utc"], r["modified_utc"])
            if key in original:
                need(original[key] == v, "NCEI time conflict")
            original[key] = v
    wire = {}
    for r in rows(KP / "wire.csv"):
        if r["state"] != "chosen":
            continue
        key = r["scheduled_utc"]
        need(key not in wire, "IEM duplicate")
        wire[key] = (r["member"], r["issued_utc"], r["wmo_utc"])
    need(len(original) == 2178 and len(wire) == 2043, "D4 inventory")
    return {"ncei": original, "iem": wire}


def label(d):
    return f"{MONTHS[d.month - 1]} {d.day:02d}"


def parse(data, slot, issue):
    lines = [
        " ".join(x.split()) for x in data.decode("ascii").lstrip("\x01").splitlines() if x.strip()
    ]
    z = [s.split() for s in lines if s.startswith((":Issued:", "Issued:"))]
    need(len(z) == 1 and len(z[0]) == 6 and z[0][-1] == "UTC", "Unassigned issue")
    _, yr, month, day, hhmm, _ = z[0]
    dt = datetime(int(yr), MONTH[month], int(day), int(hhmm[:2]), int(hhmm[2:]))
    need(utc(dt) == issue, "D4 header disagreement")
    t = datetime.strptime(slot, "%Y-%m-%dT%H:%M:%SZ")
    labels = [t + timedelta(days=j) for j in range(3)]
    indices = [i for i, x in enumerate(lines) if x.startswith("Radio Blackout Forecast for ")]
    if len(indices) != 1 or indices[0] + 3 >= len(lines):
        return "section", None
    i = indices[0]
    if not lines[i].endswith(str(labels[2].year)) or lines[i + 1] != " ".join(map(label, labels)):
        return "date", None
    if not lines[i + 2].startswith("R1-R2 "):
        return "layout", None
    match = re.fullmatch(r"R3 or greater (\d{1,3})% (\d{1,3})% (\d{1,3})%", lines[i + 3])
    if not match or max(map(int, match.groups())) > 100:
        return "probability", None
    return "ok", tuple(map(int, match.groups()[1:]))


def extract(first, later, wire, output):
    lock()
    tables = inventory()
    sources = json.loads((KP / "sources.json").read_bytes())["files"]
    later_hash = json.loads((KP / "data-2026/updates.json").read_bytes())["files"]
    need(
        digest(KP / "data-2026/updates.json")
        == json.loads((KP / "later.json").read_bytes())["updates.json"],
        "Later inventory",
    )
    raw = {}
    for slot, (name, issued, stamp) in tables["ncei"].items():
        path = (first if name in sources else later) / name
        wanted = sources[name] if name in sources else later_hash[name]
        need(digest(path) == wanted, "Changed NCEI " + name)
        raw[(slot, "ncei")] = parse(path.read_bytes(), slot, issued)
    wanted = {r["sha256"]: r for r in rows(KP / "wire.csv") if r["state"] == "chosen"}
    need(len(wanted) == 2043, "Repeated IEM key")
    for name in json.loads((KP / "wire_sources.json").read_bytes()):
        with ZipFile(wire / name) as z:
            for member in z.infolist():
                need(0 < member.file_size < 100_000, "Message size")
                data = z.read(member)
                key = sha256(data).hexdigest()
                if key not in wanted:
                    continue
                item = wanted.pop(key)
                need(member.filename == item["member"], "IEM member name")
                slot = item["scheduled_utc"]
                raw[(slot, "iem")] = parse(data, slot, item["issued_utc"])
    need(not wanted, "Missing IEM message")
    status = Counter()
    data = []
    for u, j, t, k in cycles():
        for src, d in tables.items():
            msg, issue, extra = d.get(t, ("", "", ""))
            state, p = raw.get((t, src), ("absent", None))
            need(bool(issue) == (state != "absent"), "Missing raw copy")
            status[(src, state)] += 1
            data.append((t, u, j, src, msg, issue, extra, state, "" if p is None else p[k - 1]))
    need(len(data) == 10952, "Slot count")
    save_csv(
        output,
        [
            "scheduled_utc",
            "target_utc",
            "cycle",
            "archive",
            "message",
            "issued_utc",
            "archive_utc",
            "state",
            "r3_pct",
        ],
        data,
    )
    print("Forecast seal", digest(output), len(data), status)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["first", "later", "wire", "out"]:
        p.add_argument("--" + key, required=True, type=Path)
    a = p.parse_args()
    extract(a.first, a.later, a.wire, a.out)
