"""Fetch only the closed GOES flare and SWPC edited-event panels listed in the D5 lock."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from pathlib import Path
import threading
import time

import requests

from read_bulletins import HERE, CUTOFF, FIRST, END, utc, digest, need, lock

FLARE = "https://data.ngdc.noaa.gov/platforms/solar-space-observing-satellites/goes/multi/l2/data/xrsf-l2-flrpt_science/csv/"
EDIT = (
    "https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/daily_reports/solar_event_reports/"
)
PRED = "d82e63f5f3cd201e0731190274b8b92d7f07100f041a23fe2d950b8dcc4214ef"
TLS = threading.local()


def names():
    for yr in (2023, 2024, 2025, 2026):
        yield f"sci_xrsf-l2-flrpt_geo_y{yr}_v1-0-1.csv"
    for x in range(-1, (END - FIRST).days):
        yield (FIRST + timedelta(days=x)).strftime("%Y%m%devents.txt")


def url(n):
    return FLARE + n if n.endswith(".csv") else EDIT + n[:4] + "/" + n[4:6] + "/" + n


def one(info):
    n, folder, expected = info
    file = folder / n
    audit = folder / (n + ".json")
    if file.exists() and audit.exists():
        state = json.loads(audit.read_bytes())
        need(
            digest(file) == state["sha256"]
            and state["url"] == url(n)
            and state["modified"] <= CUTOFF,
            "Changed cache " + n,
        )
        if expected:
            need(state["sha256"] == expected["sha256"], "Cache lock")
        return state
    if not hasattr(TLS, "session"):
        TLS.session = requests.Session()
    for trial in range(4):
        time.sleep(0.32 if not trial else 3**trial)
        try:
            with TLS.session.get(url(n), stream=True, timeout=(11, 28)) as r:
                if r.status_code == 404 and n.endswith(".txt") and expected is None:
                    return {"url": url(n), "missing": True}
                r.raise_for_status()
                mod = utc(parsedate_to_datetime(r.headers["Last-Modified"]))
                need(
                    mod <= CUTOFF,
                    "Source updated after cutoff. Use the released projection instead. " + n,
                )
                body = r.content
                need(
                    len(body) <= 3_000_000 and b"<html" not in body.lower() and len(body) > 50,
                    "Wrong file " + n,
                )
                h = sha256(body).hexdigest()
                if expected:
                    need(h == expected["sha256"], "Changed provider file " + n)
                state = dict(url=url(n), modified=mod, bytes=len(body), sha256=h)
                file.write_bytes(body)
                audit.write_bytes((json.dumps(state) + "\n").encode())
                return state
        except requests.RequestException:
            if trial == 3:
                raise


def fetch(out, inventory):
    lock()
    need(digest(HERE / "forecasts.csv") == PRED, "Forecast seal")
    sources = HERE / "sources.json"
    if inventory:
        need(not sources.exists(), "A lock already exists")
        expected = {}
    else:
        expected = json.loads(sources.read_bytes())
        need(list(expected) == list(names()), "Unexpected source roster")
    out.mkdir(parents=True, exist_ok=True)
    plan = [(n, out, expected.get(n)) for n in names() if not expected.get(n, {}).get("missing")]
    actual = {}
    with ThreadPoolExecutor(3) as pool:
        for i, ((n, _, _), d) in enumerate(zip(plan, pool.map(one, plan), strict=True), 1):
            actual[n] = {k: v for k, v in d.items() if k != "url"}
            if i % 100 == 0 or i <= 4:
                print(i, n, actual[n], flush=True)
    if inventory:
        with (out / "inventory.json").open("x", encoding="utf8", newline="") as f:
            json.dump(actual, f, indent=1)
            f.write("\n")
    print(
        "Read",
        len(plan),
        "files including",
        sum(bool(v.get("missing")) for v in actual.values()),
        "missing reports",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--inventory", action="store_true", help="Initial archive preparation only, before release"
    )
    a = p.parse_args()
    fetch(a.out, a.inventory)
