"""Freeze historical DAYTDF transmissions before loading any verification archive."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import sys
import csv
import json
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
KP = HERE.parent / "kp"
FLARE = HERE.parent / "flare"
sys.path[:0] = [str(KP), str(FLARE)]
from build import iso, digest, slot, require, MONTHS, day_label
from read_bulletins import parse as radio
from wire_fetch import get, roster

DESIGN = "a4a43240fd529d9adf0474be7ff154139279c9df6c502f88424765122787cab9"
SELECTION = "fb54b864b1262149db9eab4002f5f623197fe0a9714c2834bede7817c11fad0c"
LIST = "d7e7ab09fb8eb830fc12d814981152237fb57b7c89fc6c2832d4f34b4613e1b2"
LATER = "14c1492a069552ef390d8e96d9b5e6577e93c040fc180a860c4ec2d5dbdac907"
COLUMNS = [f"day{k}_h{j:02d}" for k in (1, 2) for j in range(0, 24, 3)]
HEAD = ["member", "sha256", "wmo_utc", "issued_utc", "scheduled_utc", "state"]
FORECAST = COLUMNS + ["radio", "r3_day1", "r3_day2"]
DATES = tuple(
    ("2012-12-30" if y == 2013 else f"{y}-01-01", f"{y}-12-29" if y == 2022 else f"{y}-12-31")
    for y in range(2013, 2023)
)


def read_item(name, data):
    require(re.fullmatch(r"DAYTDF_\d{12}\.txt", name), "Message name")
    wmo = slot(name[7:19])
    lines = [
        " ".join(x.split()) for x in data.decode("ascii").lstrip("\x01").splitlines() if x.strip()
    ]
    require(
        lines[1:4]
        == ["FXXX10 KWNP " + wmo.strftime("%d%H%M"), "DAYTDF", ":Product: 3-Day Forecast"],
        "Product heading",
    )
    parts = lines[4].split()
    require(
        len(parts) == 6
        and parts[0] == ":Issued:"
        and re.fullmatch(r"\d{4}", parts[4])
        and parts[5] == "UTC",
        "Issued header",
    )
    t = datetime(
        int(parts[1]),
        MONTHS.index(parts[2]) + 1,
        int(parts[3]),
        int(parts[4][:2]),
        int(parts[4][2:]),
        tzinfo=wmo.tzinfo,
    )
    require(t.date() == wmo.date() and wmo >= t - timedelta(minutes=1), "Unseen clock pattern")
    r = dict(member=name, sha256=sha256(data).hexdigest(), wmo_utc=iso(wmo), issued_utc=iso(t))
    possible = [t.replace(hour=h, minute=30) for h in (0, 12)]
    matches = [p for p in possible if abs(p - t) < timedelta(hours=6)]
    if len(matches) != 1:
        return dict(**r, state="clock")
    r["scheduled_utc"] = iso(matches[0])
    days = [t + timedelta(days=d) for d in (0, 1, 2)]
    idx = [i for i, v in enumerate(lines) if v.startswith("NOAA Kp index breakdown ")]
    require(len(idx) == 1, "Kp heading")
    start = idx[0]
    if not lines[start].endswith(str(days[-1].year)) or lines[start + 1] != " ".join(
        day_label(d) for d in days
    ):
        return dict(**r, state="kp_date")
    for b in range(8):
        line = lines[start + 2 + b]
        require(
            re.fullmatch(rf"{3 * b:02d}-{(3 * b + 3) % 24:02d}UT( [0-9]( \(G[1-5]\))?){{3}}", line),
            "Old Kp row",
        )
        cells = re.sub(r" \(G[1-5]\)", "", line).split()
        for j in (1, 2):
            r[f"day{j}_h{3 * b:02d}"] = 3 * int(cells[j + 1])
    if name == "DAYTDF_201709051802.txt":
        require(
            "::::::::::CORRECTION::::::::::" in lines and "Issued: 2017 Sep 05 1230 UTC" in lines,
            "Correction format",
        )
        data = data.replace(b"Issued: 2017 Sep 05 1230 UTC", b"Earlier issue")
    r["radio"], p = radio(data, r["scheduled_utc"], r["issued_utc"])
    if p is not None:
        r["r3_day1"], r["r3_day2"] = p
    return r


def choose(rows):
    groups = defaultdict(list)
    for item in rows:
        if "state" not in item:
            groups[item["scheduled_utc"]].append(item)

    def fields(rec):
        return tuple(rec.get(k) for k in ["issued_utc"] + FORECAST)

    for group in groups.values():
        group.sort(key=lambda v: (v["wmo_utc"], v["sha256"]))
        first = group[0]
        bad = any(
            fields(rec) != fields(first) for rec in group if rec["wmo_utc"] == first["wmo_utc"]
        )
        for j, rec in enumerate(group):
            if bad:
                rec["state"] = "conflict"
            elif j == 0:
                rec["state"] = "chosen"
            else:
                rec["state"] = "repeat" if fields(rec) == fields(first) else "revision"
            if not bad:
                require(rec["issued_utc"] >= first["issued_utc"], "Check timestamp ordering")


def build(source, dest, fetch):
    require(
        digest(HERE / "design.md") == DESIGN and digest(HERE / "curation.md") == SELECTION,
        "Design change",
    )
    require(
        digest(HERE / "messages.json") == LIST and digest(KP / "wire_sources.json") == LATER,
        "Inventory change",
    )
    lock = json.loads((HERE / "messages.json").read_bytes())
    other = json.loads((KP / "wire_sources.json").read_bytes())
    require(
        min(name[7:19] for group in other.values() for name, _ in group) > "202212312359",
        "Recheck seam",
    )
    require(sorted(lock) == [a + "-" + b + ".zip" for a, b in DATES], "Wrong years")
    source.mkdir(parents=True, exist_ok=True)
    rows = []
    for a, b in DATES:
        name = a + "-" + b + ".zip"
        path = source / name
        if fetch and not path.exists():
            import requests
            import io

            with requests.Session() as session:
                raw = get(session, a, b)
            with ZipFile(io.BytesIO(raw)) as z:
                require(roster(z) == lock[name], "The IEM response has changed")
            with path.open("xb") as f:
                f.write(raw)
        with ZipFile(path) as z:
            require(roster(z) == lock[name], "Source mismatch " + name)
            for item in z.infolist():
                r = read_item(item.filename, z.read(item))
                require(a <= r["wmo_utc"][:10] <= b, "Unscheduled issue")
                rows.append(r)
    choose(rows)
    rows.sort(key=lambda v: (v["wmo_utc"], v["sha256"]))
    require(len(rows) == 4371, "Message count")
    with dest.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=HEAD + FORECAST, lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    print(
        "Transmission ledger",
        digest(dest),
        len(rows),
        Counter((r["state"], r.get("radio")) for r in rows),
    )
    print("Reversed timestamps", sum(r["wmo_utc"] < r["issued_utc"] for r in rows))
    print("Selected", Counter(r["scheduled_utc"][:4] for r in rows if r["state"] == "chosen"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("dest", type=Path)
    p.add_argument("--fetch", action="store_true")
    a = p.parse_args()
    build(a.source, a.dest, a.fetch)
