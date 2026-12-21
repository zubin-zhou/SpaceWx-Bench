"""Verify test_c label identities using WDC Kyoto Final. Keep all raw downloads private."""

import argparse
import calendar
import csv
from datetime import datetime, timezone, timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
import time
from urllib.request import Request, urlopen
from urllib.error import URLError

from hours import HERE, need, write, digest, indices
import numpy as np

LOCK = HERE / "final.json"
START = datetime(2019, 6, 1, tzinfo=timezone.utc)
END = datetime(2020, 11, 1, tzinfo=timezone.utc)
CUTOFF = datetime(2026, 12, 12, 15, 28, 13, tzinfo=timezone.utc)
GUIDE = "019de57ea466124377088ac256142840aad11dc7b75b5e114bf5375800352291"


def calendar_months():
    for year in (2019, 2020):
        for month in range(6 if year == 2019 else 1, 13 if year == 2019 else 11):
            name = f"dst{year % 100:02}{month:02}.for.request"
            url = f"https://wdc.kugi.kyoto-u.ac.jp/dst_final/{year}{month:02}/{name}"
            yield year, month, name, url


def decode(raw, y, m):
    lines = [s for s in raw.decode("ascii").splitlines() if s.strip()]
    need(len(lines) == calendar.monthrange(y, m)[1], "Missing day")
    result = []
    for day, row in enumerate(lines, 1):
        need(
            len(row) == 120 and row.startswith(f"DST{y % 100:02}{m:02}*{day:02}"),
            "Not a Final daily record",
        )
        base = int(row[16:20]) * 100
        for j in range(20, 116, 4):
            v = int(row[j : j + 4])
            need(v != 9999 and -1500 < base + v < 1000, "Missing or invalid Dst")
            result.append(base + v)
    return result


def get(url):
    for n in range(3):
        try:
            with urlopen(
                Request(url, headers={"User-Agent": "SpaceWx-Bench historical label verification"}),
                timeout=45,
            ) as r:
                need(r.url == url and r.status == 200, "Unexpected monthly source")
                when = parsedate_to_datetime(r.headers["Last-Modified"])
                need(when <= CUTOFF, "Later modification")
                raw = r.read(5001)
                need(len(raw) <= 5000, "Unexpected response size")
                return raw, when.isoformat()
        except (URLError, TimeoutError):
            if n == 2:
                raise
            time.sleep(3 * (n + 1))


def acquire(cache, download=False, prepare=None):
    need(digest(HERE / "diagnostics.md") == GUIDE, "Diagnostic protocol")
    records = {}
    if prepare is not None:
        need(not LOCK.exists() and not prepare.exists(), "Do not replace an existing lock")
        lock = None
    else:
        lock = json.loads(LOCK.read_bytes())
    out = []
    for year, month, name, url in calendar_months():
        file = cache / name
        if file.exists():
            need(lock is not None, "Use a new folder for a new receipt")
            raw = file.read_bytes()
            stamp = lock[name]["modified"]
        else:
            need(download, "Provide the verified WDC archive or use --download")
            raw, stamp = get(url)
        record = dict(url=url, modified=stamp, bytes=len(raw), sha256=sha256(raw).hexdigest())
        if lock is not None:
            need(lock[name] == record, "Different monthly file or evidence " + name)
        values = decode(raw, year, month)
        records[name] = record
        out.extend(values)
        if not file.exists():
            cache.mkdir(parents=True, exist_ok=True)
            with file.open("xb") as f:
                f.write(raw)
            time.sleep(0.3)
    need(len(out) == 12456 and (not lock or lock == records), "Wrong time coverage")
    if prepare:
        write(prepare, records)
    return np.array(out, dtype=float)


def validate(reference, ys, destination):
    need(START + timedelta(hours=len(reference)) == END, "Date range")
    allhours = np.arange(len(reference))
    aligned = indices("test_c", 72) + 72
    spans = [f"{year}-{month:02}" for year, month, *_ in calendar_months()]
    dates = np.array(
        [(START + timedelta(hours=i)).strftime("%Y-%m-%d") for i in range(len(reference))]
    )
    lost = ((dates >= "2020-08-01") & (dates <= "2020-08-20")) | (
        (dates >= "2020-09-09") & (dates <= "2020-09-23")
    )
    need(lost.sum() == 35 * 24, "Advisory dates")
    subsets = {"all": np.ones(len(dates), bool), "station_gap": lost, "other": ~lost}
    subsets.update({s: np.char.startswith(dates, s) for s in spans})
    rows = []
    for key, ix in [("hourly", allhours), ("aligned", aligned)]:
        for segment, mask in subsets.items():
            where = ix[mask[ix]]
            for name, series in ys.items():
                x = reference[where]
                y = series[where]
                diff = y[np.isfinite(y)] - x[np.isfinite(y)]
                rows.append(
                    (
                        key,
                        segment,
                        name,
                        len(x),
                        len(diff),
                        int(np.sum(diff == 0)),
                        int(np.sum(diff != 0)),
                        int(np.abs(diff).sum()),
                        int(diff.sum()),
                        int(np.abs(diff).max()),
                    )
                )
    with destination.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(
            "scope,part,product,scheduled,compared,equal,different,absolute_sum,signed_sum,max_abs".split(
                ","
            )
        )
        w.writerows(rows)
    return len(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--download", action="store_true")
    p.add_argument(
        "--prepare-lock",
        type=Path,
        help="Maintainer use in an empty directory before the lock exists",
    )
    a = p.parse_args()
    x = acquire(a.cache, a.download, a.prepare_lock)
    print(len(x), "verified WDC hours")
