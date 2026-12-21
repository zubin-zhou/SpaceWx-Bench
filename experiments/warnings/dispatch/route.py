"""Build local Ap schedules and seal all decision sources before scoring.

Only the direct service and its time at each nominal report are archived in
issues.csv. The choice variables in decisions.csv are deterministic functions
of these rows. No GFZ observation is read here.
"""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, date, timezone, time
from email.parser import Parser
from email.utils import parsedate_to_datetime
import gzip
import json
from pathlib import Path
import re
from zipfile import ZipFile
from fetch import HERE, DESIGN, CUTOFF, digest, need, recent
from history import reports, specifications, fingerprint

DAY = timedelta(days=1)
MONTH = dict(zip("jan feb mar apr may jun jul aug sep oct nov dec".split(), range(1, 13)))
PERIODS = {
    "early": ("2010-01-03", "2023-01-01"),
    "middle": ("2023-01-01", "2026-01-01"),
    "late": ("2026-01-01", "2026-10-01"),
}
ISSUE_START = date(2009, 12, 31)
ISSUE_END = date(2026, 9, 30)
RETRIEVED = "06f97995249469762ced58aa3b768aba7460c62f75b420021a5fe6c2535ae2b5"
PREVIOUS = "4245230dc383c0ec02b202de616263a661debf3d2b0e6ec9f2cfdaf88121a918"
EU = re.compile(
    r"\bISSUED\s+AT\s+(\d{2}:?\d{2})\s*UTC?\s*/\s*(\d{1,2})\s+([A-Z]+)\s+(\d{4})\b", re.I
)
OLD = re.compile(r"\bISSUED\s+AT\s+(\d{1,2})/(\d{4})Z\s+([A-Z]+)\s+(\d{4})\b", re.I)
AP = re.compile(
    r"^[ \t]*2B\.\s*(?:GEO)?MAGNETIC FORECAST\b(.*?)(?=^[ \t]*(?:[1-9][A-D]?\.|COMMENT\b|---)|\Z)",
    re.I | re.M | re.S,
)
CELL = re.compile(r"^[ \t]*(\d{1,2})[ \t]+([A-Z]{3,9})[ \t]+(\S+)", re.I | re.M)
AMEND = re.compile(r"\b(correct(?:ion|ed)|amend(?:ed|ment)|reissu(?:ed|e))\b", re.I)
HEADER = re.compile(r"^:Issued:\s+(\d{4})\s+(\w+)\s+(\d{1,2})\s+(\d{4})\s+UTC\s*$", re.I | re.M)
FIELD = re.compile(
    r"^Predicted\s+Afr\s*/\s*Ap\s+(\d{1,2})\s+([a-z]{3})\s*-\s*(\d{1,2})\s+([a-z]{3})\s+((?:\d{1,3}\s*/\s*\d{1,3}\s*-\s*){2}\d{1,3}\s*/\s*\d{1,3})\s*$",
    re.I | re.M,
)


def dt(day, hour, minute=0):
    return datetime.combine(day, time(hour, minute), tzinfo=timezone.utc)


