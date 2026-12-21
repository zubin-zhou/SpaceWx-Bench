"""Independent byte-level validation of all edition rows and simultaneous groups. No network."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime, timedelta
import csv
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def check(ok, where):
    if not ok:
        raise ValueError(where)


def stamp(d):
    return d.isoformat(timespec="seconds") + "Z"


def packet(info, blob):
    h = sha256(blob).hexdigest()
    raw = blob.decode("ascii").replace("\r", "")
    clock = datetime.fromisoformat(info.filename[7:15] + "T" + info.filename[15:19])
    pil = info.filename[:6]
    number = {"DAYDSF": "01", "DAYPRE": "04"}[pil]
    check(
        re.search(
            r"^FXXX" + number + " KWNP " + clock.strftime("%d%H%M") + "\n" + pil + r"\s*\n",
            raw,
            re.M,
        ),
        h,
    )
    (header,) = re.findall(r"^:Product: +(.+)$", raw, re.M)
    check(header.endswith(pil.lower() + ".txt"), h)
    ((year, month, day, time),) = re.findall(
        r"^:Issued:\s*(\d{4})\s+([A-Za-z]+)\s+(\d+)\s+(\d{4}) UTC\s*$", raw, re.M
    )
    printed = datetime(int(year), MONTHS.index(month) + 1, int(day), int(time[:2]), int(time[2:]))
    nominal = printed.replace(hour=22, minute=0)
    window = [(nominal + timedelta(days=i)) for i in (1, 2, 3)]
    if pil == "DAYDSF":
        match = re.search(r"Event probabilities (.+)\nClass M +[\d/]+\nClass X +([\d/]+)\n", raw)
        a = re.search(r"^Predicted +Afr/Ap +(.{13}) +([0-9/-]+)$", raw, re.M)
        check(bool(match) == bool(a), h)
        if match:
            left, right = window[0], window[-1]
            expected = (
                f"{left.day:02d} {MONTHS[left.month - 1]}-{right.day:02d} {MONTHS[right.month - 1]}"
            )
            check(a[1] == match[1] == expected, h)
            x = list(map(int, match[2].split("/")))
            ap = [int(i[i.index("/") + 1 :]) for i in a[2].split("-")]
        else:
            check("Class X " not in raw and "Predicted Afr/Ap" not in raw, h)
            x = ap = None
    else:
        raw = raw.replace("_", "")
        (dates,) = re.findall(r"^:Predictiondates: +(.+)$", raw, re.M)
        given = dates.split()
        check(len(given) == 9, h)
        for i, d in enumerate(window):
            y, m, dd = given[3 * i : 3 * i + 3]
            check((int(y), m, int(dd)) == (d.year, MONTHS[d.month - 1], d.day), h)
        whole = raw.split(":WholeDiskFlareProb:\n")[1].split("\n#")[0]
        (xx,) = re.findall(r"^ClassX +(.+)$", whole, re.M)
        (aa,) = re.findall(r"^APlanetary +(.+)$", raw, re.M)
        x = list(map(int, xx.split()))
        ap = list(map(int, aa.split()))
    return dict(
        member=info.filename,
        product=pil,
        sha256=h,
        issued_utc=stamp(printed),
        nominal_utc=stamp(nominal),
        wmo_utc=stamp(clock),
        x=x,
        ap=ap,
    )


def run(folder, out):
    raw = defaultdict(list)
    counts = Counter()
    files = json.loads((HERE / "sources.json").read_bytes())
    check(len(files) == 28, "Years")
    for name, rows in files.items():
        expected = Counter(map(tuple, rows))
        with ZipFile(folder / name) as z:
            for obj in z.infolist():
                check(obj.file_size < 100000, "Length")
                p = packet(obj, z.read(obj))
                code = p["member"], p["sha256"]
                expected[code] -= 1
                counts[code] += 1
                check(expected[code] >= 0, "Unexpected member")
                raw[(*code, counts[code])].append(p)
        check(not any(expected.values()), "Missing member")
    groups = defaultdict(list)
    checks = Counter()
    with (HERE / "editions.csv").open(encoding="utf8", newline="") as f:
        for r in csv.DictReader(f):
            (data,) = raw.pop((r["member"], r["sha256"], int(r["occurrence"])))
            check(all(data[k] == r[k] for k in data if k not in ("ap", "x")), "Metadata")
            checks["packets"] += 1
            checks["earlier_wmo"] += r["wmo_utc"] < r["issued_utc"]
            for k in ("x", "ap"):
                numbers = [r[k + str(i)] for i in (1, 2, 3)]
                values = data[k]
                if values is None:
                    check(numbers == [""] * 3 and r["state_" + k] == "absent", "Missing field")
                    checks[k + "_absent"] += 1
                else:
                    check(list(map(int, numbers)) == values, "Edition field")
                    checks[k + "_numbers"] += 3
                    stamp_key = (
                        max(r["issued_utc"], r["wmo_utc"]),
                        r["wmo_utc"],
                        r["issued_utc"],
                        r["sha256"],
                        int(r["occurrence"]),
                    )
                    groups[r["product"], r["nominal_utc"], k].append(
                        (stamp_key, r["state_" + k], tuple(values))
                    )
    check(not raw and checks["packets"] == 10318, "Incomplete packets")
    for (product, _, k), group in groups.items():
        first, rest = sorted(group)[0], sorted(group)[1:]
        check(len(set(row[2] for row in group if row[0][0] == first[0][0])) == 1, "Contested tie")
        check(first[1] == "first", "First copy")
        checks[product + "_" + k] += 1
        for _, status, values in rest:
            check(status == ("repeat" if values == first[2] else "revision"), "Other copy")
            checks[k + "_" + status] += 1
    report = dict(
        status="passed",
        checks=dict(checks),
        editions=sha256((HERE / "editions.csv").read_bytes()).hexdigest(),
    )
    with out.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(report, indent=2) + "\n")
    print(report)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    run(a.cache, a.out)
