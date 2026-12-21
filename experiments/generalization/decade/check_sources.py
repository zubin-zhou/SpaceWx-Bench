"""Optional second reader for the private raw caches. Standard library, no scoring or network."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
HOURS = [f"{h:02d}-{(h + 3) % 24:02d}UT" for h in range(0, 24, 3)]
STOP = "2026-12-13T15:09:54Z"


def require(ok, tag):
    if not ok:
        raise ValueError(tag)


def table(path):
    with path.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


def iso(t):
    return t.isoformat() + "Z"


def get_date(t):
    return t.date().isoformat()


def stamp(parts):
    yr, m, day, hhmm = parts
    return datetime(int(yr), MONTHS.index(m) + 1, int(day), int(hhmm[:2]), int(hhmm[2:]))


def messages(dir):
    old = defaultdict(list)
    for r in table(HERE / "messages.csv"):
        old[(r["member"], r["sha256"])].append(r)
    meta = json.loads((HERE / "messages.json").read_bytes())
    count = Counter()
    for file, ids in sorted(meta.items()):
        wanted = Counter(tuple(row) for row in ids)
        with ZipFile(dir / file) as z:
            for item in z.infolist():
                require(item.file_size < 50000, "Text size")
                raw = z.read(item)
                key = (item.filename, sha256(raw).hexdigest())
                require(wanted[key] > 0 and old[key], "Member identity")
                wanted[key] -= 1
                r = old[key].pop()
                lines = [x.split() for x in raw.decode("ascii").splitlines() if x.split()]
                w = datetime.strptime(item.filename, "DAYTDF_%Y%m%d%H%M.txt")
                tx = stamp(lines[4][1:-1])
                require(
                    lines[1] == ["FXXX10", "KWNP", w.strftime("%d%H%M")] and lines[2] == ["DAYTDF"],
                    key,
                )
                require(
                    iso(tx) == r["issued_utc"] and iso(w) == r["wmo_utc"] and iso(w) <= STOP, key
                )
                count["messages"] += 1
                if r["state"] == "clock":
                    require(tx.hour >= 18 and tx.hour * 60 + tx.minute >= 1110, key)
                    continue
                slot = tx.replace(hour=0 if tx.hour * 60 + tx.minute < 390 else 12, minute=30)
                require(r["scheduled_utc"] == iso(slot), key)
                dates = [tx + timedelta(days=j) for j in range(3)]
                names = [[MONTHS[t.month - 1], f"{t.day:02d}"] for t in dates]
                points = {v[0]: i for i, v in enumerate(lines) if v[0] in HOURS}
                require(len(points) == 8, key)
                header = lines[points[HOURS[0]] - 1]
                if header != sum(names, []):
                    require(r["state"] == "kp_date" and not r["day1_h00"], key)
                    count["Kp_date_conflicts"] += 1
                    continue
                for j, h in enumerate(HOURS):
                    cells = [v for v in lines[points[h]][1:] if not v.startswith("(G")]
                    require(len(cells) == 3, key)
                    for k in (1, 2):
                        require(int(r[f"day{k}_h{j * 3:02d}"]) == 3 * int(cells[k]), key)
                        count["Kp_values"] += 1
                (i,) = [
                    i
                    for i, fields in enumerate(lines)
                    if fields[:3] == ["R3", "or", "greater"]
                    and len(fields) == 6
                    and all(value.endswith("%") for value in fields[3:])
                ]
                if lines[i - 2] != sum(names, []):
                    require(r["radio"] == "date" and not r["r3_day1"] and not r["r3_day2"], key)
                    count["radio_date_conflicts"] += 1
                else:
                    for k, value in enumerate(lines[i][-2:], 1):
                        require(int(value.rstrip("%")) == int(r["r3_day" + str(k)]), key)
                        count["R3_values"] += 1
        require(not any(wanted.values()), "Missing file")
    require(not any(old.values()), "Unused messages")
    return count


def verification(folder, kp):
    origin = HERE / "data"
    peaks = {r["flare_id"]: r for r in table(origin / "peaks.csv")}
    reports = {r["date"]: r for r in table(origin / "reports.csv")}
    xras = {(r["date"], int(r["line"])): r for r in table(origin / "xra.csv")}
    checks = Counter()
    source = json.loads((HERE / "sources.json").read_bytes())
    for name, meta in source.items():
        path = folder / name
        raw = path.read_bytes()
        require(
            sha256(raw).hexdigest() == meta["sha256"]
            and len(raw) == meta["bytes"]
            and meta["modified"] <= STOP,
            "Raw file " + name,
        )
        if name.endswith(".csv"):
            for record in table(path):
                row = peaks.pop(record["flare_id"])
                require(
                    row["start_utc"] == record["start_time"].replace(" ", "T") + "Z"
                    and row["peak_utc"] == record["time"].replace(" ", "T") + "Z",
                    name,
                )
                require(
                    row["flare_class"] == record["flare_class"]
                    and row["xrsb_w_m2"] == record["xrsb_irrad"]
                    and row["spacecraft"] == record["xrsb_irrad_source"]
                    and record["peak_saturated"] == "0",
                    name,
                )
                require(bool(record["end_time"]) == bool(int(row["end_recorded"])), name)
                checks["science"] += 1
            continue
        d = datetime.strptime(name[:8], "%Y%m%d")
        report = reports.pop(get_date(d))
        checks["reports"] += 1
        if not raw:
            require(report["status"] == "empty" and report["records"] == "0", name)
            checks["empty"] += 1
            continue
        lines = raw.decode("ascii").splitlines()
        require(
            lines[0].split() == [":Product:", name]
            and lines[2].split()[1:] == d.strftime("%Y %m %d").split(),
            name,
        )
        issued = stamp(lines[1].split()[1:5])
        require(issued > d and iso(issued) <= STOP, name)
        n = 0
        uncertain = False
        for j, line in enumerate(lines, 1):
            if "XRA" not in line.split():
                continue
            row = xras.pop((get_date(d), j))
            n += 1
            require(
                line[43:46] == "XRA"
                and line[:4].strip() == row["event"]
                and line[34:37] == row["station"],
                name,
            )
            a, b = line[10:15].strip(), line[17:22].strip()
            require(
                row["begin"] == a
                and row["maximum"] == b
                and line[48:56].strip() == row["band"] == "1-8A"
                and row["class"] == line[58:66].strip(),
                name,
            )
            valid = all(re.fullmatch(r"(?:[01]\d|2[0-3])[0-5]\d", q) for q in (a, b))
            if valid:
                peak = d + timedelta(days=int(b < a), hours=int(b[:2]), minutes=int(b[2:]))
                require(row["peak_utc"] == iso(peak), name)
            else:
                require(row["peak_utc"] == "", name)
                uncertain = True
            checks["XRA"] += 1
        require(
            n == int(report["records"])
            and report["status"] == ("uncertain_record" if uncertain else "ok"),
            name,
        )
    require(not peaks and not xras and not reports, "Foreign labels")
    obs = {r["target_utc"]: int(r["kp_thirds"]) for r in table(origin / "observations.csv")}
    fields = json.loads((HERE.parent / "dispatch/history.json").read_bytes())["indices"]
    for yr in range(2013, 2023):
        name = f"Kp_def{yr}.wdc"
        b = (kp / name).read_bytes()
        require(sha256(b).hexdigest() == fields[name], name)
        for line in b.decode("ascii").splitlines():
            if not line or line.startswith("#"):
                continue
            date = datetime.strptime("20" + line[:6].replace(" ", "0"), "%Y%m%d")
            for i in range(8):
                k = obs.pop(iso(date + timedelta(hours=i * 3)))
                require(abs(10 * k - 3 * int(line[12 + 2 * i : 14 + 2 * i])) <= 1, name)
                checks["Kp_observations"] += 1
    require(not obs, "Unexpected GFZ hour")
    return checks


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ("iem", "noaa", "kp", "out"):
        p.add_argument(k, type=Path)
    a = p.parse_args()
    result = dict(
        forecasts=messages(a.iem), verification=verification(a.noaa, a.kp), status="passed"
    )
    print(result)
    with a.out.open("x", encoding="utf8", newline="") as f:
        f.write(json.dumps(result, indent=2) + "\n")
