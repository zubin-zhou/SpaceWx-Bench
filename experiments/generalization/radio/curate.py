"""Rebuild the numerical radio forecast panel and verification table separately."""

from argparse import ArgumentParser
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from io import BytesIO
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from source import (
    digest,
    sha,
    require,
    stamp,
    FMT,
    FIRST,
    END,
    iem_names,
    rsga_names,
    long_names,
    dsd_names,
)
from archive import LOCK, paths, raw

DAY = timedelta(days=1)
MINUTE = timedelta(seconds=59)
MONTH = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
WMO = {"DAYIND": "AXXX81", "DAYPRE": "FXXX04", "WEKOUT": "FXXX05"}


def save(path, d):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(d, f, indent=2, sort_keys=True, allow_nan=False)
        f.write("\n")


def export(file, rows):
    with file.open("x", encoding="utf8", newline="") as f:
        data = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        data.writeheader()
        for r in rows:
            require(r.keys() == rows[0].keys(), file)
            data.writerow(r)


def date_str(t):
    return t.date().isoformat()


def build_day(y, m, d):
    return datetime(int(y), MONTH.index(m.title()) + 1, int(d))


def archive_time(info):
    return parsedate_to_datetime(info["modified"]).astimezone(timezone.utc).replace(tzinfo=None)


def lines(text):
    return [s.strip() for s in text.splitlines() if s.strip() and not s.strip().startswith("#")]


def locate(rows, key):
    # Some early copies omit underscores in all field labels.
    (i,) = [i for i, s in enumerate(rows) if s.replace("_", "").startswith(key)]
    return i


def from_line(s):
    y, m, d, hm, ut = s.split()[1:]
    require(len(hm) == 4 and ut in ("UTC", "UT"), "Report issue")
    return build_day(y, m, d).replace(hour=int(hm[:2]), minute=int(hm[2:]))


def metadata(kind, name, h, multiplicity, issued, recorded, origin, cross_month=0):
    precise = kind == "LONG"
    when = max(
        issued if precise else issued + MINUTE, recorded + MINUTE if kind in WMO else recorded
    )
    tag = name.rsplit(".", 1)[0] + "-" + h[:16]
    return dict(
        doc=tag,
        kind=kind,
        filename=name,
        sha256=h,
        copies=multiplicity,
        origin=date_str(origin),
        issued_utc=stamp(issued),
        archive_utc=stamp(recorded),
        eligible_utc=stamp(when),
        other_month=cross_month,
        status="ready",
    )


def cell(doc, day, position, value, sunspot="", mean90=""):
    return dict(
        doc=doc["doc"],
        date=date_str(day),
        position=position,
        flux=value,
        sunspot=sunspot,
        mean90=mean90,
    )


def transmission(name, h, n, text):
    tag = name.split("_")[0]
    sent = datetime.strptime(name[-16:-4], "%Y%m%d%H%M")
    ls = lines(text)
    (head,) = [s for s in ls if "KWNP" in s]
    require(head.split()[:3] == [WMO[tag], "KWNP", sent.strftime("%d%H%M")] and tag in ls, name)
    issued = from_line(ls[locate(ls, ":Issued:")])
    origin = issued.replace(hour=0, minute=0)
    if tag == "WEKOUT":
        (week,) = [s.split()[-1] for s in text.splitlines() if s.startswith("#") and "Issued " in s]
        origin = datetime.fromisoformat(week)
        require(origin.weekday() == 0 and origin <= issued and origin <= sent, name)
    doc = metadata(tag, name, h, n, issued, sent, origin)
    if tag == "DAYIND":
        i = locate(ls, ":SolarIndices:")
        target = build_day(*ls[i].split()[1:])
        require(origin - target == DAY and "Penticton" in text, name)
        count, val, mean = map(int, ls[i + 1].split()[:3])
        require(min(count, val, mean) >= -1, name)
        data = [cell(doc, target, 0, val, count, mean)]
    elif tag == "DAYPRE":
        fields = ls[locate(ls, ":Predictiondates:")].split()[1:]
        require(len(fields) == 9, name)
        values = list(map(int, ls[locate(ls, ":10cmflux:") + 1].split()))
        require(len(values) == 3 and min(values) >= 0, name)
        data = []
        for j, v in enumerate(values):
            target = build_day(*fields[j * 3 : j * 3 + 3])
            require(target == origin + (j + 1) * DAY, name)
            data.append(cell(doc, target, j + 1, v))
    else:
        require("10.7" in text and "Radio" in text, name)
        series = [s.split() for s in ls if re.match(r"\d{4}\s", s)]
        require(len(series) == 27, name)
        data = []
        for j, fields in enumerate(series):
            target = build_day(*fields[:3])
            require(target == origin + j * DAY and len(fields) == 6 and fields[3].isdigit(), name)
            data.append(cell(doc, target, j + 1, int(fields[3])))
    return doc, data


def wires(a, tag):
    for group, info, data in raw(a, iem_names(tag)):
        with ZipFile(BytesIO(data)) as z:
            copies = {}
            mult = Counter()
            for it in z.infolist():
                text = z.read(it)
                key = it.filename, digest(text)
                mult[key] += 1
                copies[key] = text
            require(sum(mult.values()) == len(info["members"]), group)
            for key, text in sorted(copies.items()):
                name, h = key
                yield transmission(name, h, mult[key], text.decode("ascii"))


