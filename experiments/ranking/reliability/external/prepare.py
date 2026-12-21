from pathlib import Path
import csv, zipfile, json, io, hashlib, sys, math
from datetime import datetime, date, timedelta as td
from collections import Counter, defaultdict


def dump(p, rows):
    with open(p, "w", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def days(y):
    return [
        date(y, 1, 1) + td(i) for i in range((date(y + 1, 1, 1) - date(y, 1, 1)).days)
    ]


def hours(t):
    if t.weekday() == 6 and t.month == 3 and 8 <= t.day <= 14:
        return 23
    if t.weekday() == 6 and t.month == 11 and 1 <= t.day <= 7:
        return 25
    return 24


def validhrs(t, ts):
    ex = Counter(range(24))
    ex[1] += int(hours(t) == 25)
    ex[2] -= int(hours(t) == 23)
    return Counter(ts) == ex


def NY():
    zones = set(
        "CAPITL,CENTRL,DUNWOD,GENESE,HUD VL,LONGIL,MHK VL,MILLWD,N.Y.C.,NORTH,WEST".split(
            ","
        )
    )
    meta = []
    for y in range(2007, 2016):
        mod = []
        fc = {}
        truth = {}
        seen = set()
        for m in range(1, 13):
            for typ in ["isolf", "palIntegrated"]:
                p = Path("ny") / typ / f"{y}{m:02d}01{typ}_csv.zip"
                a = next(item for item in json.loads((Path(__file__).parent/'sources/ny.json').read_bytes()) if item['key']==p.relative_to('ny').as_posix())
                meta.append(a)
                assert (
                    hashlib.sha256(p.read_bytes()).hexdigest() == a["sha256"]
                    and a["last"] < "2026-12-17T16:21:33+00:00"
                )
                mod.append(a["last"])
                with zipfile.ZipFile(p) as z:
                    for n in z.namelist():
                        assert n not in seen
                        seen.add(n)
                        t = datetime.strptime(n[:8], "%Y%m%d").date()
                        assert t.year == y and t.month == m and n[8:] == typ + ".csv", n
                        b = csv.reader(io.StringIO(z.read(n).decode("utf-8-sig")))
                        header = next(b)
                        if typ == "isolf":
                            assert header[-1].upper() == "NYISO"
                            agg = defaultdict(list)
                            for r in b:
                                if (
                                    not r
                                    or not r[-1]
                                    or r[-1].strip().lower() == "null"
                                ):
                                    continue
                                s = r[0]
                                d = date(int(s[6:10]), int(s[:2]), int(s[3:5]))
                                agg[d].append((int(s[11:13]), float(r[-1])))
                            for d, items in agg.items():
                                if (
                                    validhrs(d, [i[0] for i in items])
                                    and min(i[1] for i in items) > 0
                                ):
                                    fc[t, d] = max(i[1] for i in items)
                        else:
                            hh = defaultdict(dict)
                            ambiguous = False
                            for r in b:
                                if not r or not r[4] or r[4].strip().lower() == "null":
                                    continue
                                assert r[0][:10] == t.strftime("%m/%d/%Y")
                                k = (int(r[0][11:13]), r[1])
                                if r[2] in hh[k]:
                                    ambiguous = True
                                    continue
                                hh[k][r[2]] = float(r[4])
                            if (
                                not ambiguous
                                and validhrs(t, [i[0] for i in hh])
                                and all(
                                    set(d) == zones and min(d.values()) > 0
                                    for d in hh.values()
                                )
                            ):
                                truth[t] = max(
                                    math.fsum(d.values()) for d in hh.values()
                                )
        rows = []
        c = Counter()
        for t in days(y):
            for lead in (0, 1, 2):
                u = t + td(lead)
                values = [fc.get((t - td(i), u)) for i in range(3)]
                if u.year != y or (t - td(2)).year != y:
                    c["edge"] += 1
                elif values[0] == None:
                    c["current"] += 1
                elif None in values:
                    c["older"] += 1
                elif u not in truth:
                    c["verification"] += 1
                else:
                    rows.append(
                        dict(
                            year=y,
                            lane="ny",
                            pos=t.toordinal(),
                            id=t.isoformat(),
                            lead=lead,
                            target=u.isoformat(),
                            y=truth[u],
                            x0=values[0],
                            x1=values[1],
                            x2=values[2],
                        )
                    )
        yield y, rows, c, max(mod), len(seen)
    Path("ny.json").write_text(json.dumps(meta, indent=1))


def EP():
    meta = json.loads(Path("nhc.json").read_bytes())
    ok = {"HU", "TS", "TD", "SS", "SD"}
    fc = defaultdict(set)
    bt = defaultdict(set)
    for r in csv.DictReader(open("tracks.csv")):
        key = r["file"]
        t = datetime.strptime(r["date"], "%Y%m%d%H")
        s = key[6:14]
        if key[5] == "a":
            fc[s, t, int(r["lead"])].add(int(r["wind"]))
        else:
            bt[s, t].add((int(r["wind"]), r["state"]))

    def best(s, t):
        v = bt.get((s, t), set())
        if len(v) == 1:
            k, typ = next(iter(v))
            if typ in ok:
                return k

    def wind(s, t, h):
        v = fc.get((s, t, h), set())
        if len(v) == 1:
            return next(iter(v))

    for y in range(2016, 2025):
        c = Counter()
        rows = []
        mod = [m for k, m, _ in meta if k.startswith(str(y))]
        for s, t in sorted(set((s, t) for s, t, h in fc if s.endswith(str(y)))):
            for lead in (12, 24):
                u = t + td(hours=lead)
                val = [wind(s, t - td(hours=12 * i), lead + 12 * i) for i in range(3)]
                if (t - td(hours=24)).year != y or u.year != y:
                    c["edge"] += 1
                elif val[0] is None:
                    c["current"] += 1
                elif None in val:
                    c["older"] += 1
                elif best(s, u) == None or best(s, t) == None:
                    c["verification"] += 1
                else:
                    rows.append(
                        dict(
                            year=y,
                            lane=s + "_" + str(t.hour % 12),
                            pos=t.toordinal() * 2 + t.hour // 12,
                            id=s + "_" + t.strftime("%Y%m%d%H"),
                            lead=lead,
                            target=u.strftime("%Y%m%d%H"),
                            y=best(s, u),
                            x0=val[0],
                            x1=val[1],
                            x2=val[2],
                        )
                    )
        yield y, rows, c, max(mod), len(mod)


if __name__ == "__main__":
    for name in sys.argv[1:]:
        data = []
        audit = []
        for y, rows, c, mod, n in globals()[name]():
            data += rows
            audit.append(
                dict(
                    year=y,
                    source_files=n,
                    opportunities=len(rows) + sum(c.values()),
                    edge=c["edge"],
                    current=c["current"],
                    older=c["older"],
                    verification=c["verification"],
                    used=len(rows),
                    last=mod,
                )
            )
        dump(name + ".csv", data)
        dump(name + "-coverage.csv", audit)
        print(name, len(data), audit[0], audit[-1])
