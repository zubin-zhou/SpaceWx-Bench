"""Download dated Ap reports only. No verification data are fetched by this script.

Uses the official mailing-list monthly archive downloads, not individual messages.
The optional US product starts in February 2024 in the recent NCEI index.
Work locally and do not redistribute the mailing-list archives.
"""

import argparse
import calendar
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import gzip
from hashlib import sha256
import json
from pathlib import Path
import threading
from time import sleep
from zipfile import ZipFile, ZIP_DEFLATED
import requests

HERE = Path(__file__).resolve().parent
CUTOFF = datetime(2026, 12, 13, 15, 9, 54, tzinfo=timezone.utc)
DESIGN = "bd8daa48f34b59505b63f9b1c7e393aae377e2f181d4df759959ad19c550ba51"
SWPC = "https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/"
MAIL = "https://listserver.ips.gov.au/pipermail/ips-dsgr/"
PRODUCTS = {"RSGA": "reports_solar_geophysical_activity", "daypre": "daypre"}
START = date(2022, 12, 29)
END = date(2026, 9, 30)
LOCAL = threading.local()


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(b):
    return sha256(b).hexdigest()


def recent():
    # The previously checked monthly archive continues through January 2023.
    for y in range(2023, 2027):
        for m in range(1, 13):
            if (2023, 2) <= (y, m) <= (2026, 10):
                yield f"{y}-{calendar.month_name[m]}.txt.gz"
    for d in range((END - START).days):
        t = START + timedelta(days=d)
        for product in PRODUCTS:
            if product == "daypre" and t < date(2024, 2, 1):
                continue
            yield t.strftime("%Y%m%d") + product + ".txt"


def address(name):
    if name.endswith(".txt.gz"):
        return MAIL + name
    group = PRODUCTS[name[8:-4]]
    return SWPC + group + "/" + name[:4] + "/" + name[4:6] + "/" + name


def fetch(name):
    url = address(name)
    if not hasattr(LOCAL, "session"):
        LOCAL.session = requests.Session()
        LOCAL.session.headers["User-Agent"] = "SpaceWx-Bench/1 archival research"
    for attempt in range(4):
        try:
            sleep((0.36 if name.endswith(".gz") else 0.20) + [0, 1, 5, 14][attempt])
            r = LOCAL.session.get(url, timeout=(10, 25))
            if r.status_code in (404, 410):
                return name, None, dict(status=r.status_code)
            if r.status_code == 429:
                sleep(30)
            r.raise_for_status()
            need(
                r.url.startswith(("https://www.ngdc.noaa.gov/", "https://listserver.ips.gov.au/")),
                "Response origin",
            )
            stamp = r.headers.get("Last-Modified")
            need(
                stamp and parsedate_to_datetime(stamp) <= CUTOFF,
                "No pre-cutoff modification " + name,
            )
            b = r.content
            need(10 < len(b) < 400000, "Unexpected size")
            if name.endswith(".gz"):
                need(gzip.decompress(b).startswith(b"From "), "Not a monthly mailbox")
            else:
                need(b":Issued:" in b[:500] or b"ISSUED" in b[:500], "Not a report")
            info = dict(status=200, bytes=len(b), sha256=digest(b), modified=stamp)
            return name, b, info
        except (requests.RequestException, ValueError, OSError) as e:
            if attempt == 3:
                return name, None, dict(status="unverified", cause=str(e)[:130])
    raise RuntimeError("Unreachable")


def run(out, lock):
    need(digest((HERE / "protocol.md").read_bytes()) == DESIGN, "Changed protocol")
    names = list(recent())
    released = json.loads(lock.read_bytes()) if lock else None
    if released is not None:
        need(set(released) == set(names), "Input roster")
    out.mkdir(parents=True, exist_ok=True)
    progress = out / "index.json"
    old = json.loads(progress.read_bytes()) if progress.is_file() else {}
    need(not (set(old) - set(names)), "Unknown local record")
    files = out / "later.zip"
    if files.exists():
        with ZipFile(files) as z:
            need(
                len(z.namelist()) == len(set(z.namelist()))
                and set(z.namelist()) <= {k for k in names},
                "Archive roster",
            )
            for k in z.namelist():
                need(k in old and digest(z.read(k)) == old[k]["sha256"], "Changed archive member")
    todo = []
    for name in names:
        if name in old and old[name]["status"] != "unverified":
            if released:
                need(old[name] == released[name], "Local cache mismatch")
        elif released and released[name]["status"] != 200:
            old[name] = released[name]
        else:
            todo.append(name)
    print("Requested", len(todo), "of", len(names), "fixed records", flush=True)
    for i in range(0, len(todo), 96):
        batch = todo[i : i + 96]
        with ThreadPoolExecutor(max_workers=3) as pool:
            result = list(pool.map(fetch, batch))
        if released:
            for name, b, info in result:
                need(info == released[name], "Source changed " + name)
        with ZipFile(files, "a", compression=ZIP_DEFLATED) as z:
            for name, b, info in result:
                if b is not None:
                    z.writestr(name, b)
                old[name] = info
                if info["status"] == "unverified":
                    print(name, info["cause"][:88], flush=True)
        progress.write_bytes((json.dumps(old, indent=1, sort_keys=True) + "\n").encode())
        print(
            "Checked",
            len(old),
            "records,",
            sum(v["status"] == 200 for v in old.values()),
            "available",
            flush=True,
        )
    need(set(old) == set(names), "Interrupted download")
    need(all(v["status"] in (200, 404, 410) for v in old.values()), "Unverified sources remain")
    if released:
        need(old == released, "Inventory mismatch")
    with ZipFile(files) as z:
        need(
            set(z.namelist()) == {k for k, v in old.items() if v["status"] == 200},
            "Missing payloads",
        )
        need(all(digest(z.read(k)) == old[k]["sha256"] for k in z.namelist()), "Source mismatch")
    print("Source roster", digest(progress.read_bytes()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--inventory-only",
        action="store_true",
        help="Record an archive inspection without claiming a release match",
    )
    a = p.parse_args()
    run(a.out, None if a.inventory_only else HERE / "index.json")
