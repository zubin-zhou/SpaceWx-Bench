"""Retrieve the additional pinned OMNI input. Later extensions require a verified prefix digest."""

import argparse
from hashlib import sha256
from pathlib import Path
from urllib.request import Request, urlopen

BASE = "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/"
STAMP = "Wed, 25 Nov 2026 19:08:39 GMT"
PREFIX = "cd1d89086d480df73f92e94cdf33e62d5fe93b223755ecfb79a4863bd641895f"
OLD = "5a70010684b553f740b95b31fb56d6ab99b0d545c6f02b11dd84141bbd8b60cb"
HOURS = 273 * 24
NEW = "omni2_2026_Jan-Sep.dat"


def require(ok, why):
    if not ok:
        raise ValueError(why)


def obtain(out, year):
    require(year in (2010, 2026), "Only prescribed editions")
    hours = 8760 if year == 2010 else HOURS
    src = f"omni2_{year}.dat"
    path = out / (NEW if year == 2026 else src)
    size = hours * 328
    if path.exists():
        buf = path.read_bytes()
    else:
        u = BASE + src
        headers = {"User-Agent": "SpaceWx-Bench/continuity", "Accept-Encoding": "identity"}
        if year == 2026:
            headers["If-Unmodified-Since"] = STAMP
        request = Request(u, headers=headers)
        with urlopen(request, timeout=80) as response:
            require(response.url == u and response.status == 200, "Request failed")
            if year == 2026:
                require(
                    response.getheader("Last-Modified") == STAMP,
                    "The historical 2026 file changed. Supply the pinned research prefix.",
                )
            buf = response.read(size)
    expected = PREFIX if year == 2026 else OLD
    h = sha256(buf).hexdigest()
    require(len(buf) == size and buf.count(b"\n") == hours, "Unexpected annual format")
    for j, line in enumerate(buf.splitlines()):
        require(tuple(map(int, line.split()[:3])) == (year, 1 + j // 24, j % 24), "UTC key")
    print(path.name, len(buf), h)
    require(h == expected, "Wrong content for " + path.name)
    if not path.exists():
        with path.open("xb") as f:
            f.write(buf)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    p.add_argument("--year", type=int, choices=[2010, 2026])
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    for y in [a.year] if a.year else (2010, 2026):
        obtain(a.out, y)
