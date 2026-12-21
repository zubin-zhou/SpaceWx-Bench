"""Independent observations and source headers. No import from the producer."""

import csv
import hashlib
import io
import json
import re
import sys
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

HOME = Path(__file__).resolve().parent
D = timedelta(days=1)


def digest(x):
    return hashlib.sha256(x).hexdigest()


def read(z, k):
    return list(csv.DictReader(io.TextIOWrapper(z.open(k), encoding="utf8")))


def early(root, rows, labels):
    # Reassemble the requested intervals against the archived central directory.
    stream = bytearray(54538100)
    for path in (root / "pre").iterdir():
        if path.name.startswith("slice-") or path.name == "zen-end":
            b = path.read_bytes()
            start = int(path.name[6:]) if path.name.startswith("slice-") else len(stream) - len(b)
            stream[start : start + len(b)] = b
    table = {r["day"]: r for r in rows}
    assert len(table) == len(rows) == 6196
    accepted = 0
    checked = set()
    with zipfile.ZipFile(io.BytesIO(stream)) as z:
        for entry in z.infolist():
            k = Path(entry.filename).name
            if not re.fullmatch(r"(199[6-9]|200\d|201[012])\d{4}RSGA.txt", k, re.I):
                continue
            data = z.read(entry)
            d = date(int(k[:4]), int(k[4:6]), int(k[6:8]))
            r = table[d.isoformat()]
            assert d not in checked and r["key"] == digest(data)
            checked.add(d)
            if r["status"] != "ready":
                continue
            parts = " ".join(data.decode("latin1").upper().split())
            first = parts.split(":ISSUED: ")[1].split(" UTC")[0]
            printed = datetime.strptime(first, "%Y %b %d %H%M")
            head = parts.split("SDF NUMBER ")[1].split("ISSUED AT ")[1]
            other = datetime.strptime(" ".join(head.split()[:5]), "%H%MZ ON %d %b %Y")
            for ts, field in [(printed, "stamp"), (other, "second")]:
                assert (
                    ts.date() == d
                    and 20 <= ts.hour < 23
                    and ts.replace(second=59).isoformat() + "Z" == r[field]
                )
            fields = parts.split("IV. PENTICTON")[1].split("FLUX OBSERVED ")[1]
            obs, fore = fields.split(" PREDICTED ", 1)
            day1, mo1, flux = obs.split()
            head, tail = fore.split("-", 1)
            left = head.strip().split()
            right = tail.strip().split()
            assert (int(day1), mo1) == (d.day, d.strftime("%b").upper())
            assert [(int(p[0]), p[1]) for p in [left, right]] == [
                ((d + i * D).day, (d + i * D).strftime("%b").upper()) for i in (1, 3)
            ]
            values = list(map(int, [flux] + right[2].split("/")))
            assert values == [int(r[q]) for q in ["x", "f1", "f2", "f3"]]
            accepted += 1
    assert len(checked) == len(rows) and accepted == 6078
    days = 0
    for yr in range(1996, 2013):
        file = root / "pre" / f"{yr}_DSD.txt"
        for t in file.read_text("latin1").splitlines():
            if not t[:1].isdigit():
                continue
            p = t.split()
            d = (
                datetime.strptime(" ".join(p[:3]), "%d %b %y").date()
                if yr == 1996
                else date(*map(int, p[:3]))
            )
            value = labels[str(d)]
            assert (not value and str(d) == "1996-02-22") or int(value) == int(p[3])
            days += 1
    assert days == 6210
    return dict(members=len(checked), accepted=accepted, early_dsd=days)


