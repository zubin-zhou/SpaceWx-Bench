"""Fixed release inputs and time keys for index-entry warnings.

The 26 annual OMNI2 source files stay local. Reuse a verified cache or
download precisely those versions. Forecast decoding needs no observations.
"""

import argparse
from calendar import isleap
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime, timedelta
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
from urllib.request import Request, urlopen

import numpy as np

HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "dst-history"
ERAS = {"early": (1975, 1984), "historical": (1997, 2009), "recent": (2023, 2025)}
LEADS = (24, 48, 72)
NETS = ("conv24", "conv72", "convDst", "convSW", "convMask", "convLate", "patch24", "patch72")
DESIGN = "9843fa772edd2cc34f780df504b7b4534cbce32150b7319237734ac754a1bc0b"
ROLL = "d048ae20b4428553f3780a25a018a69c03c6e215315e7d4e117e03654a66fb89"
NETWORK = "b821f82474778b5ed5011a6eb4be941d51471e56c0ccf9bf4d8efb668ca591bc"
RAW = {
    "decision/lock.json": "91a8d9b1e9e1a01b1c99a5d6360b12c4455e638d38d26ef651a945762a8933b4",
    "lock.json": "df07e9446e62fad61617004a2942e798a4b71003700963a4b3ab7698389e7d73",
}
FOLDERS = {"early": "decision", "historical": "early", "recent": "omni"}
SHARED = {"reuse_native": "native", "reuse_linear": "now_linear", "reuse_climate": "now_climate"}


def need(q, why):
    if not q:
        raise ValueError(why)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def lock(path, h):
    raw = path.read_bytes()
    need(sha256(raw).hexdigest() == h, "Changed file " + path.name)
    return json.loads(raw)


def save(path, data):
    with path.open("x", encoding="utf8", newline="\n") as f:
        json.dump(data, f, indent=2, allow_nan=False)
        f.write("\n")


