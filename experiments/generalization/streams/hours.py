"""Form the paired RTSW and OMNI input grid. Never open the test labels here."""

import argparse
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.error import URLError
from zipfile import ZipFile

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
LOCK = HERE.parent / "dst-history/lock.json"
PROOF = HERE.parent / "magnet/training-label-provenance.json"
CHECKS = {
    HERE / "protocol.md": "f906819baacbefcea1b4625e6cc927ae826e8933c3756d8aaadf8470ac32c7da",
    LOCK: "df07e9446e62fad61617004a2942e798a4b71003700963a4b3ab7698389e7d73",
    PROOF: "411bd2dc1e30bc39fb7ed43287553853fc9d58da87092fdc8745caf716e95d64",
}
ZIPS = {
    "public": "0e26ae15e32f89e8f29dd8a78807fe3c72de9bd8bc83de4b3618811b29a57569",
    "private": "91da0ee5bc82e9040029ecfafc4407a279e85a5b6fc5556fec7621d443cd8227",
}
DATES = {
    "train_a": ("1998-02-16", "2000-01-01"),
    "test_a": ("2001-06-01", "2004-05-01"),
    "test_b": ("2011-01-01", "2013-06-01"),
    "test_c": ("2019-06-01", "2020-11-01"),
}
START = {
    name: datetime.fromisoformat(x).replace(tzinfo=timezone.utc) for name, (x, _) in DATES.items()
}
N = {
    k: (datetime.fromisoformat(y) - datetime.fromisoformat(x)).days * 24
    for k, (x, y) in DATES.items()
}
TEST = tuple(k for k in N if k.startswith("test_"))
SENSORS = ["speed", "density", "bz_gsm", "bt"]
COLUMNS = [24, 23, 16, 8]
FILLS = [9999, 999.9, 999.9, 999.9]
MINUTES = {"M1": 1, "M45": 45, "M60": 60}
FEEDS = ("M45", "O", "M1", "M60")
LAGS = (24, 48, 72)


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def digest(p):
    h = sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1024**2), b""):
            h.update(chunk)
    return h.hexdigest()


def identity(x):
    x = np.asarray(x, dtype="<f8").copy()
    x[np.isnan(x)] = np.nan
    return sha256(x.tobytes()).hexdigest()


def write(p, data):
    with p.open("xb") as f:
        f.write((json.dumps(data, indent=2, allow_nan=False) + "\n").encode())


def design():
    for p, h in CHECKS.items():
        need(digest(p) == h, "Changed reference " + p.name)
    cfg = json.loads(LOCK.read_bytes())
    need(cfg["feature_columns"][1:] == COLUMNS and cfg["fill_codes"][1:] == FILLS, "OMNI2 mapping")
    return cfg


def dates(period, h):
    return START[period] + timedelta(hours=int(h))


def stamp(period, h):
    return dates(period, h).strftime("%Y-%m-%dT%H:%M:%SZ")


def indices(period, lead):
    # A target at key h finishes 1 h and 30 s later. Last key must be <= N-2.
    need(lead in LAGS, "Unspecified lead")
    begin, step = (25, 1) if period == "train_a" else (27, 3)
    v = np.arange(begin, N[period] - 1 - lead, step, dtype=np.int64)
    need(v.min() - 25 >= 0 and v.max() + lead + 1 < N[period], "Boundary")
    return v


def keys(s, divisor):
    t = pd.to_timedelta(s).to_numpy(dtype="timedelta64[ns]").view("<i8")
    scale = 1_000_000_000 * divisor
    need(not (t < 0).any() and not np.any(t % scale), "Non-integral time")
    return t // scale


def training_labels(archive):
    proof = json.loads(PROOF.read_bytes())
    with ZipFile(archive) as z:
        b = z.read("public/dst_labels.csv")
    need(
        sha256(b).hexdigest() == proof["zenodo_public_archive"]["label_member_sha256"],
        "Training member",
    )
    y = pd.read_csv(BytesIO(b))
    y = y[y.period == "train_a"]
    hours = keys(y.timedelta, 3600)
    take = hours < N["train_a"]
    need(np.array_equal(hours[take], np.arange(N["train_a"])), "Training label grid")
    vals = y.dst.to_numpy(dtype=float)[take]
    need(np.isfinite(vals).all() and np.array_equal(np.rint(vals), vals), "Training labels")
    canonical = "".join(f"{dates('train_a', k).isoformat()},{int(v)}\n" for k, v in enumerate(vals))
    h = sha256(canonical.encode("ascii")).hexdigest()
    need(
        h == proof["magnet_hour_value_sha256"] == proof["noaa_hour_value_sha256"],
        "Historical label match",
    )
    need(
        all(
            datetime.fromisoformat(r["last_modified"]) < START["test_a"]
            for r in proof["historical_final_versions"].values()
        ),
        "Final label versions",
    )
    return vals, h


