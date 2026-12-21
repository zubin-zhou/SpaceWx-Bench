"""Acquire the locked D3 inputs and build issue grids from clocks and orbital geometry."""
import argparse
import csv
import hashlib
import json
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import URLError
from urllib.request import Request, urlopen

HERE = Path(__file__).resolve().parent
LOCK = "e79cd6a7d2058441816784311456c4791b9db4e2d5a5a9b0b6ad82c277eefd17"
PROTOCOL = "2f75ae6e6f96be6b1cc189bfcd2446a51828bd9c091f9608176451b2702884c4"
PANELS = ("solo", "psp", "solo_later", "pvo")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def hashfile(path):
    return digest(path.read_bytes())


def design():
    require(hashfile(HERE / "lock.json") == LOCK, "Input design changed")
    require(hashfile(HERE / "protocol.md") == PROTOCOL, "Protocol changed")
    return json.loads((HERE / "lock.json").read_bytes())


def read(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(path, rows):
    with path.open("x", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def save(path, obj):
    with path.open("x", encoding="utf-8", newline="\n") as f:
        json.dump(obj, f, indent=2, allow_nan=False)
        f.write("\n")


def vectors(b):
    return json.loads(b)["result"].split("$$SOE")[1].split("$$EOE")[0]


def validate(b, item):
    if "vector_sha256" in item:
        require(digest(vectors(b).encode("ascii")) == item["vector_sha256"],
                "Changed vector table: " + item["file"])
    else:
        require(digest(b) == item["sha256"], "Changed input bytes: " + item["file"])
    if "sha1" in item:
        require(hashlib.sha1(b).hexdigest() == item["sha1"], "PVO archive SHA-1")


def read_transfer(stream, item):
    if item["file"] == "solo_merged_hr2026.txt":
        # The 5,088 COHO hours through 31 July were frozen before year end.
        # The SHA-256 from the original design still has to match exactly.
        data = stream.read(686880)
        validate(data, item)
        return data
    return stream.read()


def download(item):
    url = item["url"]
    require(url.startswith(("https://spdf.gsfc.nasa.gov/pub/data/",
                            "https://ssd.jpl.nasa.gov/api/horizons.api?")), "Unknown provider")
    for attempt in range(3):
        try:
            with urlopen(Request(url, headers={"User-Agent": "SpaceWx-Bench/transfer-v1"}),
                         timeout=70) as reply:
                require(reply.status == 200 and reply.url == url, "Unexpected source or status")
                return read_transfer(reply, item)
        except (URLError, TimeoutError, ConnectionError):
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def raw(folder, role):
    spec = design()["inputs"][role]
    b = (folder / spec["file"]).read_bytes()
    validate(b, spec)
    return b


def fetch(folder, original, live=False, offline=False):
    specs = design()["inputs"]
    folder.mkdir(exist_ok=True, parents=True)

    def one(key):
        spec = specs[key]
        dest = folder / spec["file"]
        cached = original / spec["file"] if original else None
        if dest.is_file():
            b = dest.read_bytes()
        elif cached and cached.is_file():
            b = cached.read_bytes()
        elif offline:
            raise FileNotFoundError("Missing historical input "+spec["file"])
        elif "vector_sha256" in spec and not live:
            import sys
            sys.path.insert(0, str(HERE.parents[1] / "benchmark/c5/core"))
            from frozen_vectors import extract
            b = extract(spec["file"], spec["vector_sha256"])
        else:
            b = download(spec)
        validate(b, spec)
        if not dest.exists():
            with dest.open("xb") as f:
                f.write(b)
        return len(b)

    # Respect the Horizons API's single-query convention.
    vector_names = [k for k in specs if "vector_sha256" in specs[k]]
    lengths = [one(k) for k in vector_names]
    with ThreadPoolExecutor(max_workers=3) as pool:
        lengths.extend(pool.map(one, [k for k in specs if k not in vector_names]))
    manifest = raw(folder, "pvo_inventory").decode("ascii").splitlines()
    for spec in specs.values():
        if "sha1" in spec:
            require(any(line.split() == [spec["sha1"], spec["file"]] for line in manifest),
                    "PVO file is absent from historical inventory")
    print(f"Verified {len(lengths)} inputs, {sum(lengths)} bytes including Horizons wrappers.")


def hour(t):
    return int(datetime.fromisoformat(t.replace("Z", "+00:00")).timestamp()) // 3600


def stamp(h):
    return datetime.fromtimestamp(int(h)*3600, tz=timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def trajectory(folder, name):
    import numpy as np
    rows = [line.split(",") for line in vectors(raw(folder, name+"_orbits")).strip().splitlines()]
    tdb = np.array([float(r[0]) for r in rows])
    unix_min = np.rint(((tdb - 2440587.5) * 86400 - 69.184) / 60).astype("int64")
    require(np.all(np.diff(unix_min) == 360) and np.all(unix_min % 60 == 0),
            "Expected six-hourly JPL trajectory in UTC")
    xyz = np.array([[float(v) for v in row[2:5]] for row in rows])
    radii = np.linalg.norm(xyz, axis=1) / 149597870.7
    require(np.isfinite(radii).all(), "Nonfinite JPL positions")
    return unix_min // 60, radii


def arcs_for(folder, panel):
    """Return contiguous [start, end) blocks. PVO has a single fixed interval."""
    if panel == "pvo":
        return [(hour("1987-01-01T00:00:00Z"), hour("1992-01-01T00:00:00Z"), None)]
    t, r = trajectory(folder, panel)
    if panel == "solo_later":
        arc = design()["solo_arc"]
        return [(max(hour(arc["start"]), hour("2026-01-01T00:00:00Z")),
                 min(hour(arc["end"]), hour("2026-08-01T00:00:00Z")), arc["orbit"])]
    from scipy.signal import find_peaks
    peaks, _ = find_peaks(r, distance=(40 if panel == "psp" else 75)*4, prominence=0.04)
    arcs = []
    for a, b in zip(peaks[:-1], peaks[1:]):
        if t[a] >= hour("2023-01-01T00:00:00Z"):
            day = stamp(t[a+r[a:b].argmin()])[:10].replace("-", "")
            arcs.append((int(t[a]), int(t[b]), f"{panel}_{day}"))
    require(len(arcs) == (6 if panel == "solo" else 11), "Unexpected development arcs")
    return arcs


def make_calendar(folder, panel):
    import numpy as np
    rows = []
    if panel != "pvo":
        times, radii = trajectory(folder, panel)
    for left, right, block in arcs_for(folder, panel):
        t = np.arange(left+25, right-25+1)
        if panel != "pvo":
            r = np.interp(t-1.5, times, radii, left=np.nan, right=np.nan)
            require(np.isfinite(r).all(), "Missing orbit geometry")
            t = t[(r >= .32) & (r < .8)]
        for h in t:
            key = stamp(h)
            rows.append(dict(group=block or key[:4], issue_utc=key, target_utc=stamp(h+24)))
    require(len({r["issue_utc"] for r in rows}) == len(rows) > 0, "Invalid schedule")
    days = [r["issue_utc"][:10] for r in rows if r["issue_utc"][11:13] == "00"]
    if panel == "solo_later":
        require(days == design()["solo_arc"]["midnights"], "Eligibility differs from geometry screen")
    if panel in ("solo", "psp"):
        require(len(days) == (522 if panel == "solo" else 818), "Changed midnight support")
    return rows


def calendars(folder, out):
    import platform
    import numpy as np
    import scipy
    out.mkdir(parents=True, exist_ok=False)
    files = {}
    for panel in PANELS:
        rows = make_calendar(folder, panel)
        path = out / (panel+"-calendar.csv")
        write(path, rows)
        files[path.name] = hashfile(path)
        print(panel, len(rows), "scheduled hours")
    save(out / "calendars.json", dict(protocol=PROTOCOL, lock=LOCK, files=files,
                                      python=platform.python_version(), numpy=np.__version__,
                                      scipy=scipy.__version__))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=("fetch", "calendars"))
    parser.add_argument("--cache", type=Path, required=True)
    parser.add_argument("--original", type=Path, help="Earlier D3 observation cache (optional)")
    parser.add_argument("--live-horizons", action="store_true",
                        help="Request JPL live, requiring the original table hashes")
    parser.add_argument("--offline",action="store_true",help="Validate existing local sources only")
    parser.add_argument("--out", type=Path, help="Fresh study directory for calendars")
    args = parser.parse_args()
    if args.step == "fetch":
        fetch(args.cache, args.original, args.live_horizons,args.offline)
    elif args.out:
        calendars(args.cache, args.out)
    else:
        parser.error("calendars requires --out")
