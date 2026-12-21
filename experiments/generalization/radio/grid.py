"""Fixed decision times, observed histories and paired forecast identities. No DSD access."""

from argparse import ArgumentParser
from collections import defaultdict
import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from source import FIRST, END, stamp, sha, require
from curate import export, save

INPUTS = {
    "documents.csv": "31eacda892585ed86c58c85af045d3f480ad61febf3a837192ac3979d11854d2",
    "values.csv": "72197cb7b0cc85b955ad88771ea6e58e93a0587a9c2dbfcfe5c65404c7f4be5d",
}
HORIZONS = (72, 48, 24)
ALL = (72, 69, 48, 45, 24, 21)
PERIODS = ("2013-18", "2019-22", "2023-25", "2026")
START_LONG = date(2026, 3, 5)
DATES = tuple(FIRST.date() + timedelta(days=i) for i in range((END - FIRST).days))
STEP = timedelta(days=1)
ROLES = {"daily": "DAYPRE", "weekly": "WEKOUT", "report": "RSGA", "long": "LONG"}
KEY = ("target_utc", "lead", "decision_utc")
LAGS = (1, 2, 3, 4, 5, 6, 7, 27, 54)


def decision(d, h):
    when = datetime(d.year, d.month, d.day, 20)
    return dict(target_utc=stamp(when), lead=h, decision_utc=stamp(when - timedelta(hours=h)))


def period(y):
    return PERIODS[(y >= 2019) + (y >= 2023) + (y >= 2026)]


