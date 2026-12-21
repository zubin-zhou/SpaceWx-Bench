"""Freeze feasible decisions without opening verification files."""

import argparse
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
LOCK = "3e1eda98830887aae664bdbece5f2c58f1521182dd7e893087113ce91e309dc8"
SOURCES = {
    "vintages/messages.csv": "434f21c5cb2a3c648c80f9a054fa2591671dde2f590a42666ed8888d7f5a273e",
    "radio/data/report.csv": "10c8ef7da92c5d40af79a8ee09a13f9f2df1314464598b421dc2a6a30c89fc8f",
    "radio/data/values.csv": "72197cb7b0cc85b955ad88771ea6e58e93a0587a9c2dbfcfe5c65404c7f4be5d",
    "radio/data/documents.csv": "31eacda892585ed86c58c85af045d3f480ad61febf3a837192ac3979d11854d2",
}
CAP = 10800


def require(condition, msg):
    if not condition:
        raise ValueError(msg)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    with path.open("x", encoding="ascii", newline="\n") as f:
        json.dump(obj, f, sort_keys=True, indent=2, allow_nan=False)
        f.write("\n")


def rows(root, name, locks):
    source = root / name
    require(digest(source) == locks[name], "Wrong source " + name)
    with source.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def utc(s):
    return datetime.strptime(s, "%Y-%m-%dT%H:%M:%SZ")


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def day(t):
    return t.strftime("%Y-%m-%d")


def bulletins(root):
    valid = {}
    for r in rows(root, "vintages/messages.csv", SOURCES):
        src = r["archive"]
        if r["status"] != {"iem": "chosen", "ncei": "retained"}[src]:
            continue
        t = utc(r["scheduled_utc"])
        require((src, t) not in valid and t.hour in (0, 12) and t.minute == 30, "Slot")
        valid[src, t] = r
    require(len(valid) == 2043 + 2178, "Version count")
    return valid


def reports(root):
    def stream(name):
        return rows(root, "radio/data/" + name + ".csv", SOURCES)

    files = {r["doc"]: r for r in stream("documents") if r["kind"] == "RSGA"}
    obs = {r["doc"]: r for r in stream("report")}
    require(files.keys() == obs.keys(), "Missing reports")
    out = {}
    for f in stream("values"):
        name = f["doc"]
        if name not in files:
            continue
        src, r = files[name], obs[name]
        if src["status"] != "ready" or r["status"] != "ready" or not f["flux"]:
            continue
        d = datetime.fromisoformat(r["date"])
        y = datetime.fromisoformat(f["date"])
        require(
            src["origin"] == r["date"] and 1 <= (y - d).days <= 3 and (d, y) not in out,
            "Report calendar",
        )
        released = max(utc(src["issued_utc"]) + timedelta(seconds=59), utc(src["archive_utc"]))
        require(
            stamp(released) == r["release"] == src["eligible_utc"]
            and released >= d + timedelta(hours=20),
            "Clock",
        )
        if int(f["flux"]) > 0:
            require(int(r["flux"]) > 0, "Reported flux")
            out[d, y] = (name, released, int(f["flux"]), int(r["flux"]))
    return out


def scenes(root):
    messages = bulletins(root)
    flux = reports(root)
    start = datetime(2023, 1, 1)
    for i in range(1369):
        v = start + timedelta(days=i)
        deadline = v - timedelta(hours=11, minutes=25)
        for src in ("iem", "ncei"):
            for pad in (59, 0):
                items = []
                for m in (690, 1410, 2130, 2850):
                    t = v - timedelta(minutes=m)
                    r = messages.get((src, t))
                    if r is None:
                        items.append(None)
                        continue
                    proxy = max(
                        utc(r["issued_utc"]) + timedelta(seconds=pad),
                        utc(r["stamp_utc"]) + timedelta(seconds=pad if src == "iem" else 0),
                    )
                    prefix = "d" + str((v.date() - t.date()).days) + "_"
                    fields = [prefix + f"kp{h:02d}" for h in range(0, 24, 3)] + [prefix + "r3"]
                    numbers = [int(r[k]) for k in fields]
                    require(
                        all(0 <= z <= 27 for z in numbers[:8]) and 0 <= numbers[-1] <= 100, "Units"
                    )
                    items.append([r["sha256"], int((deadline - proxy).total_seconds()), numbers])
                yield dict(
                    target=day(v),
                    clock=src + ("-end" if pad else "-start"),
                    decision=stamp(deadline),
                    items=items,
                )
        for h in (21, 45, 69):
            stop = v + timedelta(hours=20 - h)
            prior = datetime.combine(stop.date(), datetime.min.time())
            a = flux.get((prior, v))
            item = None if not a else [a[0], int((stop - a[1]).total_seconds()), list(a[2:])]
            yield dict(target=day(v), clock="rsga-" + str(h), decision=stamp(stop), items=[item])


def produce(root, out):
    require(digest(HERE / "protocol.md") == LOCK, "Protocol")
    out.mkdir(parents=True, exist_ok=False)
    path = out / "menu.jsonl"
    count = 0
    affected = set()
    with path.open("x", encoding="ascii", newline="\n") as writer:
        for case in scenes(root):
            for item in case["items"]:
                if item and 0 <= item[1] < CAP:
                    k = (case["clock"], item[0])
                    require(k not in affected, "File spans two uncertain dates")
                    affected.add(k)
            writer.write(json.dumps(case, sort_keys=True, separators=(",", ":")) + "\n")
            count += 1
    require(count == 1369 * 7, "Menu size")
    proof = dict(n=count, uncertain=len(affected), sha256=digest(path), plan=LOCK, source=SOURCES)
    save(out / "seal.json", proof)
    print(count, "decision menus", proof["sha256"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--root", type=Path, default=HERE.parent)
    a = p.parse_args()
    produce(a.root, a.out)
