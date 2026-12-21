"""Convert the identified historical bytes to a small scientific-use package.
The public score replay does not need a network, private paths or raw text.
"""

import argparse
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from wxio import (
    CREDIT,
    DAY,
    HERE,
    ISO,
    LIMIT,
    archive,
    check,
    data_rows,
    days,
    dump,
    encode,
    identity,
    sha,
    table,
)


def zenodo(base):
    parts = io.BytesIO()
    for k, row in json.loads((HERE / "archives.json").read_bytes()).items():
        if k.startswith(("pre/zen-end", "pre/slice-")):
            a, b = row["range"]
            parts.seek(a)
            check(parts.write((base / k).read_bytes()) == b - a + 1, k)
    with zipfile.ZipFile(parts) as z:
        output = {}
        for m in z.infolist():
            if re.search(
                "/(199[6-9]|200[0-9]|201[0-2])_RSGA/", m.filename
            ) and m.filename.lower().endswith("rsga.txt"):
                d = datetime.strptime(Path(m.filename).name[:8], "%Y%m%d").date()
                check(d not in output, "duplicate US date")
                output[d] = z.read(m)
    check(len(output) == 6196, "early member count")
    return output


def minute(v):
    return v.strftime("%Y-%m-%dT%H:%M:59Z")


def numeric(v):
    return int(v) if v.isdigit() and 0 < int(v) < 999 else None


def event(group, d, key):
    return dict(
        group=group,
        day=str(d),
        key=key,
        stamp="",
        second="",
        x="",
        f1="",
        f2="",
        f3="",
        status="ready",
        table_check="",
        table_issue="",
    )


def fill(r, x, values):
    r.update(x=x, f1=values[0], f2=values[1], f3=values[2])
    return r


def fail(r, status):
    r["status"] = status
    return r


def rsga(day, blob):
    r = event("N96", day, sha(blob))
    t = blob.decode("latin1").upper()
    if re.search(
        r"\b(?:CORRECT\w*|RE[- ]?ISSUE\w*|AMEND\w*|REVIS\w*|UPDATE\w*)\b", t.split("IA.")[0][:450]
    ):
        return fail(r, "revision")
    a = re.search(r"(?m)^:ISSUED:\s*(\d{4}\s+\w+\s+\d+\s+\d{4})\s+UTC", t)
    b = re.search(r"SDF\s+NUMBER\s+\d+\s+ISSUED\s+AT\s+(\d{4})Z\s+ON\s+(\d+\s+[A-Z]{3}\s+\d{4})", t)
    try:
        s = datetime.strptime(a[1], "%Y %b %d %H%M")
        h = datetime.strptime(b[2] + " " + b[1], "%d %b %Y %H%M")
    except (ValueError, TypeError):
        return fail(r, "header")
    r.update(stamp=minute(s), second=minute(h))
    if not (s.date() == h.date() == day and 20 <= min(s, h).hour and max(s, h).hour < 23):
        return fail(r, "clock")
    m = re.search(
        r"(?m)^IV\.\s+PENTICTON\s+10\.7\s*CM\s+FLUX\s+OBSERVED\s+(\d+\s+\w+)\s+(\d{2,3})\s+PREDICTED\s+(\d+\s+\w+)\s*-\s*(\d+\s+\w+)\s+(\d{2,3})/(\d{2,3})/(\d{2,3})\s*$",
        t,
    )
    if not m:
        return fail(r, "flux")

    def norm(q):
        return " ".join(re.sub(r"\b0(\d)\b", r"\1", q).split()).upper()

    if any(
        norm(m[k]) != norm((day + i * DAY).strftime("%d %b")) for k, i in [(1, 0), (3, 1), (4, 3)]
    ):
        return fail(r, "dates")
    values = [numeric(m[j]) for j in (2, 5, 6, 7)]
    if not all(values):
        return fail(r, "sentinel")
    return fill(r, values[0], values[1:])


def legacy(base):
    # Exactly the frozen inputs. A later archive stamp can admit a past reading
    # to subsequent decisions without making it current on its original date.
    with zipfile.ZipFile(base / "SpaceWx-Bench-Action.zip") as z:
        earlier = data_rows(z.read("data/earlier.csv"))
        inp = z.read("data/inputs.zip")
    with zipfile.ZipFile(io.BytesIO(inp)) as z:
        docs = {a["doc"]: a for a in data_rows(z.read("documents.csv")) if a["kind"] == "RSGA"}
        vals = defaultdict(dict)
        for v in data_rows(z.read("values.csv")):
            if v["doc"] in docs and docs[v["doc"]]["status"] == "ready" and numeric(v["flux"]):
                d = ISO(docs[v["doc"]]["origin"])
                n = int(v["position"])
                check(
                    ISO(v["date"]) == d + n * DAY and n in (1, 2, 3) and n not in vals[v["doc"]],
                    "N24 date",
                )
                vals[v["doc"]][n] = int(v["flux"])
        report = data_rows(z.read("report.csv"))
        truth = data_rows(z.read("daily.csv"))
    rows = []
    for old in earlier:
        if old["status"] == "ready":
            r = event("N15", old["date"], old["doc"])
            r["stamp"] = old["issue"][:17] + "59Z"
            rows.append(fill(r, int(old["x"]), list(map(int, old["forecast"].split("/")))))
    for a in report:
        meta = docs[a["doc"]]
        if meta["status"] != a["status"] or a["status"] != "ready":
            continue
        r = event("N24", a["date"], meta["sha256"])
        r.update(stamp=meta["issued_utc"][:17] + "59Z", second=meta["archive_utc"])
        check(
            a["date"] == meta["origin"]
            and max(r["stamp"], r["second"]) == a["release"] == meta["eligible_utc"] <= LIMIT,
            "N24 issue",
        )
        rows.append(fill(r, int(a["flux"]), [vals[a["doc"]].get(k, "") for k in (1, 2, 3)]))
    check(len(rows) == 3617 + 1363, "historical control counts")
    return rows, truth