def table(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            need(r.keys() == rows[0].keys(), "Inconsistent table")
            w.writerow(r)


def stamp(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def hours(y):
    return (365 + int(isleap(y))) * 24


def scheme(era):
    first, last = ERAS[era]
    origin = datetime(first, 1, 1)
    stop = (datetime(last + 1, 1, 1) - origin).days * 24
    cutoff = (datetime(first, 12, 5) - origin).days * 24
    # Each forecast's target window starts at one point on this common axis.
    start = np.arange(48, stop - 23, 3)
    validation = start + 25 < cutoff
    testing = start >= hours(first)
    need(start[validation][-1] + 25 < cutoff < start[testing][0] - 48, "Embargo")
    need(start[-1] + 24 == stop and not (validation & testing).any(), "Right edge")
    return origin, start, validation, testing


def catalog():
    need(digest(HERE / "protocol.md") == DESIGN, "Study design")
    records = {}
    for k, h in RAW.items():
        records.update(lock(ARCHIVE / k, h)["years"])
    return {
        year: records[str(year)] for first, last in ERAS.values() for year in range(first, last + 1)
    }


def location(cache, era, year):
    return cache / FOLDERS[era] / f"omni2_{year}.dat"


def acquire(cache, download):
    inventory = catalog()
    stages = {y: e for e, (a, z) in ERAS.items() for y in range(a, z + 1)}

    def one(item):
        y, info = item
        path = location(cache, stages[y], y)
        if not path.is_file():
            need(download, "Missing " + path.name)
            server = info["url"]
            need(
                server == "https://spdf.gsfc.nasa.gov/pub/data/omni/low_res_omni/" + path.name,
                "Provider changed",
            )
            data = None
            for host in ("spdf", "cdaweb", "spdf"):
                url = server.replace("spdf.gsfc", host + ".gsfc", 1)
                req = Request(
                    url, headers={"Accept-Encoding": "identity", "User-Agent": "SpaceWx-Bench"}
                )
                try:
                    with urlopen(req, timeout=80) as src:
                        need(src.url == url and src.status == 200, "Unexpected redirect")
                        data = src.read(info["size"] + 1)
                except OSError:
                    continue
                if sha256(data).hexdigest() == info["sha256"]:
                    break
            need(
                data and sha256(data).hexdigest() == info["sha256"],
                "Unavailable revision " + path.name,
            )
            path.parent.mkdir(exist_ok=True, parents=True)
            with path.open("xb") as f:
                f.write(data)
        need(path.stat().st_size == info["size"] and digest(path) == info["sha256"], "Source hash")
        return path.stat().st_size

    with ThreadPoolExecutor(max_workers=3) as pool:
        sizes = list(pool.map(one, inventory.items()))
    print(len(sizes), "annual files", sum(sizes), "bytes")


def entries(cache, era, calibration=False):
    """Read only the initial year during calibration. Return hour offsets."""
    all_years = catalog()
    first, last = ERAS[era]
    rows = []
    for year in range(first, (first if calibration else last) + 1):
        path = location(cache, era, year)
        data = path.read_bytes()
        need(sha256(data).hexdigest() == all_years[year]["sha256"], "Observation lock")
        t = np.loadtxt(io.BytesIO(data), usecols=(0, 1, 2, 40), dtype=np.int64)
        h = np.arange(hours(year))
        need(
            t.shape == (len(h), 4)
            and (t[:, 0] == year).all()
            and (t[:, 1] == 1 + h // 24).all()
            and (t[:, 2] == h % 24).all()
            and np.max(abs(t[:, 3])) < 9999,
            "Dst year",
        )
        rows.append(t[:, 3])
    dst = np.concatenate(rows)
    if calibration:
        dst = dst[: (datetime(first, 12, 5) - datetime(first, 1, 1)).days * 24 - 1]
    active = np.flatnonzero(dst <= -50)
    events = active[np.diff(active, prepend=-1) > 24]
    need((np.diff(events) > 24).all(), "Entry separation")
    return events


def decode(rolling, network, era):
    meta = lock(rolling / "forecast.json", ROLL)
    nets = lock(network / "manifest.json", NETWORK)
    origin, start, _, _ = scheme(era)
    p = rolling / (era + ".csv")
    data = p.read_bytes() if p.is_file() else gzip.decompress(p.with_suffix(".csv.gz").read_bytes())
    need(sha256(data).hexdigest() == meta["files"][era], "Tabular predictions")
    file = network / (era + ".npy")
    need(digest(file) == nets["panels"][era]["sha256"], "Network predictions")
    cube = np.load(file, allow_pickle=False, mmap_mode="r")
    need(
        tuple(nets["methods"]) == NETS
        and nets["seeds"] == [11, 37, 71]
        and list(cube.shape) == nets["panels"][era]["shape"]
        and cube.dtype == np.dtype("<f4"),
        "Forecast tensor",
    )
    records = {k: [] for k in LEADS}
    for r in csv.DictReader(
        io.TextIOWrapper(io.BytesIO(data), encoding="utf8", newline=""), strict=True
    ):
        if r["task"] == "entry":
            records[int(r["lead"])].append(r)
    result = {}
    for k in LEADS:
        cur = records[k]
        i = (start - k + 24) // 3
        need(
            i.min() >= 0 and i.max() == len(cur) - 1 and np.array_equal(3 * i + k - 24, start),
            "Unaligned forecast",
        )
        for j, r in enumerate(cur):
            issue = origin + timedelta(hours=j * 3)
            need(
                r["era"] == era
                and r["issue_utc"] == stamp(issue)
                and r["target_utc"] == stamp(issue + timedelta(hours=k - 24)),
                "Forecast key",
            )
        d = {
            name: np.array([float(r[name] or "nan") for r in cur])[i]
            for name in ("native", "inclusive", "climate", "linear", "strict")
        }
        missing = np.array([int(r["missing"]) for r in cur])[i]
        ok = missing == 0
        need(
            np.array_equal(d["strict"][ok], d["native"][ok]) and np.isnan(d["strict"][~ok]).all(),
            "Strict forecasts",
        )
        col = nets["order"].index("entry" + str(k))
        a = cube[i, col].astype(np.float64).mean(axis=2)
        d.update({m: a[:, j] for j, m in enumerate(NETS)})
        result[k] = d
    return result


def policies(data, k):
    d = data[k]
    strict = d["strict"]
    carried = strict.copy()
    for earlier in LEADS:
        if earlier > k:
            carried = np.where(np.isnan(carried), data[earlier]["strict"], carried)
    p = {name: v for name, v in d.items() if name != "strict"}
    p["silent"] = np.nan_to_num(strict, nan=0.0)
    for name, base in SHARED.items():
        last = d[base.removeprefix("now_")]
        now = np.where(np.isnan(strict), last, strict)
        need(np.array_equal(p.setdefault(base, now), now), "Unmatched fallback")
        p[name] = np.where(np.isnan(carried), last, carried)
        if k == 72:
            need(np.array_equal(now, p[name]), "No previous issue")
    need(len(p) == 18 and all(np.all((v >= 0) & (v <= 1)) for v in p.values()), "Service range")
    return p


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("cache", type=Path)
    p.add_argument("--download", action="store_true")
    a = p.parse_args()
    acquire(a.cache, a.download)
