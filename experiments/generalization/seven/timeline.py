"""Seven scheduled decisions for the same Kp bins and daily Ap. UTC seconds throughout."""

from datetime import datetime, timedelta
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "decade"))
from pair import content, require, digest

INPUTS = {
    "protocol.md": "4f145e5a0a4faa222fb1da7d7e0f561607e15ac7856282fd47a0a41a02db3125",
    "curation.md": "898d464ac20185b6269ff67e755d65ea48fc51d0ee0641290e3cd0de73b1cd5c",
    "../kp/data/updates.csv": "4608ece4d429a2f53b72fa3cdb9346ff2c8dece23450a51720e244c215752a11",
    "../kp/data-2026/updates.csv": "39f8efc50f808a15aa1303e7b0464d10c881263a8ff8656b57b96ae62983e451",
    "evening.csv": "fc619c14f75b689ff4413ef1821c8e839a66121f5c05fbf52688024bde31f61a",
}
LABELS = {
    "../kp/data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    "../kp/data-2026/observations.csv": "b013ac067e6c6f30f8597d05fcf3bc60eebf04676e1aca54a4b4eb42043c34cf",
    "../dispatch/data/gfz.csv": "333eb082c4be9134843ef09090ce0d4f24daa1f225634b803664ca1b4270582c",
}
FIRST = datetime(2023, 1, 1)
END = datetime(2026, 10, 1)
DAYS = tuple(FIRST + timedelta(days=j) for j in range((END - FIRST).days))
PERIODS = {"2023-25": range(1096), "2026": range(1096, 1369), "2026-Jan4": range(1099, 1369)}
EVENING = (0, 3, 6)
TWICE = (1, 2, 4, 5)
ALL = tuple(range(7))
TIMES = np.array(
    [
        -50 * 3600,
        -47 * 3600 - 1800,
        -35 * 3600 - 1800,
        -26 * 3600,
        -23 * 3600 - 1800,
        -11 * 3600 - 1800,
        -2 * 3600,
    ]
)
BINS = np.arange(0, 24, 3) * 3600
AP = np.array(
    [
        0,
        2,
        3,
        4,
        5,
        6,
        7,
        9,
        12,
        15,
        18,
        22,
        27,
        32,
        39,
        48,
        56,
        67,
        80,
        94,
        111,
        132,
        154,
        179,
        207,
        236,
        300,
        400,
    ]
)


def seconds(text, target):
    return int((datetime.strptime(text, "%Y-%m-%dT%H:%M:%SZ") - target).total_seconds())


def thresholds(minutes):
    return TIMES + 60 * np.array([minutes if j in EVENING else 5 for j in ALL])


def convert(x):
    require(x.shape[-1] == 8 and ((x >= 0).all(-1) | (x < 0).all(-1)).all(), "Partial trajectory")
    return np.where((x >= 0).all(-1), AP[x].sum(-1), -1)[..., None]


def forecasts():
    for name, value in INPUTS.items():
        require(digest(HERE / name) == value, "Forecast lock " + name)
    kp = np.full((len(DAYS), 7, 8), -1)
    ap = np.full((len(DAYS), 7, 1), -1)
    issued = np.full(kp.shape[:2], 10**9)
    modified = issued.copy()
    seen = set()
    for r in content(HERE / "evening.csv"):
        day = datetime.fromisoformat(r["target_date"])
        i = (day - FIRST).days
        k = 3 * (3 - int(r["days"]))
        require(
            (i, k) not in seen
            and seconds(r["nominal_utc"], day) == TIMES[k]
            and FIRST <= day < END,
            "Evening key",
        )
        seen.add((i, k))
        if r["state"] == "ok":
            issued[i, k] = seconds(r["issued_utc"], day)
            modified[i, k] = seconds(r["modified_utc"], day)
            kp[i, k] = [int(r[f"kp_{h:02d}"]) for h in range(0, 24, 3)]
            ap[i, k, 0] = 8 * int(r["daily_ap"])
    require(len(seen) == 3 * len(DAYS), "Evenings")
    distinct = set()
    for folder in ("data", "data-2026"):
        for r in content(HERE.parent / "kp" / folder / "updates.csv"):
            target = datetime.strptime(r["target_utc"], "%Y-%m-%dT%H:%M:%SZ")
            i = (target - FIRST).days
            k = TWICE[int(r["cycle"])]
            b = target.hour // 3
            require(
                0 <= i < len(DAYS)
                and seconds(r["scheduled_utc"], DAYS[i]) == TIMES[k]
                and (i, k, b) not in distinct
                and seconds(r["target_utc"], DAYS[i]) == BINS[b],
                "D4 key",
            )
            distinct.add((i, k, b))
            if not r["issued_utc"]:
                require(not r["modified_utc"] and not r["kp_thirds"], "D4 gap")
                continue
            h = seconds(r["issued_utc"], DAYS[i])
            m = seconds(r["modified_utc"], DAYS[i])
            if issued[i, k] != 10**9:
                require((h, m) == (issued[i, k], modified[i, k]), "Per-file clock")
            issued[i, k], modified[i, k] = h, m
            kp[i, k, b] = int(r["kp_thirds"])
    require(len(distinct) == 32 * len(DAYS) and kp.max() <= 27 and ap.max() <= 3200, "D4 roster")
    require(np.array_equal(issued != 10**9, (kp >= 0).all(-1)), "Clock and trajectory")
    return dict(
        kp=kp,
        ap=ap,
        derived=convert(kp),
        coarse=convert(np.where(kp >= 0, 3 * ((kp + 1) // 3), -1)),
        header=issued,
        modified=np.maximum(issued, modified),
    )


def outcomes():
    for name, value in LABELS.items():
        require(digest(HERE / name) == value, "Observation change " + name)
    obs = content(HERE.parent / "kp/data/observations.csv") + content(
        HERE.parent / "kp/data-2026/observations.csv"
    )
    require(
        len(obs) == 8 * len(DAYS)
        and all(seconds(r["target_utc"], DAYS[j // 8]) == BINS[j % 8] for j, r in enumerate(obs)),
        "Kp hours",
    )
    kp = np.array([int(r["kp_thirds"]) for r in obs]).reshape(-1, 8)
    gfz = {r["target"]: r for r in content(HERE.parent / "dispatch/data/gfz.csv")}
    ap = np.array([8 * int(gfz[d.date().isoformat()]["daily_ap"]) for d in DAYS]).reshape(-1, 1)
    require(np.max(np.abs(ap - convert(kp))) <= 4, "Day versus eight bins")
    return kp, ap


def choose(grid, ready, deadline, ids, backup):
    result = np.full_like(grid[:, 0, :], backup)
    source = np.full(len(grid), -1)
    for k in ids:
        require(TIMES[k] <= deadline, "Future cycle")
        use = (ready[:, k] <= deadline) & (grid[:, k, 0] >= 0)
        result[use] = grid[use, k]
        source[use] = k
    return result, source
