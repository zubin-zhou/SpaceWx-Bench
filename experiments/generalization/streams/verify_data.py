"""Second reader for both inputs and labels. Run after the forecast files are sealed.

Reconstruct the clean hours from provider rows with sequential scalar sums. Use
a different UTC indexer, a separate mask implementation and fixed-width Dst checks.
Intermediate arrays contain provider data. Keep them in the private work directory.
"""

from collections import Counter
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import argparse
import json
import math
import numpy as np
from pathlib import Path
import re
from zipfile import ZipFile

START = {
    k: datetime.fromisoformat(s).replace(tzinfo=timezone.utc)
    for k, s in [
        ("train_a", "1998-02-16"),
        ("test_a", "2001-06-01"),
        ("test_b", "2011-01-01"),
        ("test_c", "2019-06-01"),
    ]
}
SIZE = {"train_a": 16416, "test_a": 25560, "test_b": 21168, "test_c": 12456}
SIDES = {"public": ["train_a"], "private": ["test_a", "test_b", "test_c"]}
COLUMNS = ("speed", "density", "bz_gsm", "bt")
METADATA = {
    "public": "0e26ae15e32f89e8f29dd8a78807fe3c72de9bd8bc83de4b3618811b29a57569",
    "private": "91da0ee5bc82e9040029ecfafc4407a279e85a5b6fc5556fec7621d443cd8227",
}
HERE = Path(__file__).resolve().parent
PROOF = "e42badd3895fc43c1f04561da68843e82dcb2cab531b05b32e0456ac0f9fa80a"


def ensure(ok, why):
    if not ok:
        raise ValueError(why)


def filehash(f):
    with f.open("rb") as g:
        h = sha256()
        while b := g.read(1 << 20):
            h.update(b)
    return h.hexdigest()


def relative(raw):
    d, unit, clock = raw.split()
    h, m, s = map(int, clock.split(b":"))
    if s != 0 or not (0 <= h < 24 and 0 <= m < 60) or unit != b"days" or not d.isdigit():
        raise ValueError("Relative time")
    return (int(d) * 24 + h) * 60 + m


def archive(path, key):
    ensure(filehash(path) == METADATA[key], "Official bundle changed")
    periods = SIDES[key]
    names = {p.encode(): p for p in periods}
    qty = {p: [0] * SIZE[p] for p in periods}
    accum = {p: [[0.0, 0.0, 0.0, 0.0] for _ in range(SIZE[p])] for p in periods}
    total = Counter()
    extreme = Counter()
    with ZipFile(path) as z, z.open(key + "/solar_wind.csv") as stream:
        header = stream.readline().decode().strip().split(",")
        ensure(header[:2] == ["period", "timedelta"] and len(header) == 17, "Minute fields")
        a, b, c, d = (header.index(k) for k in COLUMNS)
        for line in stream:
            row = line.split(b",")
            p = names.get(row[0])
            if p is None:
                ensure(key == "public" and row[0] in (b"train_b", b"train_c"), "Unknown part")
                continue
            i = relative(row[1])
            if p == "train_a" and i >= SIZE[p] * 60:
                continue
            if i != total[p] or len(row) != 17:
                raise ValueError(("Minute index", p, i))
            total[p] += 1
            if row[a] and row[b] and row[c] and row[d]:
                v, w, x, y = float(row[a]), float(row[b]), float(row[c]), float(row[d])
                if not math.isfinite(v + w + x + y):
                    raise ValueError("Unexpected non-finite value")
                if not (200 <= v <= 2000 and 0 <= w <= 200 and abs(x) <= 200 and 0 <= y <= 200):
                    extreme[p] += 1
                h = i // 60
                qty[p][h] += 1
                sums = accum[p][h]
                sums[0] += v
                sums[1] += w
                sums[2] += x
                sums[3] += y
    lab = {p: [] for p in periods}
    with ZipFile(path) as z, z.open(key + "/dst_labels.csv") as stream:
        ensure(stream.readline().strip() == b"period,timedelta,dst", "Label header")
        for line in stream:
            seg, t, dst = line.strip().split(b",")
            p = names.get(seg)
            if p is None:
                continue
            k = relative(t)
            if p == "train_a" and k >= SIZE[p] * 60:
                continue
            ensure(k == 60 * len(lab[p]), "Hourly index")
            lab[p].append(int(dst))
    for p in periods:
        ensure(total[p] == SIZE[p] * 60 and len(lab[p]) == SIZE[p], "Incomplete provider grid")
        n = np.array(qty[p])
        v = np.array(accum[p])
        v[n == 0, :] = np.nan
        v[n > 0, :] /= n[n > 0, None]
        labels = np.array(lab[p], dtype=float)
        if p == "train_a":
            rc = "".join(
                f"{START[p] + timedelta(hours=k):%Y-%m-%dT%H:00:00}+00:00,{int(x)}\n"
                for k, x in enumerate(labels)
            )
            ensure(sha256(rc.encode("ascii")).hexdigest() == PROOF, "Historical final label match")
        yield p, n, v, labels, extreme[p]


