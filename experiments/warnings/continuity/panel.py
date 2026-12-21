"""Consecutive-year histories, locked calendars, and original out-of-training predictions."""

from pathlib import Path
from io import BytesIO
import gzip
import json
import sys

import numpy as np
import pandas as pd

from cache import PREFIX, NEW, HOURS, OLD

HERE = Path(__file__).resolve().parent
ROLL = HERE.parent / "epochs"
sys.path.insert(0, str(ROLL))
from fit import prior, TASKS, K, OFFSET, PROTOCOL, digest, require, design, hour, stamp
from archives import sha

PLAN = "3b4ac174ee89d2acf2f08d26e2599a4ce476200af2fc85ee47f1b35abb0523ed"
ORIGINAL = {
    "early": "3979a5186731d29c6eac3a39e8b73cfe6d733e4f2fd6c4d54db8b3c55b62a5b9",
    "historical": "a1c2ecdecbc47297ebe0755a578e0f17202b5e97e6c7c0aa1d1cdf6b626ed8ca",
    "recent": "7ba9ffbf948fcff9b220d52a7b61422914cf037b625886115e269bd6e0b358de",
}
BANDS = {"interval1": (1985, 1996), "interval2": (2010, 2022), "extension": (2026, 2026)}
NAMES = {y: name for name, (a, b) in {**prior.BENCH, **BANDS}.items() for y in range(a, b + 1)}
FIRST = hour(1963)
FALLBACKS = ("native", "inclusive", "linear", "climate")
FIELDS = (*FALLBACKS, "strict", "missing")


def arguments(p, scoring=False):
    for k in ("cache", "history", "recent", "extra", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    if scoring:
        for k in ("rolling", "forecasts"):
            p.add_argument("--" + k, type=Path, required=True)
    return p


def support(args, last=2026):
    require(
        digest(HERE / "protocol.md") == PLAN and digest(ROLL / "protocol.md") == PROTOCOL,
        "Design lock",
    )
    require(sorted(NAMES) == list(range(1975, 2027)), "Continuity")
    cfg = design()
    annual = {**prior.manifest()["years"], **cfg["years"]}
    require(annual["2010"]["sha256"] == OLD, "2010 lock")
    arrays = []
    for y in range(1963, last + 1):
        path = (
            args.cache
            if y < 1985
            else args.history
            if y < 2010
            else args.extra
            if y in (2010, 2026)
            else args.recent
        )
        src = path / (NEW if y == 2026 else f"omni2_{y}.dat")
        buf = src.read_bytes()
        expected = PREFIX if y == 2026 else annual[str(y)]["sha256"]
        require(sha(buf) == expected, "Annual lock " + str(y))
        n = HOURS if y == 2026 else hour(y + 1) - hour(y)
        mat = np.loadtxt(BytesIO(buf), usecols=[0, 1, 2, *cfg["feature_columns"], 38])
        t = np.arange(n)
        require(
            len(mat) == n
            and np.all(mat[:, 0] == y)
            and np.all(mat[:, 1] == 1 + t // 24)
            and np.all(mat[:, 2] == t % 24),
            "Time grid " + str(y),
        )
        arrays.append(mat[:, 3:])
    all_fields = np.vstack(arrays)
    x = all_fields[:, :5].copy()
    x[np.isclose(x, cfg["fill_codes"], atol=0.001)] = np.nan
    raw = all_fields[:, 5]
    k = np.rint(0.3 * raw)
    require(np.isfinite(x[:, 0]).all() and not np.isinf(x).any(), "Missing Dst or infinite input")
    require(
        np.array_equal(raw, np.rint(k * 10 / 3))
        and (k >= 0).all()
        and (k <= 27).all()
        and (np.ptp(raw.reshape(-1, 3), axis=1) == 0).all(),
        "Kp code",
    )
    require(len(x) == stop(last) - FIRST, "Length")
    return x, k / 3


def stop(year):
    return hour(2026, 10, 1) if year == 2026 else hour(year + 1)


def schedule(year, task, lead):
    # An entry window includes t+lead-1 and excludes t+lead.
    return np.arange(hour(year), stop(year) - lead + int(task == "entry"), 3, dtype="int64")


def key(year, task, k):
    issues = schedule(year, task, k)
    return dict(
        era=NAMES[year],
        task=task,
        lead=k,
        issue_utc=[stamp(t) for t in issues],
        target_utc=[stamp(t + k - OFFSET[task]) for t in issues],
    )


def unpack(src, name):
    plain = src / (name + ".csv")
    if plain.exists():
        return plain.read_bytes()
    with gzip.open(src / (name + ".csv.gz"), "rb") as f:
        return f.read(64 * 1024**2)


def forecasts(args, through=2026):
    """Only issued rows. Trim original panels to the same within-year test convention."""
    for name, (first, last) in sorted({**prior.BENCH, **BANDS}.items(), key=lambda x: x[1]):
        if first > through:
            break
        if name in ORIGINAL:
            data = unpack(args.rolling, name)
            require(sha(data) == ORIGINAL[name], name + " prediction hash")
        else:
            receipt = json.loads((args.forecasts / (name + ".json")).read_bytes())
            require(receipt["protocol"] == PLAN and receipt["band"] == name, "Fit receipt")
            data = unpack(args.forecasts, name)
            require(sha(data) == receipt["sha256"], "New forecast seal")
        frame = pd.read_csv(BytesIO(data), float_precision="round_trip")
        require(
            (frame.era == name).all()
            and len(frame) == frame.groupby(["issue_utc", "task", "lead"]).ngroups,
            "Forecast membership",
        )
        grouped = frame.groupby([frame.issue_utc.str[:4].astype(int), "task", "lead"], sort=False)
        require(len(grouped) == 9 * (last - first + 1), "Fold count")
        for y in range(first, min(through, last) + 1):
            result = {}
            for task in TASKS:
                for lead in K:
                    base = key(y, task, lead)
                    rows = grouped.get_group((y, task, lead))
                    n = len(base["issue_utc"])
                    selected = rows.iloc[:n]
                    require(
                        len(rows) == n
                        or (
                            name in ORIGINAL
                            and y < last
                            and len(rows) == (hour(y + 1) - hour(y)) // 3
                        ),
                        "Boundary trimming",
                    )
                    require(
                        selected.issue_utc.tolist() == base["issue_utc"]
                        and selected.target_utc.tolist() == base["target_utc"],
                        "Test keys",
                    )
                    d = {field: selected[field].to_numpy() for field in FIELDS}
                    require(
                        np.array_equal(np.isfinite(d["strict"]), d["missing"] == 0)
                        and np.isfinite([d[u] for u in FALLBACKS]).all(),
                        "Coverage",
                    )
                    require(
                        np.array_equal(
                            np.where(d["missing"] == 0, d["native"], np.nan),
                            d["strict"],
                            equal_nan=True,
                        ),
                        "Gate",
                    )
                    if task == "entry":
                        require(
                            all(((0 <= d[v]) & (d[v] <= 1)).all() for v in FALLBACKS), "Probability"
                        )
                    result[task, lead] = d
            yield y, result
