"""Recompute each inspection panel from the two numerical forecast tables.

Use neither the joined messages nor the score, schedule or routing functions
of the main implementation. Rebuild the calendar, test both issue clocks
explicitly and enumerate all 28 Kp outcomes, including intermediate values.
"""

from collections import defaultdict
import csv
from datetime import datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
IDENTITY = {
    "kp/data/updates.csv": "4608ece4d429a2f53b72fa3cdb9346ff2c8dece23450a51720e244c215752a11",
    "kp/data-2026/updates.csv": "39f8efc50f808a15aa1303e7b0464d10c881263a8ff8656b57b96ae62983e451",
    "kp/data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    "kp/data-2026/observations.csv": "b013ac067e6c6f30f8597d05fcf3bc60eebf04676e1aca54a4b4eb42043c34cf",
    "flare/forecasts.csv": "d82e63f5f3cd201e0731190274b8b92d7f07100f041a23fe2d950b8dcc4214ef",
    "flare/data/days.csv": "1564140e678fccc09e3d3b0745525ac9525179cb1b3853c85d9602405f1c6478",
}
PERIODS = {"2023-25": (2023, 1096), "2026": (2026, 273)}
SLOTS = (2850, 2130, 1410, 690)
UNIT = {"D4": 3, "D5": 10000}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def source(name):
    p = ROOT / name
    require(sha256(p.read_bytes()).hexdigest() == IDENTITY[name], name)
    with p.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def stamp(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


@lru_cache(4)
def archive(period, task):
    year, days = PERIODS[period]
    kp = task == "D4"
    calendar = {}
    for d in range(days):
        mid = datetime(year, 1, 1) + timedelta(days=d)
        slots = tuple(stamp(mid - timedelta(minutes=m)) for m in SLOTS)
        for h in range(0, 24, 3 if kp else 24):
            calendar[stamp(mid + timedelta(hours=h))] = slots
    panel = "kp/data" + ("-2026" if year == 2026 else "")
    values = {}
    for row in source(panel + "/observations.csv" if kp else "flare/data/days.csv"):
        when = row["target_utc"]
        if not kp and when not in calendar:
            continue
        y = int(row["kp_thirds"]) if kp else 100 * int(row["flux"])
        require(when not in values and y in (range(28) if kp else (0, 100)), "Observation")
        values[when] = y
    require(set(values) == set(calendar), "Calendar")
    fc = {}
    clocks = {}
    for row in source(panel + "/updates.csv" if kp else "flare/forecasts.csv"):
        when = row["target_utc"]
        if not kp and (row["archive"] != "ncei" or when not in calendar):
            continue
        cycle = int(row["cycle"])
        slot = row["scheduled_utc"]
        require(0 <= cycle <= 3 and calendar[when][cycle] == slot, "Wrong issue")
        require((when, cycle) not in fc, "Duplicate forecast")
        released = row["issued_utc"]
        stored = row["modified_utc" if kp else "archive_utc"]
        raw = row["kp_thirds" if kp else "r3_pct"]
        if not kp:
            require(row["state"] == ("ok" if released else "absent"), "Flare state")
        if released:
            require(raw and stored, "Partial clock or forecast")
            for label in (released, stored):
                require(stamp(datetime.fromisoformat(label)) == label, "Expected UTC seconds")
            value = int(raw)
            require(0 <= value <= (27 if kp else 100), "Forecast range")
        else:
            require(not stored and not raw, "Orphan forecast")
            value = None
        require(
            clocks.setdefault(slot, (released, stored)) == (released, stored), "Reused file clock"
        )
        fc[when, cycle] = value
    require(len(fc) == 4 * len(values), "Missing slot")
    return calendar, values, fc, clocks


def losses(task, v, y):
    return abs(v - y) if task == "D4" else (v - y) ** 2


@lru_cache(4)
def routing(period, task):
    calendar, labels, fc, clocks = archive(period, task)
    data = {}
    for when, slots in calendar.items():

        def last(limit, cut):
            for k in reversed(range(limit + 1)):
                a, b = clocks[slots[k]]
                if a and a <= cut and b <= cut:
                    return fc[when, k]
            return 6 if task == "D4" else 5

        # Per cycle store all forecasts cut at second 30 (with a cap
        # on the most recent allowed cycle), the inclusive minute value,
        # and the value immediately before the minute.
        values = []
        for j, slot in enumerate(slots):
            cutoff = slot[:17]
            for i in range(j):
                require(max(clocks[slots[i]])[:17] != cutoff, "An earlier cycle can also flip")
            tied = max(clocks[slot])[:17] == cutoff
            early = last(j, cutoff + "59Z")
            before = last(j, cutoff)
            actual = tuple(last(i, cutoff + "30Z") for i in range(j + 1))
            require(tied or before == early, "Unexpected discontinuity")
            values.append((slot if tied else None, early, before, actual))
        data[when] = (labels[when], values)
    return data


def clocks_view(period, i, j, mode):
    base = []
    den = []
    deltas = []
    seconds = {}
    for task in ("D4", "D5"):
        data = routing(period, task)
        dates = archive(period, task)[3]
        inc = defaultdict(int)
        total = 0
        for y, choices in data.values():
            err = lambda x: losses(task, x, y)

            def effect(index, polarity):
                slot, early, before, _ = choices[index]
                if slot:
                    sec = int(max(dates[slot])[17:19])
                    require(seconds.setdefault(slot, sec) == sec, "Cross-task file clock")
                    inc[slot] += polarity * (err(before) - err(early))
                return err(early)

            total += effect(j, 1)
            total -= effect(i, -1) if mode == "total" else err(choices[j][3][i])
        base.append(total)
        den.append(len(data) * UNIT[task])
        deltas.append(inc)
    require(set(seconds) == set(deltas[0]) == set(deltas[1]), "Asymmetric clocks")
    d = {k: [z[k] for z in deltas] for k in seconds}
    return base, den, d, seconds


def interval(d, seconds, cut):
    keys = sorted(d)
    low = {k: [min(0, x) if cut < 59 else 0 for x in d[k]] for k in keys}
    high = {k: [max(0, x) if cut < 59 else 0 for x in d[k]] for k in keys}
    truth = {k: d[k] if seconds[k] > cut else [0, 0] for k in keys}
    return low, high, truth


@lru_cache(24)
def bins(period, i, j, task):
    data = routing(period, task)
    low, high, truth = {}, {}, {}
    for when, (y, choices) in data.items():
        older = choices[i][3][i]
        fixed = choices[j][3][i]
        latest = choices[j][3][j]

        def vector(z):
            now = losses(task, latest, z)
            return [now - losses(task, x, z) for x in (older, fixed)]

        grid = [vector(z) for z in (range(28) if task == "D4" else (0, 100))]
        low[when] = list(map(min, zip(*grid, strict=True)))
        high[when] = list(map(max, zip(*grid, strict=True)))
        truth[when] = vector(y)
    return low, high, truth


def to_days(values):
    groups = defaultdict(list)
    for k, v in values.items():
        groups[k[:10]].append(v)
    require(all(len(v) == 8 for v in groups.values()), "Incomplete UTC day")
    return {k: list(map(sum, zip(*v, strict=True))) for k, v in groups.items()}


def rebuild(name):
    kind, period, ij = name.split("/")
    i, j = map(int, ij)
    metadata = None
    if kind.startswith("time_"):
        mode = kind[5:]
        base, den, d, seconds = clocks_view(period, i, j, mode)
        low, high, truth = interval(d, seconds, 30)
        metrics = ["D4_" + mode, "D5_" + mode]
        metadata = (d, seconds)
    else:
        task = "D5" if kind == "flare" else "D4"
        low, high, truth = bins(period, i, j, task)
        base = [0, 0]
        den = [len(truth) * UNIT[task]] * 2
        if kind == "kp_day":
            low, high, truth = map(to_days, (low, high, truth))
        metrics = [task + "_total", task + "_scheduled"]
    return base, den, metrics, low, high, truth, metadata
