"""Audit the release tables against the original copies using a separate parser.

Reads named files only. Reconstructs the auxiliary report comparison, which is
never needed by the routing, training or scoring programs.
"""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta, date
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
HISTORY = "958577d5857538805fd781e5621b47685ff3611eeddbca485e90f6d1489000d8"
IDENTITY = "93eebdd431e274ad2b6f9076dfae02cf93cb8f4565ab16a3775c75e858aa4106"
DAY = timedelta(days=1)
MIN = timedelta(seconds=59)
STOP = "2026-12-13T15:09:54Z"
MONTHS = ("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
AUX = ("m", "x", "ap")
BLANK = "NA/NA/NA"


def check(condition, message):
    if not condition:
        raise ValueError(message)


def sig(buf):
    return sha256(buf).hexdigest()


def read(path):
    with path.open(encoding="ascii", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def utc(d):
    return d.isoformat(timespec="seconds") + "Z"


def unique(seq):
    (one,) = seq
    return one


def issue_of(t):
    y, m, d, h, n = unique(
        re.findall(r"(?im)^:issued:\s+(\d{4})\s+(\w+)\s+(\d{2})\s+(\d\d)(\d\d)\s+UT", t)
    )
    return datetime(int(y), MONTHS.index(m.lower()) + 1, int(d), int(h), int(n))


def sequence(parts):
    check(len(parts) == 3, "Vector")
    return "/".join(str(int(v)) if v.isnumeric() else "NA" for v in parts)


def day(s):
    y, m, d = s.split()
    return date(int(y), MONTHS.index(m.lower()) + 1, int(d))


def read_wire(name, t, when, aux):
    kind = name.split("_")[0]
    stamp = datetime.strptime(name.split("_")[1].split(".")[0], "%Y%m%d%H%M")
    typ, dd = unique(re.findall(r"(?m)^\s*([AF]XXX\d\d) +KWNP +(\d{6})", t))
    check(
        dd == stamp.strftime("%d%H%M")
        and typ == {"DAYIND": "AXXX81", "DAYPRE": "FXXX04", "WEKOUT": "FXXX05"}[kind],
        name,
    )
    a = "\n".join(
        " ".join(s.replace("_", "").split())
        for s in t.splitlines()
        if s.strip() and not s.lstrip().startswith("#")
    )
    o = when.date()
    if kind == "WEKOUT":
        monday = date.fromisoformat(unique(re.findall(r"#\s+Issued +(\d{4}-\d\d-\d\d)", t)))
        table = [
            (day(k), j, f, "", "")
            for j, (k, f) in enumerate(re.findall(r"(?m)^(\d{4} \w{3} \d{1,2}) (\d+) ", a), 1)
        ]
        check(len(table) == 27 and monday == table[0][0] and monday.weekday() == 0, name)
        o = monday
    elif kind == "DAYIND":
        ref, c, f, avg = unique(re.findall(r":SolarIndices: ([^\n]+)\n(-?\d+) (-?\d+) (-?\d+) ", a))
        table = [(day(ref), 0, f, c, avg)]
        check(day(ref) + DAY == o, name)
    else:
        targets = [
            day(s)
            for s in re.findall(
                r"\d{4} \w{3} \d{1,2}", unique(re.findall(r":Predictiondates: ([^\n]+)", a))
            )
        ]
        flux = unique(re.findall(r":10cmflux:\n([^\n]+)", a)).split()
        check(targets == [o + i * DAY for i in (1, 2, 3)] and len(flux) == 3, name)
        table = [
            (target, j, v, "", "")
            for j, (target, v) in enumerate(zip(targets, flux, strict=True), 1)
        ]
        for k, pattern in zip(AUX, ("ClassM", "ClassX", "APlanetary"), strict=True):
            aux[k] = sequence(unique(re.findall(r"(?m)^" + pattern + r" ([^\n]+)", a)).split())
        aux.update(
            start=targets[0].isoformat(),
            flux=sequence(flux),
            class_start=targets[0].isoformat(),
            ap_start=targets[0].isoformat(),
        )
    return stamp, o, table


def marked(ref, match):
    if not match:
        return ""
    d1, m1, d2, m2 = match[:4]
    first = int(d1), MONTHS.index(m1.lower()) + 1
    last = int(d2), MONTHS.index(m2.lower()) + 1
    # Resolve each printed month/day relative to the report's file date.
    choices = [ref + i * DAY for i in range(-14, 15)]
    possible = [
        k
        for k in choices
        if (k.day, k.month) == first and ((k + 2 * DAY).day, (k + 2 * DAY).month) == last
    ]
    return unique(possible).isoformat() if possible else ""


def parse_report(name, t):
    origin = datetime.strptime(name[:8], "%Y%m%d").date()
    when = issue_of(t)
    dates = r"(\d\d)\s*([A-Za-z]{3})-(\d\d)\s*([A-Za-z]{3})"

    def match(expr):
        hits = re.findall(r"(?im)^\s*" + expr + r"\s*$", t)
        return unique(hits) if hits else None

    flux = match("Predicted +" + dates + r"\s+([0-9NA/ ]+)")
    start = marked(origin, flux)
    classes = match("III[.] +Event probabilities +" + dates)
    activity = match("Predicted +Afr/Ap +" + dates + r"\s+([0-9NA/ -]+)")
    other = {}
    for kind in ("m", "x"):
        val = match("Class +" + kind + r" +([0-9/]+)")
        other[kind] = sequence(val.split("/")) if val else BLANK
    other["ap"] = (
        sequence([s.split("/")[-1] for s in activity[-1].replace(" ", "").split("-")])
        if activity
        else BLANK
    )
    other["flux"] = sequence(flux[-1].replace(" ", "").split("/")) if flux else BLANK
    other.update(
        start=start, class_start=marked(origin, classes), ap_start=marked(origin, activity)
    )
    measured = match(r"Observed +(\d\d) +([A-Za-z]{3}) +([0-9NA]+)")
    ok = (
        measured
        and int(measured[0]) == origin.day
        and MONTHS[origin.month - 1] == measured[1].lower()
        and start == (origin + DAY).isoformat()
    )
    if classes and not other["class_start"]:
        other["unresolved_class_dates"] = "-".join(classes[:4])
    return when, origin, other, bool(ok)


def note(doc, kind, name, b, when, count, aux):
    return dict(
        issued_utc=utc(when),
        kind=kind,
        doc=doc,
        filename=name,
        sha256=sig(b),
        copies=count,
        unresolved_class_dates=aux.get("unresolved_class_dates", ""),
        **{k: aux[k] for k in ("start", "class_start", "ap_start", "flux", *AUX)},
    )


def history(path):
    with ZipFile(path) as f:
        reports = [
            (Path(q.filename).name, q) for q in f.infolist() if q.filename.endswith("RSGA.txt")
        ]
        check(len(reports) == len({n for n, _ in reports}) == 4735, "Earlier archive")
        rows = {}
        for name, q in reports:
            check(re.fullmatch(r"\d{8}RSGA\.txt", name) and 0 < q.file_size < 100000, name)
            rows[name] = f.read(q)
    check(
        sig("".join(k + " " + sig(rows[k]) + "\n" for k in sorted(rows)).encode()) == HISTORY,
        "History",
    )
    for n, b in rows.items():
        if "20121226" <= n < "20221229":
            when, o, aux, _ = parse_report(n, b.decode("ascii"))
            yield note("history-" + n[:8], "RSGA", n, b, when, 1, aux)


def from_disk(a, inv):
    external = {}
    if a.dispatch:
        with ZipFile(a.dispatch) as f:
            for it in f.infolist():
                if it.filename in inv and it.filename.endswith("RSGA.txt"):
                    check(
                        it.filename not in external and 0 < it.file_size < 100000, "Repeated report"
                    )
                    external[it.filename] = f.read(it)
    for n, q in inv.items():
        if q["status"] != 200:
            check(q == {"status": 404}, n)
            continue
        alt = q.get("folder")
        path = a.cache / ("folder" + alt + "_" + n if alt else n)
        if n.endswith(".zip"):
            if not path.exists() and n.startswith("DAYPRE_") and a.evening:
                path = a.evening / n
            if not path.exists() and n.startswith("WEKOUT_") and a.outlook:
                path = a.outlook / n[7:].replace("_", "-")
            with ZipFile(path) as f:
                counts = Counter()
                contents = {}
                for it in f.infolist():
                    check(0 < it.file_size < 100000 and not it.flag_bits & 1, n)
                    buf = f.read(it)
                    k = (it.filename, sig(buf))
                    counts[k] += 1
                    contents[k] = buf
            check(counts == Counter(map(tuple, q["members"])), n)
            for k, num in counts.items():
                yield k[0], contents[k], num, None, 0
        else:
            b = path.read_bytes() if path.exists() else external[n]
            check(q["bytes"] == len(b) and sig(b) == q["sha256"], n)
            instant = parsedate_to_datetime(q["modified"])
            check(
                instant.utcoffset() == timedelta() and utc(instant.replace(tzinfo=None)) <= STOP, n
            )
            yield n, b, 1, instant.replace(tzinfo=None), int(bool(alt))


def audit_labels(name, t, modified, data):
    hm, d, m, y = unique(
        re.findall(r"(?m)^:Issued:\s*(?:(\d{4})\s+UT\s+)?(\d\d)\s+(\w{3})\s+(\d{4})", t)
    )
    hm = hm or "2359"
    upper = datetime(int(y), MONTHS.index(m.lower()) + 1, int(d), int(hm[:2]), int(hm[2:]), 59)
    records = re.findall(r"(?m)^(\d{4})\s+(\d+)\s+(\d+)\s+(-?\d+)\s+", t)
    check(len(records) >= 90, name)
    for y, m, d, f in records:
        stamp = date(int(y), int(m), int(d)).isoformat()
        item = data.pop((name, stamp))
        primary = (y < "2018" and "Q" not in name) or (y >= "2018" and "Q" in name)
        check(
            item["flux"] == (str(int(f)) if int(f) > 0 else "") and int(item["primary"]) == primary,
            (name, stamp),
        )
        check(
            (item["issue_upper_utc"], item["modified_utc"], item["eligible_utc"])
            == tuple(map(utc, (upper, modified, max(upper, modified)))),
            name,
        )
        check(
            stamp < item["eligible_utc"][:10]
            and int(item["early_header"]) == (name == "2017_DSD.txt"),
            name,
        )


def review(a):
    b = (HERE / "archive.json").read_bytes()
    check(sig(b) == IDENTITY, "Wrong inventory")
    inv = json.loads(b)
    docs = {(x["filename"], x["sha256"]): x for x in read(HERE / "data/documents.csv")}
    values = {(x["doc"], x["date"]): x for x in read(HERE / "data/values.csv")}
    labels = {(x["source"], x["date"]): x for x in read(HERE / "data/daily.csv")}
    check((len(docs), len(values), len(labels)) == (28295, 69313, 5478), "Source count")
    reports = {q["doc"]: q for q in read(HERE / "data/report.csv")}
    check(len(reports) == 1366, "RSGA rows")
    aux_rows = list(history(a.history))
    counts = defaultdict(int)
    for name, b, num, archive, other in from_disk(a, inv):
        t = b.decode("ascii")
        if name.endswith("DSD.txt"):
            audit_labels(name, t, archive, labels)
            counts["dsd_files"] += 1
            continue
        doc = docs.pop((name, sig(b)))
        uid = doc["doc"]
        status = True
        if not archive:
            kind = name.split("_")[0]
            when = issue_of(t)
            aux = {}
            sent, o, series = read_wire(name, t, when, aux)
            ready = max(when, sent) + MIN
            if kind == "DAYPRE":
                aux_rows.append(note(uid, kind, name, b, when, num, aux))
        elif name.endswith("RSGA.txt"):
            kind = "RSGA"
            when, o, aux, status = parse_report(name, t)
            sent = archive
            ready = max(when + MIN, archive)
            m = reports.pop(uid)
            dd, mon, val = unique(
                re.findall(r"(?im)^Observed\s+(\d\d)\s+(\w{3})\s+([0-9NA]+)\s*$", t)
            )
            obs_day = unique(
                day0
                for day0 in (o, o - DAY)
                if day0.day == int(dd) and day0.month == MONTHS.index(mon.lower()) + 1
            )
            solar_flux = "" if val == "NA" else str(int(val))
            markup = (
                "date_conflict"
                if not status
                else "invalid"
                if not solar_flux or int(solar_flux) <= 0
                else "too_early"
                if utc(min(archive, when)) < obs_day.isoformat() + "T20:00:00Z"
                else "ready"
            )
            check(
                m
                == dict(
                    doc=uid,
                    date=obs_day.isoformat(),
                    flux=solar_flux,
                    release=utc(ready),
                    status=markup,
                ),
                name,
            )
            counts["observed_in_report"] += 1
            aux_rows.append(note(uid, kind, name, b, when, num, aux))
            series = [
                (date.fromisoformat(aux["start"]) + i * DAY, i + 1, value, "", "")
                for i, value in enumerate(aux["flux"].split("/"))
            ]
        else:
            kind = "LONG"
            raw = json.loads(b)
            when = datetime.fromisoformat(raw["issued"].removesuffix("Z"))
            o = when.date()
            sent = archive
            ready = max(when, sent)
            obs = sorted((q["time"][:10], q["value"]) for q in raw["data"] if q["metric"] == "f107")
            check(len(obs) == 45 and raw["units"]["f107"] == "sfu", name)
            series = [(date.fromisoformat(k), j, v, "", "") for j, (k, v) in enumerate(obs, 1)]
        check(
            doc["kind"] == kind
            and doc["origin"] == o.isoformat()
            and int(doc["copies"]) == num
            and int(doc["other_month"]) == other,
            name,
        )
        check(doc["status"] == ("ready" if status else "date_conflict"), name)
        check(
            [doc[k + "_utc"] for k in ("issued", "archive", "eligible")]
            == list(map(utc, (when, sent, ready)))
            and utc(ready) <= STOP,
            name,
        )
        for d, j, flux, c, m in series:
            if d.isoformat() > "2026-09-30":
                continue
            item = values.pop((uid, d.isoformat()))
            check(
                tuple(item[k] for k in ("position", "flux", "sunspot", "mean90"))
                == tuple("" if str(v) in ("", "NA") else str(int(v)) for v in (j, flux, c, m)),
                (uid, j),
            )
            counts["fields"] += 1
        counts[kind] += num
    check(not (docs or values or labels or reports), "Unidentified data")
    a.out.mkdir(parents=True, exist_ok=False)
    path = a.out / "context.csv"
    with path.open("x", newline="", encoding="ascii") as f:
        writer = csv.DictWriter(f, fieldnames=list(aux_rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(sorted(aux_rows, key=lambda r: (r["issued_utc"], r["kind"], r["doc"])))
    proof = dict(
        inventory=IDENTITY,
        earlier=HISTORY,
        checked=dict(counts),
        documents=28295,
        verification_rows=5478,
        archive_copies=len(aux_rows),
        context=sig(path.read_bytes()),
    )
    (a.out / "raw-review.json").write_text(
        json.dumps(proof, indent=2, sort_keys=True) + "\n", encoding="ascii", newline="\n"
    )
    print(proof)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for arg in ("cache", "history", "out", "evening", "outlook", "dispatch"):
        p.add_argument("--" + arg, type=Path, required=arg in ("cache", "history", "out"))
    review(p.parse_args())