def read_minutes(archive, side):
    spans = ["train_a"] if side == "public" else list(TEST)
    x = {k: np.full((60 * N[k], 4), np.nan, dtype=np.float64) for k in spans}
    seen = {k: np.zeros(60 * N[k], bool) for k in spans}
    with ZipFile(archive) as z, z.open(side + "/solar_wind.csv") as f:
        for a in pd.read_csv(
            f,
            chunksize=180000,
            usecols=["period", "timedelta", *SENSORS],
            float_precision="round_trip",
        ):
            if side == "private":
                need(a.period.isin(spans).all(), "Unknown test segment")
            for k, d in a[a.period.isin(spans)].groupby("period", sort=False):
                ix = keys(d.timedelta, 60)
                if k == "train_a":
                    need((ix < 1201 * 24 * 60).all(), "Train segment length")
                else:
                    need((ix < N[k] * 60).all(), "Test segment length")
                take = ix < 60 * N[k]
                ix = ix[take]
                v = d[SENSORS].to_numpy(dtype=np.float64)[take]
                need(not np.any(np.isinf(v)), "Infinite minute")
                if len(np.unique(ix)) < len(ix):
                    unique, first, back = np.unique(ix, return_index=True, return_inverse=True)
                    need(
                        np.array_equal(v, v[first][back], equal_nan=True),
                        "Conflicting duplicate minute",
                    )
                    ix, v = unique, v[first]
                prior = seen[k][ix]
                need(
                    np.array_equal(x[k][ix[prior]], v[prior], equal_nan=True), "Conflicting minute"
                )
                seen[k][ix] = True
                x[k][ix] = v
    result = {}
    for k, a in x.items():
        ok = np.isfinite(a).all(axis=1)
        # Accumulate in minute order in contiguous storage, independently of file chunks.
        total = ok.reshape(-1, 60).sum(axis=1)
        sums = np.where(ok[:, None], a, 0.0).reshape(-1, 60, 4).sum(axis=1)
        means = np.divide(
            sums, total[:, None], out=np.full_like(sums, np.nan), where=total[:, None] > 0
        )
        need(np.any(ok) and np.any(total >= 45), "No admitted input hours")
        data = {
            source: np.where(total[:, None] >= goal, means, np.nan)
            for source, goal in MINUTES.items()
        }
        meta = dict(
            minutes=int(seen[k].sum()),
            joint=int(ok.sum()),
            outside_table1=int(
                (
                    ok
                    & (
                        (a[:, 0] < 200)
                        | (a[:, 0] > 2000)
                        | (a[:, 1] < 0)
                        | (a[:, 1] > 200)
                        | (np.abs(a[:, 2]) > 200)
                        | (a[:, 3] < 0)
                        | (a[:, 3] > 200)
                    )
                ).sum()
            ),
        )
        result[k] = (data, meta)
    return result


def pull(cache, year, info):
    path = cache / f"omni2_{year}.dat"
    errors = []
    for host in ("cdaweb", "spdf"):
        url = f"https://{host}.gsfc.nasa.gov/pub/data/omni/low_res_omni/{path.name}"
        try:
            with urlopen(
                Request(url, headers={"User-Agent": "SpaceWx-Bench/streams"}), timeout=60
            ) as r:
                need(r.status == 200 and r.url == url, "New source")
                b = r.read(info["size"] + 1)
        except (URLError, TimeoutError, ConnectionError) as e:
            errors.append(str(e))
            continue
        if sha256(b).hexdigest() == info["sha256"]:
            cache.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as out:
                out.write(b)
            return path
        errors.append("Digest mismatch")
    raise ValueError((path.name, errors))


def omni(period, years, folders, download):
    begin = START[period]
    end = dates(period, N[period] - 1)
    parts = []
    hashes = {}
    for y in range(begin.year, end.year + 1):
        info = years[str(y)]
        name = f"omni2_{y}.dat"
        path = next((d / name for d in folders if (d / name).is_file()), None)
        if path is None and download:
            path = pull(folders[0], y, info)
        need(path and digest(path) == info["sha256"], "Missing or changed " + name)
        hashes[name] = info["sha256"]
        # No index columns from the evaluation period other than year, day and hour.
        x = np.loadtxt(path, usecols=[0, 1, 2, *COLUMNS])
        first = datetime(y, 1, 1, tzinfo=timezone.utc)
        days = (first.replace(year=y + 1) - first).days
        idx = np.arange(days * 24)
        need(
            len(x) == len(idx)
            and (x[:, 0] == y).all()
            and (x[:, 1] == idx // 24 + 1).all()
            and (x[:, 2] == idx % 24).all(),
            "OMNI2 time index",
        )
        left = max(0, int((begin - first).total_seconds()) // 3600)
        right = min(len(x), int((end - first).total_seconds()) // 3600 + 1)
        a = x[left:right, 3:].copy()
        need(np.isfinite(a).all(), "OMNI2 non-finite raw entry")
        a[(a == FILLS).any(axis=1)] = np.nan
        parts.append(a)
    x = np.vstack(parts)
    need(x.shape == (N[period], 4), "OMNI2 length")
    return x, hashes


def build(magnet, folders, out, download=False):
    d = design()
    out.mkdir(exist_ok=False, parents=True)
    receipt = {"protocol": CHECKS[HERE / "protocol.md"], "archives": {}, "segments": {}}
    for name, h in ZIPS.items():
        p = magnet / (name + ".zip")
        need(digest(p) == h, "Incorrect MagNet archive " + name)
        receipt["archives"][name] = h
        if name == "public":
            lab, source = training_labels(p)
            receipt["training_values"] = source
        for period, (data, details) in read_minutes(p, name).items():
            data["O"], files = omni(period, d["years"], folders, download)
            receipt["archives"].update(files)
            meta = {
                "hours": N[period],
                "inputs": {
                    k: dict(complete=int(np.isfinite(v).all(axis=1).sum()), sha256=identity(v))
                    for k, v in data.items()
                },
                **details,
            }
            if period == "train_a":
                data["labels"] = lab
            np.savez(out / (period + ".npz"), **data)
            receipt["segments"][period] = meta
    need(set(receipt["segments"]) == set(DATES), "Partial set")
    write(out / "hours.json", receipt)
    print("Prepared four input panels without verification labels", digest(out / "hours.json"))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--magnet", type=Path, required=True)
    p.add_argument("--omni", type=Path, required=True, action="append")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--download", action="store_true", help="Fetch missing locked OMNI2 years")
    a = p.parse_args()
    build(a.magnet, a.omni, a.out, a.download)