def ut(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ") if t else ""


def month(s):
    return MONTH[s.lower()[:3]]


def days(a, b):
    for i in range((b - a).days):
        yield a + i * DAY


def design():
    for f, h in [("protocol.md", DESIGN), ("curation.md", RETRIEVED), ("history.json", PREVIOUS)]:
        need(digest((HERE / f).read_bytes()) == h, "Study identity " + f)
    h = "a7f60f3da06cd14365c346a654cd8b1256854c4eb71ddebabe6928d065e4c594"
    need(digest((HERE / "timing.md").read_bytes()) == h, "Timing design")
    return dict(protocol=DESIGN, curation=RETRIEVED, history=PREVIOUS, timing=h)


def parse_au(raw):
    msg = Parser().parsestr(raw)
    body = msg.get_payload()
    if not isinstance(body, str):
        return "parts", None
    old = OLD.findall(body)
    newer = EU.findall(body)
    if len(old) + len(newer) != 1:
        return "header", None
    if old:
        d, clock, m, y = old[0]
    else:
        clock, d, m, y = newer[0]
        clock = clock.replace(":", "")
    day = date(int(y), month(m), int(d))
    if not ISSUE_START <= day < ISSUE_END:
        return "boundary", None
    printed = dt(day, int(clock[:2]), int(clock[2:]))
    if printed.hour < 20:
        return "outside_evening", None
    subject = msg["Subject"] or ""
    if AMEND.search(subject):
        return "correction", None
    marker = re.search(r"report\s*-\s*(\d{1,2})\s+([a-z]+)\s+(\d{2,4})\b", subject, re.I)
    if marker and (day.day, day.month, day.year % 100) != (
        int(marker[1]),
        month(marker[2]),
        int(marker[3]) % 100,
    ):
        return "subject_date", None
    if len(msg.get_all("Date", [])) != 1 or len(msg.get_all("Message-ID", [])) != 1:
        return "mail_fields", None
    stamp = parsedate_to_datetime(msg["Date"])
    if stamp.tzinfo is None:
        return "zone", None
    stamp = stamp.astimezone(timezone.utc)
    if not dt(day, 20) <= stamp < dt(day + 2 * DAY, 0):
        return "dispatch_date", None
    match = re.match(r"<((?:19|20)\d{12})[.@]", msg["Message-ID"])
    corroboration = None
    if match:
        corroboration = datetime.strptime(match[1], "%Y%m%d%H%M%S").replace(tzinfo=timezone.utc)
        if abs((corroboration - stamp).total_seconds()) > 120:
            return "id_clock", None
    prior = max(printed, stamp, corroboration or stamp)
    declared = None
    if re.search(r"\bissued\b", subject, re.I):
        hint = re.search(
            r"\bissued\s+(\d{4})\s+UT\s+on\s+(\d+)\s+([a-z]+)\s+(\d{4})\b", subject, re.I
        )
        if not hint:
            return "subject_time", None
        declared = dt(
            date(int(hint[4]), month(hint[3]), int(hint[2])), int(hint[1][:2]), int(hint[1][2:])
        )
        if not dt(day, 20) <= declared < dt(day + 2 * DAY, 0):
            return "subject_window", None
    eligible = max(prior, declared or prior)
    sect = AP.findall(body)
    if len(sect) != 1:
        return "section", None
    cells = CELL.findall(sect[0])
    numbers = []
    for j in range(1, 4):
        t = day + j * DAY
        v = [r for x, z, r in cells if int(x) == t.day and MONTH.get(z.lower()[:3]) == t.month]
        n = int(v[0]) if len(v) == 1 and re.fullmatch("[0-9]{1,3}", v[0]) else None
        numbers.append(n if n is not None and n <= 400 else None)
    return ("complete" if None not in numbers else "partial"), (
        day,
        eligible,
        tuple(numbers),
        printed,
        stamp,
        corroboration,
        declared,
        prior,
    )


def au_read(files):
    messages = Counter()
    choices = defaultdict(list)
    for _, payload in sorted(files.items()):
        mbox = gzip.decompress(payload).decode("utf8", "replace")
        for item in re.split(r"^From [^\n]+\n", mbox, flags=re.M)[1:]:
            try:
                state, record = parse_au(item)
            except (ValueError, TypeError, KeyError, OverflowError):
                state, record = "malformed", None
            messages[state] += 1
            if record:
                choices[record[0]].append(record)
    selected = {}
    inventory = Counter()
    for day in days(ISSUE_START, ISSUE_END):
        items = choices[day]
        if not items:
            inventory["no_qualified_dispatch"] += 1
            continue
        s = min(r[1] for r in items)
        first = [r for r in items if r[1] == s]
        if len(set(r[2] for r in first)) != 1:
            inventory["tie_conflict"] += 1
            continue
        entry = first[0]
        selected[day] = entry
        inventory["selected"] += 1
        inventory["extra"] += len(items) - 1
        inventory["versions_disagree"] += int(len(set(r[2] for r in items)) > 1)
        inventory["clock_in_id"] += int(entry[5] is not None)
        inventory["ready_after_date_header"] += int(entry[1] > entry[4])
        inventory["subject_in_selected"] += int(entry[6] is not None)
        inventory["subject_later"] += int(entry[1] > entry[7])
        earliest = min(r[7] for r in items)
        inventory["subject_2345"] += int(earliest <= dt(day, 23, 45) < entry[1])
        inventory["subject_0000"] += int(earliest < dt(day + DAY, 0) <= entry[1])
    return selected, dict(messages=dict(messages), mail_days=dict(inventory))


def parse_us(data, day, secondary=False):
    text = data.decode("ascii", errors="replace").replace("\r", "")
    header = HEADER.findall(text)
    if len(header) != 1:
        return "header", None
    y, m, d, c = header[0]
    if date(int(y), month(m), int(d)) != day:
        return "wrong_day", None
    printed = dt(day, int(c[:2]), int(c[2:]))
    if any(
        AMEND.search(s)
        for s in text.splitlines()
        if s.lstrip().startswith((":", "#", "SDF Number"))
    ):
        return "correction", None
    expected = [day + i * DAY for i in range(1, 4)]
    if secondary:
        dates = re.findall(r"^:Prediction_dates:[ \t]+(.+?)\s*$", text, re.M)
        vals = re.findall(r"^A_Planetary[ \t]+(\d+)[ \t]+(\d+)[ \t]+(\d+)\s*$", text, re.M)
        if len(dates) != 1 or len(vals) != 1:
            return "daypre_field", None
        ts = re.findall(r"(\d{4})\s+([a-zA-Z]{3})\s+(\d{1,2})", dates[0])
        if [date(int(yy), month(mm), int(dd)) for yy, mm, dd in ts] != expected:
            return "window", None
        numbers = list(map(int, vals[0]))
    else:
        values = FIELD.findall(text)
        if len(values) != 1:
            return "rsga_field", None
        i, m1, j, m3, s = values[0]
        if [(int(i), month(m1)), (int(j), month(m3))] != [(t.day, t.month) for t in expected[::2]]:
            return "window", None
        numbers = [int(x.split("/")[1]) for x in s.split("-")]
    if len(numbers) != 3 or max(numbers) > 400:
        return "physical_range", None
    return "ok", (printed, tuple(numbers))


def load(older, later):
    locked = design()
    spec = specifications()
    with ZipFile(older / "rsga.zip") as z:
        initial = reports(z)
    need(fingerprint(initial) == spec["reports"], "NOAA history")
    raw = {k: (older / k).read_bytes() for k in spec["mail"]}
    need(all(digest(b) == spec["mail"][k] for k, b in raw.items()), "Mail history")
    records = json.loads((later / "index.json").read_bytes())
    if (HERE / "index.json").exists():
        need(records == json.loads((HERE / "index.json").read_bytes()), "Changed index")
    need(set(records) == set(recent()), "Recent roster")
    locked["later"] = digest((later / "index.json").read_bytes())
    us = {}
    counts = Counter()
    dates = list(days(ISSUE_START, date(2022, 12, 31)))
    for day in dates:
        name = day.strftime("%Y%m%dRSGA.txt")
        status, r = parse_us(initial[name], day) if name in initial else ("absent", None)
        counts["historical/" + status] += 1
        if r:
            us["early", day] = r + (None,)
    with ZipFile(later / "later.zip") as z:
        need(
            len(z.namelist()) == len(set(z.namelist()))
            and set(z.namelist()) == {k for k, r in records.items() if r["status"] == 200},
            "Payload roster",
        )
        for name, r in sorted(records.items()):
            if r["status"] != 200:
                need(r["status"] in {404, 410}, "Unverified source")
                counts["absent/" + name[8:]] += 1
                continue
            data = z.read(name)
            modified = parsedate_to_datetime(r["modified"])
            need(modified <= CUTOFF and digest(data) == r["sha256"], "Changed later payload")
            if name.endswith(".gz"):
                need(name not in raw, "Duplicate month")
                raw[name] = data
                continue
            day = datetime.strptime(name[:8], "%Y%m%d").date()
            product = name[8:-4]
            status, item = parse_us(data, day, product == "daypre")
            counts[product + "/" + status] += 1
            if name in initial:
                counts["boundary_matched_bytes"] += int(initial[name] == data)
                counts["boundary_matched_values"] += int(item == parse_us(initial[name], day)[1])
            if item is not None:
                us[product, day] = item + (modified,)
    aust, info = au_read(raw)
    info["noaa"] = dict(counts)
    return aust, us, info, locked


def write(file, rows):
    with file.open("x", encoding="utf8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        wr.writeheader()
        wr.writerows(rows)


def asof(t, h):
    return bool(t) and (t <= h if h.endswith("23:45:00Z") else t < h)


def decision(candidates, clock, when):
    # The first element is the current issue. Remainder is newest to oldest.
    top = candidates[0]
    u = top["nominal"]
    evening = date.fromisoformat(u)
    t = ut(dt(evening, 23, 45) if when == "2345" else dt(evening + DAY, 0))
    result = dict(
        period=top["period"],
        target=top["target"],
        days=top["days"],
        clock=clock,
        deadline=when,
        decision_utc=t,
    )
    for origin in ("au", "us", "alt"):
        hits = []
        for q in candidates:
            ready = q[origin + "_stamp"]
            if clock == "both" and origin != "au" and ready:
                need(q[origin + "_copy"], "Missing US copy timestamp")
                ready = max(ready, q[origin + "_copy"])
            if q[origin] is not None and asof(ready, t):
                hits.append((q["days"], q[origin]))
        fresh = hits[0][1] if hits and hits[0][0] == top["days"] else None
        older = next(((d, v) for d, v in hits if d > top["days"]), (None, None))
        result[origin + "_current"] = fresh
        result[origin + "_previous"] = older[1]
        result[origin + "_age"] = older[0]
    return result


def build(older, later, out):
    au, us, info, locked = load(older, later)
    assemble(au, us, info, locked, out)


def assemble(au, us, info, locked, out):
    grid = []
    routes = []
    for period, (start, end) in PERIODS.items():
        for target in days(date.fromisoformat(start), date.fromisoformat(end)):
            candidates = []
            for lead in [3, 2, 1]:
                date0 = target - lead * DAY
                r = au.get(date0)
                value = r[2][lead - 1] if r else None
                row = dict(
                    period=period,
                    target=str(target),
                    days=lead,
                    nominal=str(date0),
                    au=value,
                    au_stamp=ut(r[1]) if r else "",
                    au_issue=ut(r[3]) if r else "",
                    au_mail=ut(r[4]) if r else "",
                    au_id_time=ut(r[5]) if r else "",
                    au_subject=ut(r[6]) if r else "",
                )
                for k, group in [
                    ("us", "early" if period == "early" else "RSGA"),
                    ("alt", "daypre"),
                ]:
                    rec = us.get((group, date0))
                    row[k] = rec[1][lead - 1] if rec else None
                    row[k + "_stamp"] = ut(rec[0]) if rec else ""
                    row[k + "_copy"] = ut(rec[2]) if rec else ""
                grid.append(row)
                candidates.insert(0, row)
                for name in ["printed"] if period == "early" else ["printed", "both"]:
                    for when in ("2345", "0000"):
                        routes.append(decision(candidates, name, when))
    out.mkdir(parents=True, exist_ok=False)
    write(out / "issues.csv", grid)
    write(out / "decisions.csv", routes)
    sealed = dict(
        inputs=locked,
        issues=len(grid),
        decisions=len(routes),
        sources=info,
        files={f: digest((out / f).read_bytes()) for f in ["issues.csv", "decisions.csv"]},
    )
    if (HERE / "seal.json").exists():
        need(sealed == json.loads((HERE / "seal.json").read_bytes()), "Released decision identity")
    (out / "seal.json").write_bytes((json.dumps(sealed, indent=2) + "\n").encode())
    print(json.dumps(sealed, indent=1))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("older", "later", "out"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    build(a.older, a.later, a.out)
