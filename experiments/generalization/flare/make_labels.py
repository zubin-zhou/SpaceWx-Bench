"""Extract an auditable projection of the two D5 outcome catalogs. No forecast scoring."""

import argparse
from collections import Counter, defaultdict
from datetime import timedelta, datetime
from decimal import Decimal
import json
from pathlib import Path
import re

from read_bulletins import HERE, MONTH, FIRST, END, CUTOFF, utc, digest, rows, save_csv, need, label
from fetch_sources import names, PRED

CURATION = "e2bc1dd9a1077e66d0a9a9c549da4e3227ae1b7e6a7a8592d1f0079fd7763c1c"
DAY = timedelta(days=1)
CUTOFF_FLUX = Decimal("0.0001")


def science(path, yr, projection):
    first = None
    last = None
    count = 0
    for r in rows(path):
        stamp = datetime.fromisoformat(r["time"])
        if stamp >= END:
            break
        t = datetime.fromisoformat(r["start_time"])
        need(stamp.year == yr and FIRST <= stamp and t <= stamp, "Year or start time")
        if r["end_time"]:
            need(stamp <= datetime.fromisoformat(r["end_time"]), "End time")
        if first is None:
            first = stamp
        need(last is None or last < stamp, "Peak order")
        last = stamp
        key = r["flare_id"]
        need(key == t.strftime("%Y%m%d%H%M"), "Start key")
        need(Decimal("1e-12") < Decimal(r["xrsb_irrad"]) < Decimal("0.101"), "XRS flux")
        need(
            r["xrsb_irrad_source"] in ("GOES-16", "GOES-17", "GOES-18", "GOES-19"),
            "Unexpected platform",
        )
        need(
            r["peak_saturated"] == "0" and re.fullmatch(r"[ABCMX]\d+\.\d+", r["flare_class"]),
            "Peak flag",
        )
        projection.append(
            (
                key,
                utc(t),
                utc(stamp),
                r["xrsb_irrad"],
                r["flare_class"],
                r["xrsb_irrad_source"],
                int(bool(r["end_time"])),
            )
        )
        count += 1
    need(
        count > 0
        and first.date() == datetime(yr, 1, 1).date()
        and last.date() == (min(END, datetime(yr + 1, 1, 1)) - DAY).date(),
        "Annual coverage",
    )


def clock(field):
    if len(field) != 5 or field[0] != " " or not field[1:].isdigit():
        return None
    h, m = int(field[1:3]), int(field[3:])
    if h > 23 or m > 59:
        return None
    return timedelta(hours=h, minutes=m)


def edited(path, t, projection):
    lines = path.read_text(encoding="ascii").splitlines()
    day = t.date().isoformat()
    need(
        lines
        and re.fullmatch(r":Product:\s*" + t.strftime("%Y%m%d") + r"events\.txt\s*", lines[0]),
        "Filename",
    )
    dates = [" ".join(s.split()) for s in lines if s.startswith(":Date:")]
    headers = [" ".join(s.split()) for s in lines if "Edited Events for" in s]
    if dates != [t.strftime(":Date: %Y %m %d")] or headers != [
        "# Edited Events for " + str(t.year) + " " + label(t)
    ]:
        return "date_conflict", 0
    h = lines[1].split()
    created = datetime(int(h[1]), MONTH[h[2]], int(h[3]), int(h[4][:2]), int(h[4][2:]))
    need(
        h[0] == ":Created:" and h[-1] == "UT" and t + DAY <= created and utc(created) <= CUTOFF,
        "Report time",
    )
    need(any(s.startswith("#Event") for s in lines), "Schema")
    status = "ok"
    total = 0
    for i, line in enumerate(lines, 1):
        if not re.search(r"\bXRA\b", line):
            continue
        total += 1
        need(line[43:46] == "XRA" and len(line) == 80, "Unknown XRA format")
        a, b = line[10:15], line[17:22]
        band, cls = line[48:56].strip(), line[58:66].strip()
        start = clock(a)
        peak = clock(b)
        good = (
            band == "1-8A"
            and re.fullmatch(r"[ABCMX]\d+\.\d+", cls)
            and start is not None
            and peak is not None
        )
        if not good:
            status = "uncertain_record"
        when = utc(t + peak + (DAY if peak < start else timedelta())) if good else ""
        if when >= utc(END):
            continue
        projection.append(
            (day, i, line[:4].strip(), line[34:37], a.strip(), b.strip(), band, cls, when)
        )
    return status, total


def join(science_rows, edit_rows, coverage):
    counts = defaultdict(Counter)
    seen = set()
    for key, t, u, x, cls, source, has_end in science_rows:
        need(key not in seen, "Repeated GOES identifier")
        seen.add(key)
        high = int(Decimal(x) >= CUTOFF_FLUX)
        counts[u[:10]]["flare_count"] += 1
        counts[u[:10]]["flux"] += high
        counts[u[:10]]["class"] += int(cls.startswith("X"))
        counts[t[:10]]["start"] += high
    bad = set()
    for day, state, total in coverage:
        if state != "ok":
            bad.update((day, (datetime.fromisoformat(day) + DAY).date().isoformat()))
    for *_, cls, peak in edit_rows:
        if peak:
            counts[peak[:10]]["edited"] += int(cls.startswith("X"))
    output = []
    for j in range((END - FIRST).days):
        day = (FIRST + j * DAY).date().isoformat()
        d = counts[day]
        active = [int(d[k] > 0) for k in ("flux", "class", "start")]
        check = "" if day in bad else int(d["edited"] > 0)
        uncertain = int(len(set(active + [check])) != 1)
        output.append([day + "T00:00:00Z", d["flare_count"], d["flux"], *active, check, uncertain])
    return output


def build(raw, out):
    need(
        digest(HERE / "forecasts.csv") == PRED and digest(HERE / "curation.md") == CURATION,
        "Forecast or design change",
    )
    source = json.loads((HERE / "sources.json").read_bytes())
    need(list(names()) == list(source), "Source set")
    events, edits, coverage = [], [], []
    for n, item in source.items():
        if not item.get("missing"):
            need(
                item["modified"] <= CUTOFF and item["sha256"] == digest(raw / n),
                "Changed provider file " + n,
            )
        if n.endswith(".csv"):
            science(raw / n, int(n.split("_y")[1][:4]), events)
        else:
            date = datetime.strptime(n[:8], "%Y%m%d")
            state, c = ("missing", 0) if item.get("missing") else edited(raw / n, date, edits)
            coverage.append((date.date().isoformat(), state, c))
    obs = join(events, edits, coverage)
    out.mkdir(exist_ok=False, parents=True)
    save_csv(
        out / "peaks.csv",
        [
            "flare_id",
            "start_utc",
            "peak_utc",
            "xrsb_w_m2",
            "flare_class",
            "spacecraft",
            "end_recorded",
        ],
        events,
    )
    save_csv(
        out / "xra.csv",
        ["date", "line", "event", "station", "begin", "maximum", "band", "class", "peak_utc"],
        edits,
    )
    save_csv(out / "reports.csv", ["date", "status", "records"], coverage)
    save_csv(
        out / "days.csv",
        ["target_utc", "flares", "threshold_peaks", "flux", "code", "start", "edited", "uncertain"],
        obs,
    )
    print(
        "NCEI events",
        len(events),
        "SWPC XRA records",
        len(edits),
        "report states",
        Counter(r[1] for r in coverage),
    )
    print("Catalog days", len(obs), "joint states", Counter(tuple(r[3:]) for r in obs))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("raw", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    build(a.raw, a.out)
