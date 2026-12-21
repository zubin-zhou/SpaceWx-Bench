"""Compare retained bulletin content. No reassignment, score or label input.

Only identifiers, counts and audit findings are exported. Supply the three
archive roots used by extract.py, in the same order, and a new JSON path.
"""

import argparse
from collections import Counter, defaultdict
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract import HERE, KP, COLUMNS, START, END, MONTHS, digest, dump, read, need
from archive import LOCK

DESIGN = "ef44ba6e71efbbc8a19971de950b572efb57c94b9948ae250f1ce632ce5809d4"
ADDENDUM = "595f8f1ffd1da4f49552b0a30107a09abfa9ff9e78869df7f4dba28db223459b"
KINDS = ("product_and_body", "from_issue", "issued_dates_values", "issued_and_sections")


def matrices(t):
    """Parse the two three-day calendars directly, without using a slot."""
    dates = []
    for heading in ("NOAA Kp index breakdown", "Radio Blackout Forecast for"):
        hits = re.findall(heading + r".*?(\d{4})\s+((?:[A-Z][a-z]{2} \d{2} ){3})", t)
        need(len(hits) == 1, heading)
        yr, days = hits[0]
        tokens = days.split()
        last = date(int(yr), MONTHS.index(tokens[4]) + 1, int(tokens[5]))
        trio = tuple(last - timedelta(days=k) for k in (2, 1, 0))
        need(days == "".join(MONTHS[d.month - 1] + f" {d.day:02d} " for d in trio), "Dates")
        dates.append(trio)
    need(dates[0] == dates[1], "Mismatched tasks")
    value = r"(\d+\.\d+) *(?:\(G[1-5]\))?"
    bins = re.findall(r"(\d\d)-(\d\d)UT " + value + " *" + value + " *" + value, t)
    r3 = re.findall(r"R3 or greater (\d+)% (\d+)% (\d+)%", t)
    need(len(bins) == 8 and len(r3) == 1, "Value count")
    scores = [[], []]
    for k, (start, stop, _, second, third) in enumerate(bins):
        need(int(start) == 3 * k and int(stop) == (3 * k + 3) % 24, "Bin position")
        for col, raw in enumerate((second, third)):
            number = float(raw) * 3
            need(0 <= number <= 27 and abs(round(number) - number) <= 0.03001, "Grid")
            scores[col].append(round(number))
    for col in range(2):
        v = int(r3[0][col + 1])
        need(0 <= v <= 100, "Probability")
        scores[col].append(v)
    return dates[0], scores[0] + scores[1]