def read(path):
    with path.open(encoding="ascii", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def source(name):
    path = HERE / "data" / name
    require(sha(path) == INPUTS[name], name)
    yield from read(path)


@lru_cache(None)
def date_of(utc):
    return date.fromisoformat(utc[:10])


@dataclass(frozen=True)
class Cell:
    key: str
    kind: str
    origin: date
    reference: date
    issue: str
    archive: str
    release: str
    field: int
    value: int
    count: int
    mean: int
    other: bool
    ready: bool

    @property
    def stamp_key(self):
        if self.kind == "WEKOUT":
            return (self.origin, self.issue, self.archive)
        return self.issue, self.archive


def messages():
    by_key = {}
    for r in source("documents.csv"):
        require(r["doc"] not in by_key, "Duplicate document")
        require(max(r["archive_utc"], r["issued_utc"]) <= r["eligible_utc"], "Clock")
        by_key[r["doc"]] = r
    values = defaultdict(list)
    occupied = set()
    for r in source("values.csv"):
        a = by_key[r["doc"]]
        kind = a["kind"]
        dt = date_of(r["date"])
        c = Cell(
            a["doc"],
            kind,
            date_of(a["origin"]),
            dt,
            a["issued_utc"],
            a["archive_utc"],
            a["eligible_utc"],
            int(r["position"]),
            int(r["flux"] or -1),
            int(r["sunspot"] or -1),
            int(r["mean90"] or -1),
            bool(int(a["other_month"])),
            a["status"] == "ready",
        )
        require((dt, c.key) not in occupied, "Multiple values for one forecast day")
        occupied.add((dt, c.key))
        if kind == "DAYIND":
            require(dt < date_of(c.issue), "Observation date")
        values[kind, dt].append(c)
    return values


def choose(candidates, cut, *, early=False, adjust="none", origin=None):
    valid = [
        c
        for c in candidates
        if c.release <= cut
        and c.ready
        and c.value > 0
        and (origin is None or c.origin == origin)
        and (adjust not in ("digits", "tails") or c.value < 1000)
        and (adjust != "tails" or c.value >= 50)
        and (adjust != "paths" or not c.other)
        and (adjust != "evening" or int(c.issue[11:13]) >= 20)
    ]
    if not valid:
        return None
    desired = (min if early else max)(q.stamp_key for q in valid)
    tied = [q for q in valid if q.stamp_key == desired]
    # No preferred tie disagrees on a field in the locked sample.
    if len({(q.value, q.mean, q.count) for q in tied}) != 1:
        return None
    return min(tied, key=lambda q: q.key)


def observe(db, when, cut, early=False):
    require(when < date_of(cut), "Observation must precede decision day")
    return choose(db.get(("DAYIND", when), ()), cut, early=early)


def history(db, d, cut, early=False):
    day = date_of(cut)
    return {k: observe(db, (day if k <= 7 else d) - k * STEP, cut, early) for k in LAGS}


def recent(hist):
    return next((hist[k] for k in range(1, 8) if hist[k]), None)


def base(obs):
    return obs.value if obs else 100


def code(obs):
    return obs.key if obs else ""


def value(obs):
    return obs.value if obs else ""


def inputs(key, hist, daily, weekly):
    last = recent(hist)
    x = base(last)
    ref = date_of(key["decision_utc"])

    def usable(name):
        return last and getattr(last, name) >= 0

    elements = [v for v in (*hist.values(), daily, weekly) if v]
    cutoff = key["decision_utc"]
    ready = max((q.release for q in elements), default="")
    require(
        ready <= cutoff and all(q.issue <= q.release and q.archive <= q.release for q in elements),
        "Late record",
    )
    out = dict(
        **key,
        latest_release=ready,
        persistence=x,
        obs_age=(ref - last.reference).days if last else 0,
        obs_missing=int(last is None),
        sunspot=last.count if usable("count") else 0,
        sunspot_missing=int(not usable("count")),
        mean90=last.mean if usable("mean") else x,
        mean90_missing=int(not usable("mean")),
    )
    for k in LAGS:
        c = hist[k]
        out[f"lag{k}"] = c.value if c else x
        out[f"missing{k}"] = int(c is None)
    for tag, item in (("weekly", weekly), ("daily", daily)):
        out[tag + "_diff"] = item.value - x if item else 0
        out[tag + "_age"] = (ref - date_of(item.issue)).days if item else 0
        out[tag + "_present"] = int(bool(item))
    return out


def route(db, d, h):
    key = decision(d, h)
    cut = key["decision_utc"]
    hist = history(db, d, cut)
    last = recent(hist)
    prior = recent(history(db, d, cut, True))
    x = base(last)
    row = dict(
        **key,
        obs_doc=code(last),
        obs_date=last.reference.isoformat() if last else "",
        persistence=x,
        first_obs=code(prior),
        first=base(prior),
        rotation_doc=code(hist[27]),
        rotation=hist[27].value if hist[27] else x,
    )
    for k in LAGS:
        row[f"history{k}"] = code(hist[k])
    roles = {}
    for name, kind in ROLES.items():
        # Extra products have narrower calendars.
        active = (name != "report" or d.year >= 2023) and (name != "long" or d >= START_LONG)
        series = db.get((kind, d), ()) if active else ()
        prefer = choose(series, cut)
        if prefer:
            require(prefer.reference == d and prefer.release <= cut and prefer.value > 0, kind)
        roles[name] = prefer
        row[name + "_doc"] = code(prefer)
        row[name] = value(prefer)
        if prefer:
            row[name + "_lead_minutes"] = (
                int(
                    (
                        datetime.fromisoformat(key["target_utc"])
                        - datetime.fromisoformat(prefer.issue)
                    ).total_seconds()
                )
                // 60
            )
        else:
            row[name + "_lead_minutes"] = ""
        if name == "daily":
            alternate = choose(series, cut, adjust="evening")
            row["evening_doc"] = code(alternate)
            row["evening"] = value(alternate)
            for lag in (1, 2, 3):
                q = choose(series, cut, origin=d - lag * STEP)
                row["day" + str(lag)] = code(q)
        if name == "long":
            alt = choose(series, cut, adjust="paths")
            row["nominal_doc"] = code(alt)
            row["nominal"] = value(alt)
    for tag in ("digits", "tails"):
        for name, kind in list(ROLES.items())[:2]:
            selected = choose(db.get((kind, d), ()), cut, adjust=tag)
            row[f"{tag}_{name}_doc"] = code(selected)
            row[f"{tag}_{name}"] = value(selected)
    if h == 72 and roles["daily"]:
        require(roles["daily"].field == 3 and roles["daily"].release <= cut, "Primary eligibility")
    vector = inputs(key, hist, roles["daily"], roles["weekly"]) if h in HORIZONS else None
    return row, vector


def output(out):
    out.mkdir(exist_ok=False, parents=True)
    calendar = [decision(d, h) for d in DATES for h in ALL]
    export(out / "schedule.csv", calendar)
    db = messages()
    routes = []
    vectors = []
    for day in DATES:
        for h in ALL:
            trace, row = route(db, day, h)
            routes.append(trace)
            if row is not None:
                vectors.append(row)
    require([{k: x[k] for k in KEY} for x in routes] == calendar, "Missing forecast")
    require(len(routes) == 30126 and len(vectors) == 15063, "Schedule count")
    export(out / "routes.csv", routes)
    export(out / "features.csv", vectors)
    summary = dict(
        inputs=INPUTS,
        dates=len(DATES),
        examples=len(vectors),
        schedule=len(routes),
        tables={q: sha(out / q) for q in ("schedule.csv", "features.csv", "routes.csv")},
        primary={
            str(h): {p: sum(bool(r[p]) for r in routes if r["lead"] == h) for p in ROLES}
            for h in HORIZONS
        },
    )
    save(out / "grid.json", summary)
    print(summary)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    output(p.parse_args().out)
