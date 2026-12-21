"""A second implementation of the forecast services, verification and new information set.

Uses only the numerical records, independently checked route log and sealed
predictions. No import of routing, model, study or resampling code.
"""

from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
from functools import lru_cache
import os
from pathlib import Path

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[k] = "1"
import numpy as np

HERE = Path(__file__).resolve().parent
TIMES = tuple(date(2013, 1, 1) + timedelta(days=i) for i in range(5021))
DATES = np.array([t.isoformat() for t in TIMES])
YEARS = np.array([t.year for t in TIMES])
LAGS = (0, 15, 60, 180)
FOCAL = "2023-25"
SPANS = {FOCAL: (2023, 2025), "2013-18": (2013, 2018), "2019-22": (2019, 2022)}
ALL = np.ones(len(TIMES), bool)
KNOWN = np.isfinite


def need(ok, hint):
    if not ok:
        raise ValueError(hint)


def read(path):
    with path.open(encoding="ascii", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def day(s):
    return date.fromisoformat(s[:10])


def stamp(s):
    return datetime.fromisoformat(s)


def compare(actual, ref, label):
    if ref is None or not np.isfinite(ref):
        need(actual == "", (label, actual, ref))
    else:
        need(actual and abs(float(actual) - ref) < 6e-9, (label, actual, ref))


@lru_cache(None)
def active(era):
    if era in SPANS:
        a, b = SPANS[era]
        return (YEARS >= a) & (YEARS <= b)
    return YEARS == int(era)


def use(tag):
    if tag in ("long", "nominal"):
        return DATES >= "2026-03-05"
    if tag == "report":
        return YEARS >= 2023
    if tag.startswith(("tree_", "ridge_")):
        return YEARS >= 2019
    return ALL


def verification(folder, docs):
    dates = defaultdict(list)
    for r in read(HERE / "data/values.csv"):
        d = docs[r["doc"]]
        if d["kind"] != "DAYIND" or int(r["flux"] or -1) <= 0:
            continue
        when = r["date"] + "T20:00:00Z"
        end = stamp(when) + timedelta(days=2)
        if min(d["issued_utc"], d["archive_utc"]) >= when and stamp(d["eligible_utc"]) <= end:
            dates[r["date"]].append(
                (d["issued_utc"], d["archive_utc"], d["doc"], d["eligible_utc"], int(r["flux"]))
            )
    truth = {
        r["date"]: int(r["flux"]) for r in read(HERE / "data/daily.csv") if r["primary"] == "1"
    }
    labels = defaultdict(list)
    for t, s in zip(DATES, read(folder / "observations.csv"), strict=True):
        full = t <= "2026-09-27"
        need(s["date"] == t and int(s["full_followup"]) == full, t)
        labels["full"].append(full)
        labels["dsd"].append(truth[t])
        compare(s["dsd"], truth[t], t)
        choices = dates[t] if full else []
        for lab, op in (("early", min), ("last", max)):
            if choices:
                idx = op(q[:2] for q in choices)
                _, _, doc, when, v = min(q for q in choices if q[:2] == idx)
            else:
                doc, when, v = "", "", np.nan
            need(doc == s[lab + "_doc"] and when == s[lab + "_release"], "Verification identity")
            compare(s[lab], v, (lab, t))
            labels[lab].append(v)
    return {k: np.array(v) for k, v in labels.items()}


def current(row, sources, extra, reference):
    d = row["target_utc"][:10]
    dated = row["obs_date"]
    at = stamp(row["decision_utc"])
    base = float(row["persistence"])
    available = []
    for k in range(8):
        lookup = at.date() - timedelta(days=k)
        q = sources.get(lookup.isoformat())
        if not q:
            continue
        if dated < q["date"] < d:
            minutes = (at - stamp(q["release"])).total_seconds() / 60
            available.append((lookup, minutes, q))
    out = {}
    for delay in LAGS:
        key = str(delay)
        found = next((q for _, v, q in available if v >= delay), None)
        obs = found["date"] if found else dated
        value = float(found["flux"]) if found else base
        doc = found["doc"] if found else row["obs_doc"]
        need(
            (doc, obs, value)
            == (
                reference["doc_" + key],
                reference["date_" + key],
                float(reference["value_" + key]),
            ),
            (row["target_utc"], delay),
        )
        out["lag_" + key] = value
        out["lagdate_" + key] = obs
        out["lagmore_" + key] = bool(found)
    own = extra.get(row["report_doc"])
    measured = float(own["flux"]) if own else np.nan
    compare(reference["same_copy"], measured, "Same report")
    out["own_observation"] = measured
    out["original"] = base
    out["current"] = out["lag_0"]
    out["direct_report"] = float(row["report"] or "nan")
    out["direct_daily"] = float(row["daily"] or "nan")
    out["report_service"] = float(row["report"] or out["current"])
    out["date_current"] = (day(d) - day(out["lagdate_0"])).days
    return out


def fixed(row, docs):
    t = day(row["target_utc"])
    p = float(row["persistence"])
    first = float(row["first"])
    result = dict(
        persistence=p,
        first=first,
        rotation=float(row["rotation"]),
        obs_date=row["obs_date"],
        obs_step=(t - day(row["obs_date"])).days,
        raw_persistence=p if row["obs_doc"] else np.nan,
        raw_first=first if row["first_obs"] else np.nan,
        raw_rotation=float(row["rotation"]) if row["rotation_doc"] else np.nan,
    )
    policies = {
        "combined": ("daily", "weekly"),
        "digits": ("digits_daily", "digits_weekly"),
        "tails": ("tails_daily", "tails_weekly"),
        "evening_combined": ("evening", "weekly"),
    }
    for k in (
        "daily",
        "weekly",
        "report",
        "long",
        "nominal",
        "evening",
        "digits_daily",
        "digits_weekly",
        "tails_daily",
        "tails_weekly",
    ):
        policies[k] = (k,)
    for name, priority in policies.items():
        src = next((key for key in priority if row[key]), "obs")
        doc = row[src + "_doc"] if len(priority) > 1 else row[name + "_doc"]
        result[name] = float(row[src]) if src != "obs" else p
        result["raw_" + name] = result[name] if src != "obs" else np.nan
        if name in ("daily", "evening", "combined", "weekly", "long", "report", "evening_combined"):
            result["origin_" + name] = docs[doc]["origin"] if doc else ""
            result["id_" + name] = doc
            result["time_" + name] = docs[doc]["issued_utc"] if doc else ""
        if name in ("combined", "evening_combined"):
            result["source_" + name] = src
    for k in ("rotation", "persistence"):
        doc = row["rotation_doc" if k == "rotation" else "obs_doc"]
        result["origin_" + k] = docs[doc]["origin"] if doc else ""
        result["time_" + k] = docs[doc]["issued_utc"] if doc else ""
        result["id_" + k] = doc
    for k in ("combined", "daily", "weekly"):
        q = result["raw_" + k]
        result["raw_first_" + k] = q
        result["first_" + k] = q if np.isfinite(q) else first
    result["blend"] = (p + result["combined"]) * 0.5
    result["first_blend"] = (first + result["first_combined"]) * 0.5
    result["raw_blend"] = (p + result["raw_combined"]) * 0.5
    result["raw_first_blend"] = (first + result["raw_combined"]) * 0.5
    for i in (1, 2, 3):
        result["day" + str(i)] = bool(row["day" + str(i)])
    result["position"] = (t - day(result["origin_daily"])).days if result["origin_daily"] else 0
    return result


def evidence(a):
    docs = {r["doc"]: r for r in read(HERE / "data/documents.csv")}
    verification_data = verification(a.scores, docs)
    valid = {}
    extra = {}
    for r in read(HERE / "data/report.csv"):
        doc = docs[r["doc"]]
        need(r["release"] == doc["eligible_utc"], "Availability")
        stamp_ok = min(doc["issued_utc"], doc["archive_utc"]) >= r["date"] + "T20:00:00Z"
        if doc["status"] == "ready" and stamp_ok and int(r["flux"] or -1) > 0:
            need(
                r["date"] == doc["origin"] and r["status"] == "ready" and r["date"] not in valid,
                "Dated measurement",
            )
            valid[r["date"]] = extra[r["doc"]] = r
        else:
            need(r["status"] != "ready", r["date"])
    key = lambda r: (r["target_utc"], int(r["lead"]), r["decision_utc"])
    history = {key(s): s for s in read(a.info / "measurements.csv")}
    book = {key(s): s for s in read(a.fit / "predictions.csv")}
    fields = list(next(iter(book.values())))[3:]
    mapping = defaultdict(lambda: defaultdict(list))
    extra_fields = None
    for slot in read(a.grid / "routes.csv"):
        t, h, d = key(slot)
        record = fixed(slot, docs)
        record["decision"] = d[:10]
        if t >= "2023":
            other = current(slot, valid, extra, history.pop(key(slot)))
            other["updated_blend"] = 0.5 * (record["combined"] + other["current"])
            record.update(other)
            extra_fields = list(other)
        if h % 24 == 0:
            q = book.pop(key(slot)) if t >= "2019" else {}
            for fld in fields:
                record[fld] = float(q.get(fld, "nan"))
        for k, v in record.items():
            mapping[h][k].append(v)
    need(not history and not book, "Unmatched input")
    for item in mapping.values():
        for k, vs in item.items():
            if k in extra_fields:
                default = False if type(vs[0]) is bool else "" if type(vs[0]) is str else np.nan
                vs = [default] * sum(YEARS < 2023) + vs
            need(len(vs) == 5021, "Schedule")
            item[k] = np.array(vs)
    return verification_data, dict(mapping)