def read_omni(dirs):
    lon = HERE.parent / "dst-history/lock.json"
    ensure(
        filehash(lon) == "df07e9446e62fad61617004a2942e798a4b71003700963a4b3ab7698389e7d73",
        "OMNI lock",
    )
    cfg = json.loads(lon.read_bytes())
    for p in SIZE:
        t0 = START[p]
        t1 = t0 + timedelta(hours=SIZE[p])
        records = []
        out = []
        for year in range(t0.year, (t1 - timedelta(hours=1)).year + 1):
            filename = f"omni2_{year}.dat"
            file = next(d / filename for d in dirs if (d / filename).exists())
            ensure(filehash(file) == cfg["years"][str(year)]["sha256"], "OMNI yearly digest")
            t = datetime(year, 1, 1, tzinfo=timezone.utc)
            for line in file.read_bytes().splitlines():
                vals = line.split()
                ensure(
                    (int(vals[0]), int(vals[1]), int(vals[2]))
                    == (year, t.timetuple().tm_yday, t.hour),
                    "OMNI hour",
                )
                if t0 <= t < t1:
                    x = [float(vals[j - 1]) for j in [25, 24, 17, 9]]
                    if any(x[i] == v for i, v in enumerate([9999.0, 999.9, 999.9, 999.9])):
                        x = [math.nan] * 4
                    records.append(x)
                    if p != "train_a":
                        out.append(int(vals[40]))
                t += timedelta(hours=1)
        ensure(len(records) == SIZE[p], "OMNI range")
        yield p, np.array(records), np.array(out, dtype=float)


def kyoto(cache):
    check = HERE / "final.json"
    ensure(
        filehash(check) == "30b00f97a98158fe520013e9d7dfcf98440f601fa5fa8967391b510d2347286c",
        "Final version",
    )
    spec = json.loads(check.read_bytes())
    t = START["test_c"]
    result = []
    for name in spec:
        file = cache / name
        ensure(filehash(file) == spec[name]["sha256"], "Kyoto monthly digest")
        for line in file.read_text(encoding="ascii").splitlines():
            if line.strip():
                ensure(line.startswith(t.strftime("DST%y%m*%d")), "Final date")
                fields = re.findall("....", line[16:])
                ensure(len(fields) == 26, "WDC format")
                base = int(fields.pop(0)) * 100
                result.extend(base + int(s) for s in fields[:24])
                t += timedelta(days=1)
    ensure(
        t == datetime(2020, 11, 1, tzinfo=timezone.utc) and len(result) == SIZE["test_c"],
        "WDC count",
    )
    return np.asarray(result, dtype=float)


def run(magnet, dirs, cache, folder, out):
    out.mkdir(exist_ok=False, parents=True)
    meta = json.loads((folder / "hours.json").read_bytes())
    facts = {}
    ov = {k: (v, y) for k, v, y in read_omni(dirs)}
    fin = kyoto(cache)
    for key in SIDES:
        for p, n, means, labels, extreme in archive(magnet / (key + ".zip"), key):
            f = meta["segments"][p]
            ensure(
                f["hours"] == SIZE[p]
                and f["minutes"] == SIZE[p] * 60
                and f["joint"] == n.sum()
                and f["outside_table1"] == extreme,
                "Audit counts",
            )
            data = {"O": ov[p][0]}
            for i in (1, 45, 60):
                a = means.copy()
                a[n < i, :] = np.nan
                data["M" + str(i)] = a
            with np.load(folder / (p + ".npz"), allow_pickle=False) as z:
                ensure(
                    set(z.files) == set(data) | ({"labels"} if key == "public" else set()),
                    "Leaked label",
                )
                for name, values in data.items():
                    ensure(
                        np.array_equal(values, z[name], equal_nan=True),
                        "Different series " + p + " " + name,
                    )
                if key == "public":
                    ensure(np.array_equal(z["labels"], labels), "Different training values")
            if key == "private":
                data["OMNI2"] = ov[p][1]
            if p == "test_c":
                data["Final"] = fin
            data["MagNet"] = labels
            np.savez(out / (p + ".npz"), **data)
            facts[p] = dict(
                minutes=len(n) * 60,
                hours=len(n),
                joint=int(n.sum()),
                values=len(n) * 16,
                labels=len(labels),
            )
            print("Checked", p, facts[p], flush=True)
    report = dict(status="passed", windows=facts, independent_final_hours=len(fin))
    (out / "data.json").write_bytes((json.dumps(report, indent=2) + "\n").encode())
    return report


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["magnet", "kyoto", "hours", "out"]:
        p.add_argument("--" + k, type=Path, required=True)
    p.add_argument("--omni", type=Path, required=True, action="append")
    a = p.parse_args()
    run(a.magnet, a.omni, a.kyoto, a.hours, a.out)