def rsga(a):
    for name, info, data in raw(a, rsga_names()):
        origin = datetime.strptime(name[:8], "%Y%m%d")
        text = data.decode("ascii")
        ls = lines(text)
        issued = from_line(ls[locate(ls, ":Issued:")])
        require(origin <= issued < origin + 2 * DAY, name)
        doc = metadata("RSGA", name, info["sha256"], 1, issued, archive_time(info), origin)
        (i,) = [i for i, s in enumerate(ls) if "Penticton 10.7 cm Flux" in s]
        obs = ls[i + 1].split()
        (observed,) = [
            t
            for t in (origin, origin - DAY)
            if obs[:3] == ["Observed", f"{t.day:02d}", MONTH[t.month - 1]]
        ]
        line = "".join(ls[i + 2].split())

        def identify(t):
            end = t + 2 * DAY
            return f"Predicted{t.day:02d}{MONTH[t.month - 1]}-{end.day:02d}{MONTH[end.month - 1]}"

        (start,) = [t for t in (origin, origin + DAY) if line.startswith(identify(t))]
        prefix = identify(start)
        if observed != origin or start != origin + DAY:
            require(name in ("20251203RSGA.txt", "20260307RSGA.txt"), "Other conflict")
            doc["status"] = "date_conflict"
        values = line[len(prefix) :].split("/")
        require(len(values) == 3 and all(v == "NA" or v.isdigit() for v in values), name)
        yield (
            doc,
            [
                cell(doc, start + j * DAY, j + 1, int(v) if v != "NA" else "")
                for j, v in enumerate(values)
            ],
        )


def long_range(a):
    for name, info, data in raw(a, long_names()):
        f = json.loads(data)
        issued = datetime.strptime(f["issued"], FMT)
        require(f["units"]["f107"] == "sfu" and len(f["data"]) == 90 and issued.hour == 0, name)
        key = datetime.strptime(name[16:24], "%Y%m%d")
        require(issued <= key <= issued + DAY, name)
        doc = metadata(
            "LONG",
            name,
            info["sha256"],
            1,
            issued,
            archive_time(info),
            issued,
            int("folder" in info),
        )
        series = [
            (datetime.strptime(r["time"], FMT), r["value"])
            for r in f["data"]
            if r["metric"] == "f107"
        ]
        require(len(series) == 45 and series[0][0] in (issued, issued - DAY), name)
        cells = []
        for j, (when, v) in enumerate(series):
            require(type(v) is int and when == series[0][0] + DAY * j, name)
            cells.append(cell(doc, when, j + 1, v))
        yield doc, cells


def read_dsd(a):
    for name, info, data in raw(a, dsd_names()):
        ls = lines(data.decode("ascii"))
        i = locate(ls, ":Issued:")
        header = ls[i].split()[1:]
        y = int(name[:4])
        if len(header) == 3:
            d, m, year = header
            released = build_day(year, m, d) + DAY - timedelta(seconds=1)
        else:
            hm, ut, d, m, year = header
            require(ut == "UT" and len(hm) == 4, name)
            released = build_day(year, m, d).replace(
                hour=int(hm[:2]), minute=int(hm[2:]), second=59
            )
        modified = archive_time(info)
        all_year = "Q" not in name
        primary = (y <= 2017) == all_year
        begin = datetime(y, 1 if all_year else (int(name[5]) - 1) * 3 + 1, 1)
        end = (
            datetime(y + 1, 1, 1)
            if all_year or begin.month == 10
            else datetime(y, begin.month + 3, 1)
        )
        require(
            end <= max(released, modified) and end <= END and (end - begin).days == len(ls) - i - 1,
            name,
        )
        # The 2017 annual header is dated in April 2017. Treat the whole file
        # as unavailable until its January 2018 modification evidence.
        require((released < end) == (name == "2017_DSD.txt"), "DSD header predates coverage")
        for j, s in enumerate(ls[i + 1 :]):
            vals = s.split()
            when = datetime(*map(int, vals[:3]))
            v = int(vals[3])
            require(when == begin + j * DAY and len(vals) == 16 and v >= -1, name)
            yield dict(
                date=date_str(when),
                flux=v if v > 0 else "",
                source=name,
                primary=int(primary),
                issue_upper_utc=stamp(released),
                early_header=int(released < end),
                modified_utc=stamp(modified),
                eligible_utc=stamp(max(released, modified)),
            )


def build(a):
    a.out.mkdir(parents=True, exist_ok=False)
    if a.labels:
        rows = sorted(read_dsd(a), key=lambda x: (x["date"], -x["primary"]))
        require(
            [r["date"] for r in rows if r["primary"]]
            == [date_str(FIRST + i * DAY) for i in range((END - FIRST).days)],
            "DSD calendar",
        )
        tables = {"daily.csv": rows}
    else:
        docs = []
        cells = []
        builders = [wires(a, kind) for kind in WMO] + [rsga(a), long_range(a)]
        for stream in builders:
            for doc, data in stream:
                docs.append(doc)
                cells.extend(q for q in data if q["date"] < date_str(END))
        require(len(docs) == len({r["doc"] for r in docs}), "Repeated compact identifier")
        require(len(cells) == len({(r["doc"], r["date"]) for r in cells}), "Repeated date")
        tables = {
            "documents.csv": sorted(docs, key=lambda q: q["doc"]),
            "values.csv": sorted(cells, key=lambda q: (q["doc"], q["date"])),
        }
    checks = {}
    for name, rows in tables.items():
        path = a.out / name
        export(path, rows)
        checks[name] = dict(rows=len(rows), sha256=sha(path))
        if a.verify:
            require(sha(path) == sha(HERE / "data" / name), name)
    save(a.out / "build.json", dict(lock=LOCK, files=checks))
    print(checks)


if __name__ == "__main__":
    p = paths(ArgumentParser(description=__doc__))
    p.add_argument("--labels", action="store_true", help="Build DSD separately")
    p.add_argument("--verify", action="store_true", help="Compare to the published files")
    p.add_argument("--out", type=Path, required=True)
    build(p.parse_args())
