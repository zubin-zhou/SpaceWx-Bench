"""Build the six input streams for each whole-minute evening decision.

The event log is independent of the verification observations and the flare
catalog. Each segment is effective until the next row for the same target
date and the same number of calendar days in advance.
"""

from argparse import ArgumentParser
from datetime import datetime, timedelta
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from grid import (
    DATES,
    messages,
    choose,
    base,
    code,
    value,
    stamp,
    read,
    export,
    save,
    require,
    sha,
    source,
)
from opening import PLAN
from information import SOURCE

N = 270
MIN = timedelta(minutes=1)
STEP = timedelta(days=1)


def inputs():
    require(
        sha(HERE / "window.md") == PLAN and sha(HERE / "data/report.csv") == SOURCE, "Window plan"
    )
    db = messages()
    docs = {q["doc"]: q for q in source("documents.csv") if q["kind"] == "RSGA"}
    dated = {}
    for r in read(HERE / "data/report.csv"):
        q = docs[r["doc"]]
        dt = datetime.fromisoformat(r["date"]).date()
        if (
            r["status"] != "ready"
            or min(q["issued_utc"], q["archive_utc"]) < r["date"] + "T20:30:00Z"
        ):
            continue
        require(
            dt not in dated and int(r["flux"]) > 0 and q["eligible_utc"] == r["release"],
            "RSGA input",
        )
        dated[dt] = r
    return db, dated


def stages(day, h, db, dated):
    ref = day - h * STEP
    open_at = datetime(ref.year, ref.month, ref.day, 19, 30)
    end = stamp(open_at + (N - 1) * MIN)
    candidate = {k: db.get((k, day), []) for k in ("DAYPRE", "WEKOUT", "RSGA")}
    dates = [ref - i * STEP for i in range(8)]
    history = [db.get(("DAYIND", d), []) for d in dates[1:]]
    reported = [dated[d] for d in dates if d in dated]
    releases = {q.release for bank in (*candidate.values(), *history) for q in bank}
    releases.update(x["release"] for x in reported)
    ticks = {0}
    for release in releases:
        if stamp(open_at) < release <= end:
            seconds = (datetime.fromisoformat(release[:-1]) - open_at).total_seconds()
            ticks.add((int(seconds) + 59) // 60)
    previous = None
    for t in sorted(ticks):
        cut = stamp(open_at + t * MIN)
        daily, weekly, report = (choose(bank, cut) for bank in candidate.values())
        obs = next((item for bank in history if (item := choose(bank, cut))), None)
        recent = next(
            (
                x
                for x in reported
                if x["release"] <= cut and (obs is None or x["date"] > obs.reference.isoformat())
            ),
            None,
        )
        original = base(obs)
        x = int(recent["flux"]) if recent else original
        measured = recent["date"] if recent else obs.reference.isoformat() if obs else ""
        row = dict(
            daily=code(daily),
            weekly=code(weekly),
            report=code(report),
            obs=code(obs),
            updated=recent["doc"] if recent else code(obs),
            obs_date=obs.reference.isoformat() if obs else "",
            updated_date=measured,
            source="daily" if daily else "weekly" if weekly else "obs",
            original=original,
            current=x,
            same_day=int(measured == ref.isoformat()),
            combined=value(daily) or value(weekly) or original,
            report_service=value(report) or x,
        )
        if previous != row:
            yield dict(date=day.isoformat(), days=h, minute=t, effective=cut, **row)
            previous = row


def build(out):
    db, dated = inputs()
    rows = []
    for d in DATES:
        if d.year < 2023:
            continue
        for h in (1, 2, 3):
            rows.extend(stages(d, h, db, dated))
    out.mkdir(parents=True, exist_ok=False)
    export(out / "segments.csv", rows)
    proof = dict(
        plan=PLAN,
        starts=sum(x["minute"] == 0 for x in rows),
        minute_count=N,
        segments=len(rows),
        sha256=sha(out / "segments.csv"),
    )
    require(proof["starts"] == 1369 * 3, "Minute calendar")
    save(out / "decisions.json", proof)
    print(proof)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    build(p.parse_args().out)