def labels(base, truth):
    values = {}
    for year in range(1996, 2013):
        fname = f"{year}_DSD.txt"
        for line in (base / "pre" / fname).read_text("latin1").splitlines():
            if not line or not line[0].isdigit():
                continue
            fields = line.split()
            d = datetime.strptime(
                " ".join(fields[:3]), "%d %b %y" if year == 1996 else "%Y %m %d"
            ).date()
            check(d.year == year and d not in values, "early DSD")
            values[d] = (numeric(fields[3]) or "", fname, "retrospective")
    for r in truth:
        if r["primary"] != "1" or r["eligible_utc"] >= LIMIT:
            continue
        d = ISO(r["date"])
        check(
            d not in values
            and r["eligible_utc"]
            == max(r["modified_utc"], r["issue_upper_utc"])
            > str(d) + "T20:00:00Z",
            "new DSD",
        )
        values[d] = (int(r["flux"]), r["source"], r["eligible_utc"])
    check(set(values) == set(days("1996-01-01", "2026-09-30")), "DSD calendar")
    check([str(d) for d, (v, _, _) in values.items() if not v] == ["1996-02-22"], "DSD omissions")
    return [dict(day=d, flux=v, source=f, version=h) for d, (v, f, h) in sorted(values.items())]


def lookup(base):
    def jd(num):
        return datetime(1970, 1, 1) + timedelta(seconds=round((float(num) - 2440587.5) * 86400))

    result = defaultdict(dict)
    for r in data_rows((base / "pre/sidc_202609.csv").read_bytes()):
        d = jd(r["forecast_date"]).date()
        target = jd(r["start_time"]).date()
        check(
            r["granule_uid"].startswith(f"f107_{d}_start_{target}T") and target not in result[d],
            "table index",
        )
        result[d][target] = (int(float(r["f107_flux"])), jd(r["issue_time"]))
    check(len(result) == 9208, "SIDC table")
    return result


def ursigram(text, db):
    s = datetime.strptime(
        text.splitlines()[0].split(" :Product:")[0].strip(), ":Issued: %Y %b %d %H%M UTC"
    )
    d = s.date()
    r = event("B", d, sha(text.encode("latin1")))
    r["stamp"] = minute(s)

    def parse(v, fmt="%d %b %Y"):
        return datetime.strptime(" ".join(v.split()), fmt)

    headers = re.findall(r"(?mi)^SIDC SOLAR BULLETIN +(.+)$", text)
    if not headers or any(not re.fullmatch(r".+, +\d{4}UT *", a) for a in headers):
        return fail(r, "internal_format")
    try:
        inside = [parse(a, "%d %b %Y, %H%MUT") for a in headers]
    except ValueError:
        return fail(r, "internal_format")
    if any(item.date() != d for item in inside):
        return fail(r, "internal_date")
    r["second"] = minute(max(inside))
    rows = re.findall(r"(?mi)^PREDICTIONS FOR +(.+?) +10CM FLUX: +(\d+) */", text)
    try:
        pred = {(parse(day).date(), numeric(val)) for day, val in rows}
    except ValueError:
        return fail(r, "target_format")
    if (
        len(rows) != 3 * len(inside)
        or len(pred) != 3
        or {k for k, v in pred} != {d + j * DAY for j in range(3)}
    ):
        return fail(r, "target_set")
    v = [dict(pred)[d + j * DAY] for j in range(3)]
    if not all(v):
        return fail(r, "forecast_missing")
    g = db.get(d, {})
    stamps = {when for value, when in g.values()}
    if set(g) != {day for day, val in pred}:
        r["table_check"] = "dates"
    elif {k: a[0] for k, a in g.items()} != dict(pred):
        r["table_check"] = "values"
    elif len(stamps) != 1:
        r["table_check"] = "mixed"
    else:
        r["table_check"] = "aligned"
        r["table_issue"] = next(iter(stamps)).isoformat() + "Z"
    blocks = re.split("(?mi)^SOLAR INDICES FOR +", text)[1:]
    previous = set()
    for block in blocks:
        try:
            day = parse(block.splitlines()[0]).date()
        except ValueError:
            continue
        if day == d - DAY:
            a = re.search(r"(?mi)^10CM SOLAR FLUX +: +(\S+)", block)
            previous.add(numeric(a[1]) if a else None)
    if len(previous) != 1 or None in previous:
        return fail(r, "observation")
    return fill(r, previous.pop(), v)