def sidc(root, rows):
    # Use the textual granule key for the three dates, not forecast_date.
    db = defaultdict(dict)
    with (root / "pre/sidc_202609.csv").open() as f:
        for v in csv.DictReader(f):
            _, k, _, timestamp = v["granule_uid"].split("_")
            start = timestamp[:10]
            assert start not in db[k]
            jd = float(v["issue_time"])
            issue = datetime(2000, 1, 1, 12) + timedelta(seconds=round(86400 * (jd - 2451545)))
            db[k][start] = (int(float(v["f107_flux"])), issue.isoformat() + "Z")
    assert len(db) == 9208
    index = {r["key"]: r for r in rows}
    assert len(index) == len(rows)
    seen = set()
    approved = 0
    reject = Counter()
    missing = Counter()
    for path in (root / "sidc").glob("*.txt"):
        data = path.read_bytes()
        # Line-based decoding, no reuse of the production patterns.
        records = data.split(b":Issued: ")
        assert not records[0].strip()
        for src in records[1:]:
            uid = digest(b":Issued: " + src)
            r = index[uid]
            assert uid not in seen
            seen.add(uid)
            body = src.decode("latin1").splitlines()
            tm = datetime.strptime(" ".join(body[0].split()[:4]), "%Y %b %d %H%M")
            d = tm.date()
            assert str(d) == r["day"] and tm.replace(second=59).isoformat() + "Z" == r["stamp"]
            clocks = [
                line[20:].strip()
                for line in body
                if line.upper().startswith("SIDC SOLAR BULLETIN ")
            ]
            if not all(len(k.split()[-1]) == 6 for k in clocks):
                assert r["status"] == "internal_format"
                reject[r["status"]] += 1
                continue
            stamps = [datetime.strptime(v, "%d %b %Y, %H%MUT") for v in clocks]
            if any(u.date() != d for u in stamps):
                assert r["status"] == "internal_date"
                reject[r["status"]] += 1
                continue
            assert max(stamps).replace(second=59).isoformat() + "Z" == r["second"]
            vectors = set()
            readings = set()
            latest = None
            for line in body:
                if line.startswith("PREDICTIONS FOR "):
                    a, b = line[16:].split("10CM FLUX:")
                    vectors.add(
                        (datetime.strptime(a.strip(), "%d %b %Y").date(), int(b.split("/")[0]))
                    )
                if line.startswith("SOLAR INDICES FOR "):
                    try:
                        latest = datetime.strptime(line[18:].strip(), "%d %b %Y").date()
                    except ValueError:
                        latest = None
                if line.startswith("10CM SOLAR FLUX") and latest == d - D:
                    v = line.split(":")[-1].strip()
                    readings.add(int(v) if v.isdigit() and 0 < int(v) < 999 else None)
            if {p for p, n in vectors} != {d, d + D, d + 2 * D} or len(vectors) != 3:
                assert r["status"] == "target_set"
                reject[r["status"]] += 1
                continue
            from_table = db[str(d)]
            expected = {str(k): v for k, v in vectors}
            ts = set(q[1] for q in from_table.values())
            state = (
                "dates"
                if set(expected) != set(from_table)
                else "values"
                if any(expected[k] != q[0] for k, q in from_table.items())
                else "mixed"
                if len(ts) > 1
                else "aligned"
            )
            assert state == r["table_check"] and (state != "aligned" or ts == {r["table_issue"]})
            if len(readings) != 1 or None in readings:
                assert r["status"] == "observation"
                fields = [
                    line.split(":")[-1].strip()
                    for line in body
                    if line.startswith("10CM SOLAR FLUX")
                ]
                if fields == ["///"]:
                    missing["sentinel"] += 1
                elif not fields:
                    missing["absent"] += 1
                else:
                    assert latest == date(2007, 10, 29) and latest < d - D and fields == ["067"]
                    missing["stale"] += 1
                reject[r["status"]] += 1
                continue
            assert r["status"] == "ready" and {int(r["x"])} == readings
            assert [int(r["f" + str(n)]) for n in (1, 2, 3)] == [v for u, v in sorted(vectors)]
            approved += 1
    assert seen == set(index) and approved == 8956
    assert missing == {"sentinel": 245, "absent": 4, "stale": 2}
    return dict(
        records=len(seen),
        accepted=approved,
        rejected=dict(reject),
        observation_details=dict(missing),
        table_days=len(db),
    )


