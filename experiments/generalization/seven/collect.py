"""Download the fixed evening product calendar and check version evidence."""

import argparse
from datetime import date, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
from time import sleep
import requests

HERE = Path(__file__).resolve().parent
DESIGN = "4f145e5a0a4faa222fb1da7d7e0f561607e15ac7856282fd47a0a41a02db3125"
BASE = "https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/geomag_forecast/"
STOP = "2026-12-13T15:09:54Z"


def need(x, why):
    if not x:
        raise ValueError(why)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def calendar():
    d = date(2022, 12, 29)
    while d < date(2026, 9, 30):
        yield d.strftime("%Y%m%dgeomag_forecast.txt")
        d += timedelta(days=1)


def fetch(session, folder, name):
    url = BASE + name[:4] + "/" + name[4:6] + "/" + name
    output = folder / name
    for i in range(4):
        sleep([0.60, 2, 8, 25][i])
        try:
            with session.get(url, timeout=(15, 40), stream=True) as r:
                if r.status_code == 404:
                    return {"status": 404}
                r.raise_for_status()
                mod = (
                    parsedate_to_datetime(r.headers["Last-Modified"])
                    .astimezone(timezone.utc)
                    .strftime("%Y-%m-%dT%H:%M:%SZ")
                )
                need(mod <= STOP, "Product has changed since cutoff " + name)
                data = r.content
                need(
                    50 < len(data) < 30000 and b":Issued:" in data[:220],
                    "Unexpected response " + name,
                )
                output.write_bytes(data)
                return dict(status=200, sha256=digest(output), modified=mod, bytes=len(data))
        except requests.RequestException as exc:
            if i == 3:
                print("Unretrieved", name, repr(exc)[:180], flush=True)
                return None


def run(folder, inventory):
    need(digest(HERE / "protocol.md") == DESIGN, "Protocol change")
    path = HERE / "sources.json"
    if inventory:
        need(not path.exists(), "Initial collection only")
        expected = {}
    else:
        expected = json.loads(path.read_bytes())
        need(list(expected) == list(calendar()), "Schedule")
    folder.mkdir(exist_ok=True, parents=True)
    log = folder / "progress.json"
    actual = json.loads(log.read_bytes()) if log.exists() else {}
    need(set(actual) <= set(calendar()), "Unrelated keys")
    with requests.Session() as session:
        for i, n in enumerate(calendar(), 1):
            if n in actual:
                record = actual[n]
            elif expected.get(n, {}).get("status") == 404:
                record = expected[n]
            else:
                record = fetch(session, folder, n)
            if record is None:
                continue
            need(
                record["status"] == 404
                or (
                    record["status"] == 200
                    and record["modified"] <= STOP
                    and digest(folder / n) == record["sha256"]
                ),
                "Cache " + n,
            )
            if expected:
                need(record == expected[n], "Changed record " + n)
            actual[n] = record
            if i % 10 == 0:
                log.write_bytes(json.dumps(actual, sort_keys=True).encode())
            if i <= 3 or i % 100 == 0:
                print(
                    i, n, len(actual), sum(r["status"] == 404 for r in actual.values()), flush=True
                )
    log.write_bytes(json.dumps(actual, sort_keys=True).encode())
    need(sorted(actual) == list(calendar()), "Interrupted. Rerun in same folder.")
    if inventory:
        (folder / "inventory.json").write_bytes(
            (json.dumps(actual, sort_keys=True, indent=1) + "\n").encode()
        )
    print(len(actual), "files including missing", sum(x["status"] == 404 for x in actual.values()))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--inventory", action="store_true", help="Initial acquisition only")
    a = p.parse_args()
    run(a.folder, a.inventory)
