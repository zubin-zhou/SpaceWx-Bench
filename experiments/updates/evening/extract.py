"""Select dated, target-specific fields in IEM DAYPRE and DAYDSF. No verification data."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrieve import HERE, PRODUCTS, tasks, records, need, sha

ROSTER = "effa6c3487bd2456516e7f518b0e73225955d0d338a4f1b8268d841fb29944c1"
SELECTION = "34c431260c9d47a19027ddf6dc6cfa25d9c786b66a26fbc90751d9711cc745b3"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
T = "%Y-%m-%dT%H:%M:%SZ"
MARKS = {
    "DAYPRE": ":Product: 3-day Space Weather Predictions daypre.txt",
    "DAYDSF": ":Product: Daily Space Weather Summary and Forcast daydsf.txt",
}
PRIMARY = ("product", "member", "sha256", "occurrence", "wmo_utc", "issued_utc", "nominal_utc")


def checked_three(xs, cap):
    need(len(xs) == 3 and all(re.fullmatch(r"\d{1,3}", x) and int(x) <= cap for x in xs), "Values")
    return list(map(int, xs))


def pre(lines, days):
    keys = [v.split()[0] for v in lines]
    names = [
        ":Prediction_dates:",
        ":Geomagnetic_A_indices:",
        "A_Planetary",
        ":Whole_Disk_Flare_Prob:",
        "Class_X",
    ]
    if ":Predictiondates:" in keys:
        names = [v.replace("_", "") for v in names]
    need(all(keys.count(v) == 1 for v in names), "Field multiplicity")
    a, b, c, d, e = [keys.index(v) for v in names]
    need(
        a < b < c < d < e and all(not line.startswith(":") for line in lines[d + 1 : e]),
        "Whole disk",
    )
    dates = lines[a].split()[1:]
    need(
        len(dates) == 9
        and all(
            (int(dates[i * 3]), dates[i * 3 + 1], int(dates[i * 3 + 2]))
            == (day.year, MONTHS[day.month - 1], day.day)
            for i, day in enumerate(days)
        ),
        "Prediction dates",
    )
    return checked_three(lines[e].split()[1:], 100), checked_three(lines[c].split()[1:], 400)


def dsf(lines, days):
    left, right = days[0], days[-1]
    window = f"{left.day:02d} {MONTHS[left.month - 1]}-{right.day:02d} {MONTHS[right.month - 1]}"
    x = [i for i, line in enumerate(lines) if line.startswith("Class X ")]
    ap = [line for line in lines if line.startswith("Predicted Afr/Ap ")]
    xx = aa = None
    if x:
        need(
            len(x) == 1 and lines[x[0] - 2] == "III. Event probabilities " + window,
            "Probability dates",
        )
        xx = checked_three(lines[x[0]].split()[2].split("/"), 100)
    if ap:
        need(
            len(ap) == 1 and ap[0].startswith("Predicted Afr/Ap " + window + " "), "Planetary dates"
        )
        parts = ap[0].split()[-1].split("-")
        need(all(s.count("/") == 1 for s in parts), "A fields")
        aa = checked_three([s.split("/")[1] for s in parts], 400)
    return xx, aa


def parse(pil, f, wmo, data):
    lines = [
        " ".join(line.split())
        for line in data.decode("ascii").lstrip("\x01").splitlines()
        if line.strip()
    ]
    need(
        lines[1:4] == [PRODUCTS[pil] + " KWNP " + wmo.strftime("%d%H%M"), pil, MARKS[pil]],
        "Heading " + f,
    )
    issued = [v for v in lines if v.startswith(":Issued:")]
    need(issued == [lines[4]], "Issue field")
    _, y, m, d, hm, s = issued[0].split()
    need(s == "UTC" and re.fullmatch(r"\d{4}", hm), "Issue clock")
    release = datetime(int(y), MONTHS.index(m) + 1, int(d), int(hm[:2]), int(hm[2:]))
    need(
        datetime(2012, 12, 29) <= release < datetime(2026, 9, 30)
        and wmo >= release - timedelta(minutes=1),
        "Clock " + f,
    )
    nominal = release.replace(hour=22, minute=0)
    days = [(release + timedelta(days=i)).date() for i in (1, 2, 3)]
    x, ap = (pre if pil == "DAYPRE" else dsf)(lines, days)
    return release, nominal, x, ap


def choose(group, key):
    field = "state_" + key
    candidates = [r for r in group if r[field] != "absent"]
    if not candidates:
        return
    ready = lambda r: max(r["wmo_utc"], r["issued_utc"])
    first = min(map(ready, candidates))
    same = [r for r in candidates if ready(r) == first]
    values = lambda r: tuple(r[key + str(i)] for i in (1, 2, 3))
    for r in candidates:
        r[field] = "later"
    if len(set(map(values, same))) != 1:
        for r in same:
            r[field] = "conflict"
        return
    best = min(same, key=lambda r: (r["wmo_utc"], r["issued_utc"], r["sha256"], r["occurrence"]))
    for r in candidates:
        if r is best:
            r[field] = "first"
        elif values(r) == values(best):
            r[field] = "repeat"
        else:
            r[field] = "revision"


def extract(root):
    need(
        sha(HERE / "sources.json") == ROSTER and sha(HERE / "curation.md") == SELECTION,
        "Changed archive",
    )
    roster = json.loads((HERE / "sources.json").read_bytes())
    by_slot = defaultdict(list)
    count = Counter()
    files = set()
    for pil, a, b, name in tasks():
        check = []
        for f, h, wmo, data in records((root / name).read_bytes(), pil, a, b):
            check.append([f, h])
            count[f, h] += 1
            issue, slot, x, ap = parse(pil, f, wmo, data)
            r = dict(
                zip(
                    PRIMARY,
                    (pil, f, h, count[f, h], *(v.strftime(T) for v in [wmo, issue, slot])),
                    strict=True,
                )
            )
            for key, vals in [("x", x), ("ap", ap)]:
                r["state_" + key] = "absent" if vals is None else "raw"
                for i in range(3):
                    r[key + str(i + 1)] = None if vals is None else vals[i]
            by_slot[pil, r["nominal_utc"]].append(r)
        need(sorted(check) == roster[name], "Changed members in " + name)
        files.add(name)
    need(set(roster) == files, "Query roster")
    for slot, group in sorted(by_slot.items()):
        for key in ("x", "ap"):
            choose(group, key)
        yield from sorted(group, key=lambda r: (r["wmo_utc"], r["sha256"], r["occurrence"]))


def run(root, out, check):
    rows = list(extract(root))
    with out.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)
    summary = Counter((r["product"], r["state_x"], r["state_ap"]) for r in rows)
    if check:
        need(sha(out) == sha(HERE / "editions.csv"), "Different edition panel")
    print(sha(out), summary)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--check", action="store_true")
    a = p.parse_args()
    run(a.cache, a.out, a.check)
