"""Build common comparison panels from the locked forecast and label files."""

from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import sys

for variable in (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
):
    os.environ[variable] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from source import require, sha, stamp
from grid import (
    DATES,
    ALL,
    HORIZONS,
    KEY,
    read,
    PERIODS,
    START_LONG,
    period,
    messages,
    choose,
    decision,
)
from views import TABLES, YEARS, archived_labels

FREEZE = "f43eefe50d6a2de04cb5e660fac4d02283ea357690f7fe1e3fdc229a9bfc3591"
SCORING = "aa95e3e11a11c2f6eae818150f39f95aff8ae1ca6965e5a1646a12823dddd502"
DIRECT = (
    "daily",
    "weekly",
    "report",
    "long",
    "evening",
    "nominal",
    "digits_daily",
    "digits_weekly",
    "tails_daily",
    "tails_weekly",
)
BASE = ("persistence", "rotation", "weekly", "daily", "combined", "blend")
CHECKS = (
    "first",
    "first_daily",
    "first_weekly",
    "first_combined",
    "first_blend",
    "digits_daily",
    "digits_weekly",
    "digits",
    "tails_daily",
    "tails_weekly",
    "tails",
    "evening",
    "evening_combined",
    "nominal",
)
FAMILIES = ("ridge", "tree")
COLUMNS = ("obs", "weekly", "daily", "both")
LEARNED = tuple(family + "_" + x for family in FAMILIES for x in COLUMNS)
CHANGES = ((72, 69), (48, 45), (24, 21), (72, 48), (48, 24))
MASK = np.ones(len(DATES), dtype=bool)
YEARMAP = np.asarray([t.year for t in DATES])
CALENDARS = {p: np.asarray([period(t.year) == p for t in DATES]) for p in PERIODS}
CALENDARS.update({str(y): YEARMAP == y for y in range(2013, 2026)})
LONG_START = np.asarray([d >= START_LONG for d in DATES])
FOCUS = "2023-25"
TIME = np.asarray([t.isoformat() for t in DATES])


def available(x):
    return np.isfinite(x)


def fill(a, b):
    return np.where(available(a), a, b)


def count(mask):
    return int(np.count_nonzero(mask))


def fmt(x):
    if x is None or not np.isfinite(x):
        return ""
    y = round(float(x), 8)
    return f"{y if y else 0:.8f}"


def scope(name):
    if name in ("long", "nominal"):
        return LONG_START
    if name == "report":
        return YEARMAP >= 2023
    if name in LEARNED:
        return YEARMAP >= 2019
    return MASK


def steps(date, day):
    if not day:
        return 0
    return (date - datetime.fromisoformat(day).date()).days


def panel_day(history, labels, d):
    t = datetime(d.year, d.month, d.day, 20)
    at = stamp(t)
    label = labels[at]
    end = stamp(t + timedelta(hours=48))
    full = end <= "2026-09-29T23:59:59Z"
    messages = (
        [q for q in history.get(("DAYIND", d), ()) if q.issue >= at and q.archive >= at]
        if full
        else []
    )
    out = dict(date=d.isoformat(), dsd=label["flux"], full_followup=int(full))
    for name, early in (("early", True), ("last", False)):
        item = choose(messages, end, early=early)
        out[name] = item.value if item else ""
        out[name + "_doc"] = item.key if item else ""
        out[name + "_release"] = item.release if item else ""
    return out


def verifications():
    db = messages()
    labels = archived_labels()
    obs = [panel_day(db, labels, d) for d in DATES]
    arrays = {
        k: np.array([float(r[k]) if r[k] != "" else np.nan for r in obs])
        for k in ("dsd", "early", "last", "full_followup")
    }
    return obs, arrays


def predictions(path):
    require(sha(path / "seal.json") == FREEZE, "Run lock")
    info = json.loads((path / "seal.json").read_bytes())
    require(sha(path / "predictions.csv") == info["predictions"], "Forecast file")
    issued = {}
    for row in read(path / "predictions.csv"):
        key = tuple(row[k] for k in KEY)
        require(set(row) == set(KEY + LEARNED) and key not in issued, "Submission keys")
        issued[key] = {k: float(row[k]) for k in LEARNED}
    require(len(issued) == info["rows"] == 8490, "Prediction coverage")
    return issued