def products(root, store):
    n = Counter()
    for code, name in [("FOUS04", "3HRCON"), ("FXXX04", "DAYPRE")]:
        found = {}
        for path in (root / "iem").glob(name + "*.zip"):
            with zipfile.ZipFile(path) as z:
                for m in z.infolist():
                    info = z.read(m)
                    text = info.decode("latin1").replace("\r", "")
                    wmo = text.split(code + " KWNP ")[1][:6]
                    when = datetime.strptime(m.filename.split("_")[1][:6] + wmo, "%Y%m%d%H%M")
                    printed = datetime.strptime(
                        text.split(":Issued: ")[1].split(" UTC")[0], "%Y %b %d %H%M"
                    )
                    d = when.date()
                    if (
                        not "2023-12-29" <= str(d) <= "2026-09-29"
                        or printed.date() != d
                        or max(when, printed).hour >= 23
                    ):
                        continue
                    if name == "3HRCON":
                        if "indices for " + d.strftime("%d %B") + " follow." not in text:
                            continue
                        v = text.split("Solar flux ")[1].split()[0]
                        if not v.isdigit() or int(v) <= 0:
                            continue
                        fields = (int(v),)
                    else:
                        targets = " ".join(
                            text.split(":Prediction_dates:")[1].splitlines()[0].split()
                        )
                        if targets != " ".join((d + i * D).strftime("%Y %b %d") for i in (1, 2, 3)):
                            continue
                        lines = text.splitlines()
                        fields = tuple(map(int, lines[lines.index(":10cm_flux:") + 1].split()))
                    key = digest(info)
                    assert key not in found
                    found[key] = (
                        str(d),
                        when.replace(second=59).isoformat() + "Z",
                        printed.replace(second=59).isoformat() + "Z",
                        fields,
                    )
        for r in store[name]:
            fields = (
                (int(r["x"]),)
                if name == "3HRCON"
                else tuple(int(r["f" + str(k)]) for k in (1, 2, 3))
            )
            assert found.pop(r["key"]) == (r["day"], r["stamp"], r["second"], fields)
            n[name] += 1
        assert not found
    return dict(n)


def main(root):
    if not __debug__:
        raise RuntimeError("Assertions required")
    reference = json.loads((HOME / "canonical.json").read_bytes())
    for k, m in json.loads((HOME / "archives.json").read_bytes()).items():
        blob = (root / k).read_bytes()
        if digest(blob) == m["sha256"]:
            continue
        if k.startswith("iem/") and k.endswith(".zip"):
            with zipfile.ZipFile(io.BytesIO(blob)) as container:
                assert sum(a.file_size for a in container.infolist()) <= 30000000
                fingerprints = [
                    [a.filename, digest(container.read(a))] for a in container.infolist()
                ]
                payload = json.dumps(sorted(fingerprints), separators=(",", ":")).encode()
        elif k == "pre/sidc_202609.csv":
            header, *records = blob.splitlines()
            payload = b"\n".join([header] + sorted(records))
        else:
            raise ValueError("Changed bytes " + k)
        assert digest(payload) == reference[k], k
    groups = defaultdict(list)
    with zipfile.ZipFile(HOME / "inputs.zip") as z:
        for r in read(z, "events.csv"):
            groups[r["group"]].append(r)
        labels = {r["day"]: r["flux"] for r in read(z, "target.csv")}
    z = zipfile.ZipFile(root / "SpaceWx-Bench-Action.zip")
    with zipfile.ZipFile(io.BytesIO(z.read("data/inputs.zip"))) as p:
        compare = {r["date"]: r["flux"] for r in read(p, "daily.csv") if r["primary"] == "1"}
        assert compare == {k: v for k, v in labels.items() if k >= "2013-01-01"}
    return dict(
        noaa=early(root, groups["N96"], labels),
        sidc=sidc(root, groups["B"]),
        iem=products(root, groups),
        additional_dsd=len(compare),
    )


if __name__ == "__main__":
    print(json.dumps(main(Path(sys.argv[1])), indent=2, sort_keys=True))