def belgium(base):
    db = lookup(base)
    rows = []
    for p in sorted((base / "sidc").glob("*.txt")):
        chunks = re.split(rb"(?m)(?=^:Issued: )", p.read_bytes())
        for block in chunks:
            if not block.strip():
                continue
            r = ursigram(block.decode("latin1"), db)
            check("2001-06-01" <= r["day"] <= "2026-09-30", "B range")
            rows.append(r)
    check(len(rows) == 9212, "SIDC archive")
    return rows


def iem(base):
    rows = []
    count = Counter()
    for name, code in [("DAYPRE", "FXXX04"), ("3HRCON", "FOUS04")]:
        for path in sorted((base / "iem").glob(name + "*.zip")):
            with zipfile.ZipFile(path) as z:
                for m in z.infolist():
                    raw = z.read(m)
                    text = raw.decode("latin1")
                    time = datetime.strptime(m.filename, name + "_%Y%m%d%H%M.txt")
                    check(
                        re.search(code + r" KWNP (\d{6})", text)[1] == time.strftime("%d%H%M"),
                        "IEM time",
                    )
                    printed = datetime.strptime(
                        re.search(r":Issued: (.+?) UT", text)[1], "%Y %b %d %H%M"
                    )
                    d = time.date()
                    count[name] += 1
                    if not (
                        "2023-12-29" <= str(d) <= "2026-09-29"
                        and printed.date() == d
                        and max(time, printed).hour < 23
                    ):
                        continue
                    r = event(name, d, sha(raw))
                    r.update(stamp=minute(time), second=minute(printed))
                    if name == "DAYPRE":
                        labels = re.search(r":Prediction_dates:.*", text)[0]
                        targets = [
                            datetime.strptime(v, "%Y %b %d").date()
                            for v in re.findall(r"\d{4} \w{3} \d{2}", labels)
                        ]
                        if targets != [d + n * DAY for n in (1, 2, 3)]:
                            continue
                        values = [
                            int(v)
                            for v in text.split(":10cm_flux:")[1].strip().splitlines()[0].split()
                        ]
                        check(len(values) == 3 and min(values) >= 0, "IEM forecast row")
                        fill(r, "", values)
                    else:
                        a = re.search(
                            r"(?i)indices for (\d+ \w+) follow\.\s+Solar flux\s+(\d+)\s", text
                        )
                        if (
                            not a
                            or a[1].lower() != d.strftime("%d %B").lower()
                            or not numeric(a[2])
                        ):
                            continue
                        r["x"] = numeric(a[2])
                    rows.append(r)
    check(count == {"3HRCON": 7868, "DAYPRE": 987}, "IEM members")
    for day in ["2025-02-07", "2026-08-22"]:
        path = base / "iem" / (day.replace("-", "") + "daypre.txt")
        data = path.read_text("latin1")
        values = list(map(int, data.split(":10cm_flux:")[1].strip().splitlines()[0].split()))
        found = [r for r in rows if r["group"] == "DAYPRE" and r["day"] == day]
        check(
            len(found) == 1 and values == [found[0][f"f{i}"] for i in range(1, 4)],
            "NCEI channel check",
        )
    return rows


def build(base, out):
    identity()
    spec = json.loads((HERE / "archives.json").read_bytes())
    from archive_id import match

    print("Versions:", match(base))
    for prefix, pattern in [("sidc", "*.txt"), ("iem", "*.zip")]:
        check(
            all(prefix + "/" + p.name in spec for p in (base / prefix).glob(pattern)),
            "unexpected source",
        )
    control, truth = legacy(base)
    early = [rsga(d, q) for d, q in sorted(zenodo(base).items())]
    be = belgium(base)
    side = iem(base)
    events = sorted(
        early + be + control + side,
        key=lambda r: (r["group"], r["day"], r["stamp"], r["second"], r["key"]),
    )
    stats = {
        s: dict(Counter(r["status"] for r in events if r["group"] == s))
        for s in sorted({r["group"] for r in events})
    }
    stats["comparison"] = dict(Counter(r["table_check"] or "unchecked" for r in be))
    out.mkdir(parents=True, exist_ok=False)
    payload = {
        "events.csv": table(events),
        "target.csv": table(labels(base, truth)),
        "screen.json": encode(stats),
        "CREDIT.txt": (CREDIT + "\n").encode(),
    }
    digests = archive(out / "inputs.zip", payload)
    dump(out / "inputs.json", digests)
    print(json.dumps(stats, sort_keys=True))
    return digests


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("out", type=Path)
    args = parser.parse_args()
    check(
        build(args.source, args.out) == json.loads((HERE / "inputs.json").read_bytes()),
        "different derived material",
    )
