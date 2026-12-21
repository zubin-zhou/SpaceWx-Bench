"""Trace each selected screen value back to one evening file. No scores."""

import argparse
from collections import Counter
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from pathlib import Path
import re

HERE = Path(__file__).resolve().parent
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def expect(v, label):
    if not v:
        raise ValueError(label)


def run(raw, listing):
    with (HERE / "evening.csv").open(encoding="utf8", newline="") as f:
        rows = list(csv.DictReader(f, strict=True))
    inventory = json.loads((HERE / "sources.json").read_bytes())
    listing = json.loads(listing.read_bytes())
    reported = sorted(v for item in listing.values() for v in item["names"])
    expect(
        len(listing) == 46
        and reported == sorted(k for k, v in inventory.items() if v["status"] == 200),
        "Index mismatch",
    )
    files = {}
    counts = Counter()
    for key, info in inventory.items():
        if info["status"] == 404:
            continue
        b = (raw / key).read_bytes()
        expect(
            len(b) == info["bytes"]
            and sha256(b).hexdigest() == info["sha256"]
            and info["modified"] <= "2026-12-13T15:09:54Z",
            key,
        )
        lines = [s.split() for s in b.decode("ascii").splitlines() if s.strip()]
        item, year, month, day, hhmm, tz = lines[1]
        expect(item == ":Issued:" and tz == "UTC", key)
        t = datetime(int(year), MONTHS.index(month) + 1, int(day), int(hhmm[:2]), int(hhmm[2:]))
        times = [r for r in lines if re.fullmatch(r"[0-9]{2}-[0-9]{2}UT", r[0])]
        expect(len(times) == 8 and [int(v[0][:2]) for v in times] == list(range(0, 24, 3)), key)
        (ap,) = [line for line in lines if line[:2] == ["Predicted", "Ap"]]
        i = lines.index(times[0])
        dates = list(zip(lines[i - 1][::2], lines[i - 1][1::2], strict=True))
        context = [
            q[-1].split("/") for q in lines if re.fullmatch(r"\d{1,3}/\d{1,3}/\d{1,3}", q[-1])
        ]
        expect(len(context) == 4 and len(dates) == 3, key)
        files[key] = t, times, ap[-1].split("-"), dates, context
    for row in rows:
        key = row["file"]
        if row["state"] == "absent":
            expect(key not in files and not row["kp_00"], key)
            counts["absent_trajectories"] += 1
            continue
        t, bins, ap, dates, context = files[key]
        expect(
            row["issued_utc"] == t.isoformat() + "Z"
            and row["modified_utc"] == inventory[key]["modified"],
            key,
        )
        if row["state"] != "ok":
            expect(not row["kp_00"], key)
            counts["rejected_trajectories"] += 1
            continue
        target = datetime.fromisoformat(row["target_date"])
        day = (target.date() - t.date()).days
        n = day - 1
        expect(
            0 <= n < 3
            and day == int(row["days"])
            and dates[n] == (MONTHS[target.month - 1], f"{target.day:02d}"),
            key,
        )
        expect(key == (target - timedelta(days=day)).strftime("%Y%m%dgeomag_forecast.txt"), key)
        expect(int(ap[n]) == int(row["daily_ap"]), key)
        for j, line in enumerate(bins):
            k = int(row[f"kp_{3 * j:02d}"])
            expect(abs(float(line[day]) * 3 - k) < 0.011 and 0 <= k <= 27, key)
            counts["kp"] += 1
        for pair, field in zip(
            context, ("active_pct", "minor_pct", "moderate_pct", "strong_extreme_pct"), strict=True
        ):
            expect(int(row[field]) == int(pair[n]), key)
            counts["categories"] += 1
        counts["ap"] += 1
    return dict(
        status="passed",
        slots=len(inventory),
        files=len(files),
        trajectories=len(rows),
        checks=dict(counts),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("raw", "listing", "out"):
        p.add_argument(name, type=Path)
    a = p.parse_args()
    obj = run(a.raw, a.listing)
    print(obj)
    with a.out.open("x", encoding="utf8", newline="") as f:
        f.write(json.dumps(obj, indent=2) + "\n")
