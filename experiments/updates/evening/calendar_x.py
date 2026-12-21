"""Schedule every daily X1 target before reading any observation. All clocks use UTC."""

import csv
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from hashlib import sha256


ROOT = Path(__file__).resolve().parent
FORECASTS = {
    "revisions.md": "8ceb172f41f1450cf10bd290bddebd83c65a50b222114b0c6525be4860e67f5a",
    "design.md": "da9c476e89daf8606c207e015a8b393e5242d0b2534689309dc90e597a873ff7",
    "curation.md": "34c431260c9d47a19027ddf6dc6cfa25d9c786b66a26fbc90751d9711cc745b3",
    "editions.csv": "279c8dc9ff7973e3fe75430684e63800213e434dfa244d921b0924ba66590c23",
    "../decade/messages.csv": "3555bb93ddb04d840d466192898eb366a02f4a48c57e010aaea5fc8f465cf1d6",
    "../flare/forecasts.csv": "d82e63f5f3cd201e0731190274b8b92d7f07100f041a23fe2d950b8dcc4214ef",
}
LABELS = {
    "../decade/data/days.csv": "e2873044ca8e94342d302a15012e851389f69d16e7cc86c96d7047a704c5baf2",
    "../flare/data/days.csv": "1564140e678fccc09e3d3b0745525ac9525179cb1b3853c85d9602405f1c6478",
}
TIME = "%Y-%m-%dT%H:%M:%SZ"
DAY = timedelta(days=1)
HOUR = timedelta(hours=1)
FIRST = datetime(2013, 1, 1)
END = datetime(2026, 10, 1)
DATES = tuple(FIRST + i * DAY for i in range((END - FIRST).days))
PERIODS = {
    "2013-19": (2013, 2020),
    "2020-22": (2020, 2023),
    "2023-25": (2023, 2026),
    "2026": (2026, 2027),
}
LEADS = (72, 48, 24)
INDEX = {72: 0, 48: 3, 24: 6}
SLOTS = ("E3", "M2", "P2", "E2", "M1", "P1", "E1")
MINUTES = (-3000, -2850, -2130, -1560, -1410, -690, -120)
EVEN = (0, 3, 6)
TWICE = (1, 2, 4, 5)
ALL = tuple(range(7))
PRODUCTS = ("DAYDSF", "DAYPRE")


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def stamp(d):
    return d.strftime(TIME)


def parse(s):
    d = datetime.strptime(s, TIME)
    need(stamp(d) == s, "UTC seconds ending in Z required")
    return d


def csv_rows(name):
    with (ROOT / name).open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def write(file, records):
    with file.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(
            f, list(dict.fromkeys(k for row in records for k in row)), lineterminator="\n"
        )
        w.writeheader()
        for row in records:
            w.writerow(
                {k: format(v, ".12g") if isinstance(v, float) else v for k, v in row.items()}
            )


def verify(expected):
    for p, h in expected.items():
        need(digest(ROOT / p) == h, "Changed input " + p)


def period(d):
    return next(k for k, (a, b) in PERIODS.items() if a <= d.year < b)


def roster():
    for d in DATES:
        for h in LEADS:
            yield d, h, d + DAY - h * HOUR


def labels():
    verify(LABELS)
    y = {}
    for p in LABELS:
        for r in csv_rows(p):
            t = parse(r["target_utc"])
            need(t not in y, "Repeated day")
            y[t] = (int(r["flux"]), int(r.get("scale", r["flux"])), int(r["uncertain"]))
    need(
        tuple(y) == DATES and all(z in (0, 1) for row in y.values() for z in row),
        "Verification coverage",
    )
    return y


def chosen(field, latest=False):
    """Use only version clocks, before the outcome join. Preserve all simultaneous ties."""
    groups = defaultdict(list)
    for r in csv_rows("editions.csv"):
        if r["state_" + field] != "absent":
            groups[r["product"], r["nominal_utc"]].append(r)
    release = lambda r: max(r["issued_utc"], r["wmo_utc"])
    for (_, slot), g in sorted(groups.items()):
        due = slot[:10] + "T22:30:00Z"
        by = [r for r in g if release(r) <= due]
        clock = max(map(release, by)) if by and latest else min(map(release, g))
        ties = [r for r in g if release(r) == clock]
        if len({tuple(r[field + str(k)] for k in range(1, 4)) for r in ties}) != 1:
            continue
        choice = min(
            ties, key=lambda r: (r["wmo_utc"], r["issued_utc"], r["sha256"], int(r["occurrence"]))
        )
        if not latest:
            need(choice["state_" + field] == "first", "Wrong first copy")
        yield choice


def sources(latest=False):
    verify(FORECASTS)
    records = {}

    def take(d, k, p, release, wire, value, tag):
        key = (d, k, p)
        need(d in DATES and key not in records, "Repeated key")
        need(0 <= value <= 100 and k in ALL and p in (*PRODUCTS, "DAYTDF"), "Forecast")
        records[key] = (max(release, wire), value, tag, release, wire)

    for r in csv_rows("../decade/messages.csv"):
        if r["state"] != "chosen" or r["radio"] != "ok":
            continue
        slot = parse(r["scheduled_utc"])
        for j in (1, 2):
            d = slot.replace(hour=0, minute=0) + j * DAY
            if FIRST <= d < datetime(2023, 1, 1):
                k = (4 if j == 1 else 1) + int(slot.hour == 12)
                need(slot == d + timedelta(minutes=MINUTES[k]), "TDF clock")
                take(
                    d,
                    k,
                    "DAYTDF",
                    parse(r["issued_utc"]),
                    parse(r["wmo_utc"]),
                    int(r["r3_day" + str(j)]),
                    r["member"],
                )
    for r in csv_rows("../flare/forecasts.csv"):
        if r["archive"] == "iem" and r["state"] == "ok":
            d = parse(r["target_utc"])
            k = TWICE[int(r["cycle"])]
            need(parse(r["scheduled_utc"]) == d + timedelta(minutes=MINUTES[k]), "TDF issue stamp")
            take(
                d,
                k,
                "DAYTDF",
                parse(r["issued_utc"]),
                parse(r["archive_utc"]),
                int(r["r3_pct"]),
                r["message"],
            )
    for r in chosen("x", latest):
        slot = parse(r["nominal_utc"])
        for j, k in enumerate(reversed(EVEN), 1):
            d = slot.replace(hour=0) + j * DAY
            if FIRST <= d < END:
                need(slot == d + timedelta(minutes=MINUTES[k]), "Evening slot")
                take(
                    d,
                    k,
                    r["product"],
                    parse(r["issued_utc"]),
                    parse(r["wmo_utc"]),
                    int(r[f"x{j}"]),
                    r["member"] + "#" + r["sha256"] + "#" + r["occurrence"],
                )
    return records


def available(records, d, k, product, trim=False):
    record = records.get((d, k, product if k in EVEN else "DAYTDF"))
    if record and k in EVEN and trim:
        _, _, _, issue, wire = record
        if issue.hour < 21 or abs(issue - wire) > HOUR:
            return None
    return record


def midnight(records, product, trim=False):
    """No scheduled future slot. Only transmissions strictly before the deadline can enter."""
    result = {}
    for d, h, cut in roster():
        for family, sequence in (("all", ALL), ("twice", TWICE), ("evening", EVEN)):
            item = None
            for k in sequence:
                if k > INDEX[h]:
                    continue
                value = available(records, d, k, product, trim)
                if value is not None and value[0] < cut:
                    item = (SLOTS[k], value[1], value[0], value[2])
            result[d, h, family] = item
    return result
