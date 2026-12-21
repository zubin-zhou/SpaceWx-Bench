"""Post-score comparison to contemporaneous RSGA observations.

No model is fitted here. The main tables and models do not use this file.
"""

from argparse import ArgumentParser
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from panel import (
    np,
    build,
    read,
    DATES,
    YEARMAP,
    CALENDARS,
    ALL,
    CHANGES,
    available,
    count,
    fmt,
    require,
    sha,
    archived_labels,
)
from grid import save, export
from score import errors, decomposition
from read_report import PLAN
from intervals import Contrasts

SOURCE = "10c8ef7da92c5d40af79a8ee09a13f9f2df1314464598b421dc2a6a30c89fc8f"
LAGS = (0, 15, 60, 180)
COVERED = YEARMAP >= 2023


def load_reports():
    src = HERE / "data/report.csv"
    require(sha(src) == SOURCE and sha(HERE / "information.md") == PLAN, "Extra observations")
    reports = {}
    valid = {}
    for r in read(src):
        reports[r["doc"]] = r
        if r["status"] == "ready":
            require(
                r["date"] not in valid and int(r["flux"]) > 0, "Ambiguous or missing measurement"
            )
            valid[r["date"]] = r
    return reports, valid


def attach(frame, reports, db, out):
    h = frame.lead
    original = frame.values["persistence"]
    own = np.full(len(DATES), np.nan)
    values = {lag: original.copy() for lag in LAGS}
    steps = {lag: frame.step.copy() for lag in LAGS}
    advanced = {lag: np.zeros(len(DATES), dtype=bool) for lag in LAGS}
    meta = []
    for i in np.flatnonzero(COVERED):
        r = frame.rows[i]
        day = DATES[i]
        reference = r["obs_date"]
        end = datetime.fromisoformat(r["decision_utc"])
        doc = r["report_doc"]
        if doc:
            check = reports[doc]
            require(check["release"] <= r["decision_utc"] and check["date"] < day.isoformat(), doc)
            if check["status"] == "ready":
                own[i] = int(check["flux"])
        item = {
            key: r[key]
            for key in (
                "target_utc",
                "lead",
                "decision_utc",
                "obs_date",
                "obs_doc",
                "persistence",
                "report_doc",
                "report",
            )
        }
        item["same_copy"] = int(own[i]) if available(own[i]) else ""
        for lag in LAGS:
            selected = {}
            for days in range(8):
                k = (end.date() - timedelta(days=days)).isoformat()
                if k <= reference:
                    break
                candidate = db.get(k)
                if (
                    candidate
                    and datetime.fromisoformat(candidate["release"]) + timedelta(minutes=lag) <= end
                ):
                    require(reference < k < day.isoformat(), "Subsequent or stale observation")
                    selected = candidate
                    advanced[lag][i] = True
                    steps[lag][i] = (day - datetime.fromisoformat(k).date()).days
                    values[lag][i] = int(candidate["flux"])
                    break
            item["doc_" + str(lag)] = selected.get("doc", r["obs_doc"])
            item["date_" + str(lag)] = selected.get("date", reference)
            item["value_" + str(lag)] = int(values[lag][i])
        meta.append(item)
    out.extend(meta)
    for later, earlier in zip(LAGS[1:], LAGS[:-1]):
        require(np.all(steps[later] >= steps[earlier]), "Delay cannot refresh an observation")
    updated = values[0]
    fc = frame.raw["report"]
    service = frame.values["combined"]
    method = {
        "original": original,
        "current": updated,
        "combined": service,
        "report_service": np.where(available(fc), fc, updated),
        "updated_blend": (updated + service) / 2,
        "direct_daily": frame.raw["daily"],
        "direct_report": fc,
        "own_observation": own,
    }
    novel = SimpleNamespace(
        lead=h,
        step=steps[0],
        raw={"persistence": updated, "daily": frame.raw["daily"]},
        origin=frame.origin,
    )
    return SimpleNamespace(
        lead=h, estimates=method, values=values, advance=advanced, steps=steps, novel=novel
    )


