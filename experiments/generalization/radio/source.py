"""Archive paths, date windows and integrity rules for the D6 study."""

from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime, format_datetime
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import re
from time import sleep
from zipfile import ZipFile

HERE = Path(__file__).resolve().parent
PLAN = "029fe8c397f172bd354520ab727c4ea42ee3b0299c8a5163db41deb9349e2233"
CUTOFF = datetime(2026, 12, 13, 15, 9, 54, tzinfo=timezone.utc)
FIRST = datetime(2013, 1, 1)
END = datetime(2026, 10, 1)
NOAA = "https://www.ngdc.noaa.gov/stp/space-weather/swpc-products/"
IEM = "https://mesonet.agron.iastate.edu/cgi-bin/afos/retrieve.py"
FMT = "%Y-%m-%dT%H:%M:%SZ"


def require(ok, what):
    if not ok:
        raise ValueError(str(what))


def digest(data):
    return sha256(data).hexdigest()


def sha(p):
    return digest(p.read_bytes())


def stamp(dt):
    return dt.strftime(FMT)


def iem_groups(kind):
    if kind == "DAYIND":
        yield "2012-10-01", "2012-12-31"
        for year in range(2013, 2027):
            yield f"{year}-01-01", min(f"{year}-12-31", "2026-09-29")
    elif kind == "WEKOUT":
        for year in range(2012, 2027):
            start = max(f"{year}-01-01", "2012-12-01")
            stop = min(f"{year}-12-31", "2026-09-29")
            if year == 2022:
                yield start, "2022-11-30"
                start = "2022-12-01"
            yield start, stop
    elif kind == "DAYPRE":
        for year in range(2013, 2027):
            start = f"{year}-01-01" if year > 2013 else "2012-12-29"
            yield start, min(f"{year}-12-31", "2026-09-29")
    else:
        raise ValueError(kind)


def iem_names(kind):
    return [kind + "_" + a + "_" + b + ".zip" for a, b in iem_groups(kind)]


@lru_cache(1)
def dsd_names():
    return (
        [str(y) + "_DSD.txt" for y in range(2013, 2019)]
        + ["2017Q4_DSD.txt"]
        + [
            f"{y}Q{q}_DSD.txt"
            for y in range(2018, 2027)
            for q in range(1, 5)
            if (y, q) <= (2026, 3)
        ]
    )


def dated(start, format_string):
    t = start
    while t < END - timedelta(days=1):
        yield t.strftime(format_string)
        t += timedelta(days=1)


@lru_cache(1)
def long_names():
    return list(dated(datetime(2026, 3, 2), "45_day_forecast_%Y%m%d.json"))


@lru_cache(1)
def rsga_names():
    return list(dated(datetime(2022, 12, 29), "%Y%m%dRSGA.txt"))


def storage_name(name, month):
    if not month:
        return name
    require(
        name in long_names() and month in ("03", "04", "05", "06", "07", "08", "09"),
        "Long-range month",
    )
    return "folder" + month + "_" + name


def address(name, month=None):
    storage_name(name, month)
    if name.endswith(".zip"):
        kind, a, b = name[:-4].split("_")
        require((a, b) in set(iem_groups(kind)), "IEM window")
        return IEM, dict(limit=9999, pil=kind, fmt="zip", sdate=a + "T00:00Z", edate=b + "T23:59Z")
    if name in dsd_names():
        folder = "annual_reports/daily_solar_indices_summaries/daily_solar_data/"
    elif name.startswith("45_day_forecast_") and name in long_names():
        folder = "daily_reports/45_day_forecast/2026/" + (month or name[-9:-7]) + "/"
    else:
        require(name in rsga_names(), "Archive path")
        folder = (
            "daily_reports/reports_solar_geophysical_activity/" + name[:4] + "/" + name[4:6] + "/"
        )
    return NOAA + folder + name, None


def members(name, data):
    tag, lo, hi = name[:-4].split("_")
    results = []
    with ZipFile(BytesIO(data)) as z:
        require(0 < len(z.infolist()) < 9999, name + " count")
        for item in z.infolist():
            match = re.fullmatch(tag + r"_(\d{12})\.txt", item.filename)
            require(
                match and 0 < item.file_size < 100000 and not item.flag_bits & 1,
                (name, item.filename),
            )
            day = datetime.strptime(match[1], "%Y%m%d%H%M").date().isoformat()
            require(lo <= day <= hi, (name, day))
            results.append([item.filename, digest(z.read(item))])
    # Repeated names exist. Lock a multiset of (name, hash) and open via ZipInfo.
    # A repeated filename alone cannot identify a specific transmitted copy.
    return sorted(results)


def details(name, data, modified=None):
    if name.endswith(".zip"):
        return dict(status=200, members=members(name, data))
    require(50 <= len(data) < 1000000, name + " size")
    require(
        modified and parsedate_to_datetime(modified) <= CUTOFF,
        "No eligible archived version " + name,
    )
    if name.endswith(".json"):
        require(isinstance(json.loads(data), dict), name)
    elif "DSD" in name:
        require(b"Solar" in data[:1500], name)
    else:
        require(b":Issued:" in data[:500] or b"ISSUED" in data[:500], name)
    return dict(status=200, bytes=len(data), modified=modified, sha256=digest(data))


def download(session, name, month=None):
    import requests

    url, params = address(name, month)
    headers = {"User-Agent": "SpaceWx-Bench/1 historical flux audit", "Accept-Encoding": "identity"}
    if params is None:
        headers["If-Unmodified-Since"] = format_datetime(CUTOFF, usegmt=True)
    for attempt in range(4):
        try:
            sleep((0.45 if params is None else 1.25) + [0, 2, 6, 12][attempt])
            r = session.get(url, params=params, headers=headers, timeout=(12, 70))
            require(r.url.split("?")[0] == url, "Unexpected path")
            if r.status_code in (404, 410) and params is None:
                return dict(status=r.status_code), None
            if r.status_code == 429:
                sleep(40)
            r.raise_for_status()
            require(r.status_code == 200 and 0 < len(r.content) < 20000000, name + " response")
            return details(name, r.content, r.headers.get("Last-Modified")), r.content
        except requests.RequestException:
            if attempt == 3:
                raise