def parse(r, raw):
    need(sha256(raw).hexdigest() == r["sha256"], "Original digest")
    body = " ".join(raw.decode("ascii").split()).removesuffix("\x03").rstrip()
    match = re.fullmatch(
        r".*?:?(Product: .+?) :?(Issued: (\d{4}) ([A-Z][a-z]{2}) (\d+) (\d\d)(\d\d) UTC .+)", body
    )
    need(match, "Message structure")
    prod, issued, y, m, d, h, minute = match.groups()
    ts = f"{y}-{MONTHS.index(m) + 1:02d}-{int(d):02d}T{h}:{minute}:00Z"
    need(ts == r["issued_utc"], "UTC time")
    trio, numbers = matrices(issued)
    if r["scheduled_utc"]:
        need(trio[0].isoformat() == r["scheduled_utc"][:10], "Nominal date")
        for k, field in enumerate(COLUMNS):
            inside = START.date() <= trio[1 + k // 9] < END.date()
            need(r[field] == (str(numbers[k]) if inside else ""), "Value drift")
    sections = issued.split(" A. NOAA Geomagnetic Activity ")
    need(len(sections) == 2, "Section A")
    return (
        sha256((prod + " " + issued).encode()).digest(),
        sha256(issued.encode()).digest(),
        (ts, trio[1:], tuple(numbers)),
        sha256(
            (
                issued.split(" UTC ", 1)[0] + " UTC A. NOAA Geomagnetic Activity " + sections[1]
            ).encode()
        ).digest(),
    )


def audit(first, later, wire):
    path = HERE / "messages.csv"
    need(digest(HERE / "lineage.md") == DESIGN, "Audit design")
    need(digest(HERE / "seal.json") == LOCK, "Seal")
    seal = json.loads((HERE / "seal.json").read_bytes())
    need(digest(path) == seal["messages"], "Dataset")
    need(digest(KP / "wire_sources.json") == seal["hashes"]["wire_sources.json"], "IEM index")
    files = {r["member"]: r for r in read(path)}
    need(len(files) == sum(seal["states"].values()), "Duplicate name")
    fingerprints = {}
    for name, r in files.items():
        if r["archive"] == "ncei":
            src = first / name if (first / name).is_file() else later / name
            fingerprints[name] = parse(r, src.read_bytes())
    for name in json.loads((KP / "wire_sources.json").read_bytes()):
        with ZipFile(wire / name) as z:
            for f in z.infolist():
                need(f.filename not in fingerprints and f.file_size < 100000, "Duplicate or size")
                fingerprints[f.filename] = parse(files[f.filename], z.read(f))
    need(fingerprints.keys() == files.keys(), "Missing identity")
    index = defaultdict(list)
    slots = defaultdict(dict)
    for name, r in files.items():
        for k, key in enumerate(fingerprints[name]):
            index[k, r["archive"], key].append(name)
        if r["scheduled_utc"]:
            sid = slots[r["scheduled_utc"]]
            need(r["status"] not in sid, "More than two IEM versions at slot")
            sid[r["status"]] = name

    def matches(name, k):
        other = "ncei" if files[name]["archive"] == "iem" else "iem"
        return index[k, other, fingerprints[name][k]]

    def details(name):
        return {key: matches(name, k) for k, key in enumerate(KINDS)}

    counts = {}
    for k, key in enumerate(KINDS):
        counts[key] = {}
        for kind in (
            "ncei",
            "iem",
            "chosen",
            "revision",
            "matrix_date_conflict",
            "ambiguous_clock",
        ):
            counter = Counter(
                min(2, len(matches(n, k)))
                for n, r in files.items()
                if kind in (r["archive"], r["status"])
            )
            counts[key][kind] = dict(unique=counter[1], missing=counter[0], ambiguous=counter[2])
    rejected = {}
    for name, r in files.items():
        if not r["scheduled_utc"]:
            rejected[name] = dict(status=r["status"], candidates=details(name))
    common = 0
    conflicts = {}
    versions = {}
    for slot, members in sorted(slots.items()):
        a, b, c = (members.get(k) for k in ("chosen", "retained", "revision"))
        if c:
            versions[c] = dict(first=a, ncei=b, candidates=details(c))
        if not (a and b):
            continue
        common += 1
        f, g = fingerprints[a][2], fingerprints[b][2]
        if f != g:
            need(f[1] == g[1], "Disagreeing assigned dates")
            changes = [i for i, (x, y) in enumerate(zip(f[-1], g[-1])) if x != y]
            conflicts[slot] = dict(
                iem_first=a,
                ncei=b,
                issued_changed=f[0] != g[0],
                kp_changed=sum(i % 9 != 8 for i in changes),
                r3_changed=sum(i % 9 == 8 for i in changes),
                iem_candidates_for_ncei=details(b),
                ncei_candidates_for_iem=details(a),
            )
    need(digest(HERE / "sections.md") == ADDENDUM, "Text audit design")
    by_assignment = Counter()
    exceptions = {}
    different_links = {}
    for name, r in files.items():
        if r["archive"] != "ncei":
            continue
        mod = matches(name, 3)
        if matches(name, 2) != mod:
            different_links[name] = details(name)
        if len(mod) != 1:
            continue
        other = files[mod[0]]
        relation = (
            "unassigned"
            if not other["scheduled_utc"]
            else ("same" if other["scheduled_utc"] == r["scheduled_utc"] else "different")
        )
        by_assignment[relation + "_" + other["status"]] += 1
        if relation != "same":
            exceptions[name] = dict(
                ncei_slot=r["scheduled_utc"],
                iem=mod[0],
                iem_slot=other["scheduled_utc"],
                status=other["status"],
            )
    obj = dict(
        design=DESIGN,
        addendum=ADDENDUM,
        section_links=by_assignment,
        exceptional_links=exceptions,
        different_links=different_links,
        messages=digest(path),
        input_objects=len(files),
        verified_kept_values=sum(r[k] != "" for r in files.values() for k in COLUMNS),
        counts=counts,
        shared_slots=common,
        conflicts=conflicts,
        revisions=versions,
        unassigned=rejected,
    )
    print(len(files), common, len(conflicts), len(versions), len(rejected))
    return obj


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["first", "later", "wire", "out"]:
        p.add_argument(k, type=Path)
    a = p.parse_args()
    dump(a.out, audit(a.first, a.later, a.wire))