def snapshot(data, c, view):
    era = c.label
    h = view.lead
    predictions = view.estimates
    baseline = predictions["current"]
    x = predictions["original"]
    service = predictions["combined"]
    y = c.y
    for k, f in predictions.items():
        m = c.active
        data["scores"].append(
            dict(
                era=era,
                lead=h,
                method=k,
                scheduled=count(m),
                present=count(m & available(f)),
                **errors(y, f, m),
            )
        )
        if k not in ("current", "own_observation"):
            c.add(
                "available",
                h,
                "all" if np.all(available(f)[m]) else "issued",
                k,
                "current",
                f,
                baseline,
                COVERED & available(f),
            )
            if k != "original":
                c.add(
                    "original",
                    h,
                    "all" if np.all(available(f)[m]) else "issued",
                    k,
                    "original",
                    f,
                    x,
                    COVERED & available(f),
                )
    c.add("gain", h, "all", "current", "original", baseline, x, COVERED)
    own = predictions["own_observation"]
    direct = predictions["direct_report"]
    common = COVERED & available(own) & available(direct)
    c.add("copy", h, "joint", "direct_report", "own_observation", direct, own, common)
    c.add("copy", h, "joint", "direct_report", "current", direct, baseline, common)
    c.add("copy", h, "joint", "direct_report", "original", direct, x, common)
    c.add("copy", h, "joint", "combined", "current", service, baseline, common)
    for lag in LAGS:
        new = view.values[lag]
        later = view.advance[lag]
        same_day = view.steps[lag] == (h + 23) // 24
        data["delays"].append(
            dict(
                era=era,
                lead=h,
                lag=lag,
                scheduled=count(c.active),
                newer=count(c.active & later),
                changed=count(c.active & (x != new)),
                same_day=count(c.active & same_day),
                **errors(y, new, c.active),
            )
        )
        for label, m in (
            ("all", COVERED),
            ("advanced", COVERED & later),
            ("unchanged_date", COVERED & ~later),
        ):
            c.add("delay", h, label, "combined", "lag_" + str(lag), service, new, m)


def compare(data, c, a, b):
    first = a.estimates
    second = b.estimates
    h = b.lead
    prior = a.lead
    y = c.y
    for label in ("original", "current", "combined", "report_service", "updated_blend"):
        c.add("time", h, "all", label, label, second[label], first[label], COVERED, prior)
    for label in ("original", "current"):
        for method in ("combined", "report_service"):
            then = np.abs(first[method] - y) - np.abs(first[label] - y)
            now = np.abs(second[method] - y) - np.abs(second[label] - y)
            diff = now - then
            c.record("relative", h, prior, "all", method, label, COVERED, diff)
            v = c.active & available(diff)
            data["relative"].append(
                dict(
                    era=c.label,
                    prior=prior,
                    lead=h,
                    method=method,
                    baseline=label,
                    paired=count(v),
                    earlier=fmt(then[v].mean()),
                    later=fmt(now[v].mean()),
                    delta=fmt(diff[v].mean()),
                )
            )
    if (prior, h) in ((48, 24), (24, 21)):
        decomposition(data, c, a.novel, b.novel, "daily")


def evaluate(grid, out):
    reports, valid = load_reports()
    frames = build(grid)
    data = defaultdict(list)
    enriched = {h: attach(frames[h], reports, valid, data["measurements"]) for h in ALL}
    truth = archived_labels()
    y = np.array([float(truth[d.isoformat() + "T20:00:00Z"]["flux"] or np.nan) for d in DATES])
    for label, mask in CALENDARS.items():
        if not np.any(mask & COVERED):
            continue
        require(np.all(COVERED[mask]), "Calendar overlap")
        c = Contrasts(label, y)
        for h, item in enriched.items():
            snapshot(data, c, item)
        for earlier, later in CHANGES:
            compare(data, c, enriched[earlier], enriched[later])
        data["contrasts"].extend(c.finish())
    out.mkdir(exist_ok=False, parents=True)
    files = {}
    for k, v in data.items():
        path = out / (k + ".csv")
        export(path, v)
        files[k] = dict(rows=len(v), sha256=sha(path))
    save(out / "information.json", dict(plan=PLAN, supplement=SOURCE, tables=files))
    print(sum(map(len, data.values())), sha(out / "information.json"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for k in ("grid", "out"):
        p.add_argument("--" + k, type=Path, required=True)
    a = p.parse_args()
    evaluate(a.grid, a.out)