class Frame:
    def __init__(self, lead, rows, docs, issued):
        self.lead = lead
        self.rows = rows
        self.labels = docs
        for d, r in zip(DATES, rows, strict=True):
            require(
                {k: r[k] for k in KEY} == {k: str(v) for k, v in decision(d, lead).items()},
                "Route order",
            )
        self.doc = {
            k: np.asarray([r[k + "_doc"] for r in rows], dtype=object)
            for k in (*DIRECT, "obs", "rotation")
        }
        self.doc["first"] = np.asarray([r["first_obs"] for r in rows], dtype=object)
        self.step = np.array([steps(d, r["obs_date"]) for d, r in zip(DATES, rows, strict=True)])
        self.raw = {k: np.array([float(r[k]) if r[k] else np.nan for r in rows]) for k in DIRECT}
        self.raw["rotation"] = np.array(
            [float(r["rotation"]) if r["rotation_doc"] else np.nan for r in rows]
        )
        self.raw["persistence"] = np.array(
            [float(r["persistence"]) if r["obs_doc"] else np.nan for r in rows]
        )
        self.values = p = {
            k: np.array([float(r[k]) for r in rows]) for k in ("persistence", "first", "rotation")
        }
        x = p["persistence"]
        for name in DIRECT:
            p[name] = fill(self.raw[name], x)
            require(not np.any(available(self.raw[name]) & ~scope(name)), "Out-of-scope report")
        for name in ("daily", "weekly"):
            p["first_" + name] = fill(self.raw[name], p["first"])
        p["first_combined"] = fill(self.raw["daily"], p["first_weekly"])
        p["first_blend"] = (p["first_combined"] + p["first"]) / 2
        p["combined"] = fill(self.raw["daily"], p["weekly"])
        p["blend"] = (p["combined"] + x) / 2
        p["evening_combined"] = fill(self.raw["evening"], p["weekly"])
        for policy in ("digits", "tails"):
            p[policy] = fill(self.raw[policy + "_daily"], p[policy + "_weekly"])
        daily = available(self.raw["daily"])
        weekly = available(self.raw["weekly"])
        self.source = np.where(daily, "daily", np.where(weekly, "weekly", "obs"))
        self.doc["combined"] = np.where(
            daily, self.doc["daily"], np.where(weekly, self.doc["weekly"], self.doc["obs"])
        )
        eve = available(self.raw["evening"])
        self.evening_source = np.where(eve, "evening", np.where(weekly, "weekly", "obs"))
        self.doc["evening_combined"] = np.where(
            eve, self.doc["evening"], np.where(weekly, self.doc["weekly"], self.doc["obs"])
        )
        self.doc["persistence"] = self.doc["obs"]
        self.origin = {}
        self.printed = {}
        self.ready = {}
        for k in (
            "combined",
            "daily",
            "weekly",
            "report",
            "long",
            "persistence",
            "rotation",
            "evening",
            "evening_combined",
        ):
            seq = self.doc[k]
            self.origin[k] = np.array([docs[v]["origin"] if v else "" for v in seq], dtype=object)
            self.printed[k] = np.array(
                [docs[v]["issued_utc"] if v else "" for v in seq], dtype=object
            )
            self.ready[k] = np.array(
                [docs[v]["eligible_utc"] if v else "" for v in seq], dtype=object
            )
        self.nominal = {v: np.asarray([bool(r["day" + str(v)]) for r in rows]) for v in (1, 2, 3)}
        self.originday = np.array(
            [steps(d, v) for d, v in zip(DATES, self.origin["daily"], strict=True)]
        )
        require(np.all((self.originday > 0) == daily), "Origin date")
        if lead in HORIZONS and issued is not None:
            matches = [
                issued.pop(tuple(r[k] for k in KEY)) if d.year in YEARS else None
                for r, d in zip(rows, DATES, strict=True)
            ]
            for k in LEARNED:
                p[k] = np.array([q[k] if q else np.nan for q in matches])
                require(np.all(available(p[k]) == scope(k)), "Missing model")
        self.raw["combined"] = np.where(daily | weekly, p["combined"], np.nan)
        self.raw["first"] = np.where(self.doc["first"] != "", p["first"], np.nan)
        self.raw["blend"] = np.where(daily | weekly, p["blend"], np.nan)
        self.raw["evening_combined"] = fill(self.raw["evening"], self.raw["weekly"])
        self.raw["digits"] = fill(self.raw["digits_daily"], self.raw["digits_weekly"])
        self.raw["tails"] = fill(self.raw["tails_daily"], self.raw["tails_weekly"])
        for tag in ("daily", "weekly", "combined"):
            self.raw["first_" + tag] = self.raw[tag]
        self.raw["first_blend"] = np.where(daily | weekly, p["first_blend"], np.nan)


def build(grid, fit=None):
    require(sha(HERE / "accounting.md") == SCORING, "Score plan")
    path = grid / "routes.csv"
    require(sha(path) == TABLES["routes.csv"], "Routing table")
    issued = predictions(fit) if fit else None
    docs = {r["doc"]: r for r in read(HERE / "data/documents.csv")}
    groups = {h: [] for h in ALL}
    for r in read(path):
        groups[int(r["lead"])].append(r)
    frames = {h: Frame(h, rows, docs, issued) for h, rows in groups.items()}
    require(not issued, "Unmatched prediction keys")
    return frames
