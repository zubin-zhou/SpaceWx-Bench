"""Cross-product duplication audit using issued numbers only. See links.md."""

import argparse
from collections import Counter, defaultdict
import csv
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
HASHES = {
    "evening.csv": "fc619c14f75b689ff4413ef1821c8e839a66121f5c05fbf52688024bde31f61a",
    "../dispatch/data/noaa.csv": "200dde04a3b2ac278b706c5133ab671309f2c8dd03cfa888db5567456091d061",
    "../kp/data/updates.csv": "4608ece4d429a2f53b72fa3cdb9346ff2c8dece23450a51720e244c215752a11",
    "../kp/data-2026/updates.csv": "39f8efc50f808a15aa1303e7b0464d10c881263a8ff8656b57b96ae62983e451",
}
AP = [
    0,
    2,
    3,
    4,
    5,
    6,
    7,
    9,
    12,
    15,
    18,
    22,
    27,
    32,
    39,
    48,
    56,
    67,
    80,
    94,
    111,
    132,
    154,
    179,
    207,
    236,
    300,
    400,
]


def require(test, name):
    if not test:
        raise ValueError(name)


def read(name):
    path = HERE / name
    require(sha256(path.read_bytes()).hexdigest() == HASHES[name], "Changed " + name)
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def paths():
    grid = defaultdict(dict)
    for folder in ("data", "data-2026"):
        for r in read("../kp/" + folder + "/updates.csv"):
            hours = grid[(r["scheduled_utc"], r["target_utc"][:10])]
            h = int(r["target_utc"][11:13])
            require(h not in hours, "Duplicate forecast")
            hours[h] = r["kp_thirds"]
    found = {}
    for k, row in grid.items():
        values = [row[t] for t in range(0, 24, 3)]
        require(len(row) == 8 and (all(values) or not any(values)), k)
        found[k] = list(map(int, values)) if all(values) else None
    require(len(found) == 5476, "Schedule")
    return found


def rounding(v, s, a):
    low, frac = divmod(sum(AP[k] for k in s), 8)
    high = low + int(frac > 0)
    v["ties"] += int(frac == 4)
    v["ties_to_high"] += int(frac == 4 and a == high)
    v["ties_to_low"] += int(frac == 4 and a == low)
    v["exact"] += int(frac == 0 and low == a)
    v["half_up"] += int(a == (high if frac >= 4 else low))
    v["half_down"] += int(a == (high if frac > 4 else low))
    v["half_even"] += int(a == (high if frac > 4 or (frac == 4 and low % 2) else low))
    v["not_nearest"] += int(abs(8 * a - 8 * low - frac) > 4)


def compare(n, s, t, a):
    if t is not None:
        n["paired"] += 1
        n["same_path"] += int(s == t)
        n["same_bins"] += sum(i == j for i, j in zip(s, t, strict=True))
        rounding(n, t, a)


def summaries():
    archive = paths()
    daily = {
        (r["source"], r["nominal"]): r
        for r in read("../dispatch/data/noaa.csv")
        if r["source"] != "early"
    }
    panels = defaultdict(lambda: defaultdict(Counter))
    for r in read("evening.csv"):
        target = r["target_date"]
        day = r["nominal_utc"][:10]
        lag = int(r["days"])
        period = "2023-25" if target < "2026" else "2026"
        require(date.fromisoformat(target) - date.fromisoformat(day) == timedelta(days=lag), target)
        n = panels[period + "-d" + str(lag)]
        total = n["coverage"]
        total["scheduled"] += 1
        if r["state"] != "ok":
            continue
        total["present"] += 1
        a = int(r["daily_ap"])
        s = [int(r[f"kp_{t:02d}"]) for t in range(0, 24, 3)]
        rounding(n["same_file"], s, a)
        rounding(n["integer_Kp"], [3 * ((k + 1) // 3) for k in s], a)
        for name in ("RSGA", "daypre"):
            other = daily.get((name, day))
            q = n[name]
            if other is None:
                q["outside"] += 1
            elif other["state"] != "ok":
                q["gap"] += 1
            else:
                q["paired"] += 1
                eq = a == int(other["day" + str(lag)])
                q["equal"] += eq
                q["different"] += not eq
                for stamp, evening, label in [
                    ("issued_utc", "issued_utc", "printed"),
                    ("copy_utc", "modified_utc", "modified"),
                ]:
                    x, y = other[stamp], r[evening]
                    require(x and y, stamp)
                    q[
                        label
                        + "_evening_"
                        + ("before" if y < x else "equal" if x == y else "after")
                    ] += 1
        earlier = archive[(day + "T12:30:00Z", target)] if lag <= 2 else None
        tomorrow = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        later = archive[(tomorrow + "T00:30:00Z", target)] if lag >= 2 else None
        compare(n["earlier"], s, earlier, a)
        compare(n["later"], s, later, a)
        if earlier is not None and later is not None:
            require(lag == 2, "Two neighbors outside their overlap")
            compare(n["earlier_with_both"], s, earlier, a)
            compare(n["later_with_both"], s, later, a)
            n["coverage"]["all_three_equal"] += int(earlier == s == later)
    require(sum(n["coverage"]["scheduled"] for n in panels.values()) == 4107, "Grid")
    require(sum(n["coverage"]["present"] for n in panels.values()) == 3261, "Files")
    return panels


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path)
    p.add_argument("--check", type=Path)
    a = p.parse_args()
    b = (json.dumps(summaries(), sort_keys=True, indent=2) + "\n").encode()
    if a.out:
        with a.out.open("xb") as f:
            f.write(b)
    if a.check:
        require(a.check.read_bytes() == b, "Forecast link counts")
    if not a.out and not a.check:
        print(b.decode(), end="")
    else:
        print("Forecast link counts", sha256(b).hexdigest())
