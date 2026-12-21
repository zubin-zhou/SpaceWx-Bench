"""Decode three complete, date-specific trajectories per evening report without outcomes."""

import argparse
from collections import Counter
import csv
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
from collect import HERE, DESIGN, STOP, calendar, digest, need

NOTES = "898d464ac20185b6269ff67e755d65ea48fc51d0ee0641290e3cd0de73b1cd5c"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
KP = [f"kp_{h:02d}" for h in range(0, 24, 3)]
STORMS = ["Active", "Minor storm", "Moderate storm", "Strong-Extreme storm"]
PCT = ["active_pct", "minor_pct", "moderate_pct", "strong_extreme_pct"]
FIRST = date(2023, 1, 1)
END = date(2026, 10, 1)


def issue_day(s):
    return date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def fmt(d, month_first=False):
    m = MONTHS[d.month - 1]
    return f"{m} {d.day:02d}" if month_first else f"{d.day:02d} {m}"


def number(s):
    v = Decimal(s)
    k = round(v * 3)
    need(0 <= k <= 27 and v == (Decimal(k) / 3).quantize(Decimal(".01")), "Not a Kp third")
    return k


def parse(d, raw):
    text = raw.decode("ascii")
    lines = [" ".join(x.split()) for x in text.splitlines() if x.strip()]
    need(len(lines) >= 21 and lines[0].startswith(":Product: "), "No title")
    if lines[0] not in (
        ":Product: NOAA 3-day Geomagnetic Forecasts",
        ":Product: " + d.strftime("%m%dgeomag_forecast.txt"),
    ):
        return "heading", None, []
    header = [line for line in lines if line.startswith(":Issued: ")]
    need(len(header) == 1, "Issue clock")
    mark, y, m, day, hhmm, zone = header[0].split()
    need(mark == ":Issued:" and zone == "UTC" and re.fullmatch(r"\d{4}", hhmm), "Time format")
    t = datetime(int(y), MONTHS.index(m) + 1, int(day), int(hhmm[:2]), int(hhmm[2:]))
    issued = t.isoformat() + "Z"
    need(issued <= STOP, "Outside release")
    if t.date() != d:
        return "wrong_day", issued, []
    if re.search(r"\b(corrected|correction|amendment|reissued)\b", text, re.I):
        return "amendment", issued, []
    days = [d + timedelta(days=k) for k in (1, 2, 3)]
    a, b = fmt(days[0]), fmt(days[-1])
    week = a + "-" + b
    ap = [line for line in lines if line.startswith("Predicted Ap ")]
    if len(ap) != 1 or not ap[0].startswith("Predicted Ap " + week + " "):
        return "ap_date", issued, []
    match = re.fullmatch(r"(\d{1,3})-(\d{1,3})-(\d{1,3})", ap[0].split()[-1])
    need(match, "Ap field")
    daily = list(map(int, match.groups()))
    need(max(daily) <= 400, "Invalid Ap")
    result = [dict(daily_ap=v) for v in daily]
    status = [
        j for j, x in enumerate(lines) if x.startswith("NOAA Geomagnetic Activity Probabilities ")
    ]
    if len(status) != 1 or not lines[status[0]].endswith(" " + week):
        return "storm_date", issued, []
    for j, name in enumerate(STORMS):
        field = lines[status[0] + j + 1]
        need(field.startswith(name + " "), "Category label")
        vals = list(map(int, field.split()[-1].split("/")))
        need(len(vals) == 3 and min(vals) >= 0 and max(vals) <= 100, "Category limits")
        for rec, v in zip(result, vals, strict=True):
            rec[PCT[j]] = v
    section = [j for j, x in enumerate(lines) if x.startswith("NOAA Kp index forecast ")]
    if len(section) != 1:
        return "kp_section", issued, []
    j = section[0]
    if lines[j] != "NOAA Kp index forecast " + a + " - " + b or lines[j + 1] != " ".join(
        fmt(u, True) for u in days
    ):
        return "kp_date", issued, []
    for h, key in enumerate(KP):
        tag, *cells = lines[j + 2 + h].split()
        need(tag == f"{3 * h:02d}-{(3 * h + 3) % 24:02d}UT" and len(cells) == 3, "Bin hours")
        for rec, v in zip(result, cells, strict=True):
            rec[key] = number(v)
    return "ok", issued, result


def run(source, output):
    need(digest(HERE / "protocol.md") == DESIGN and digest(HERE / "curation.md") == NOTES, "Design")
    lock = json.loads((HERE / "sources.json").read_bytes())
    need(list(lock) == list(calendar()), "Issue dates")
    rows = []
    audit = Counter()
    for name, v in lock.items():
        d = issue_day(name)
        if v["status"] == 404:
            state, stamp, values = "absent", None, []
        else:
            path = source / name
            need(
                digest(path) == v["sha256"] and v["status"] == 200 and v["modified"] <= STOP,
                "Source change",
            )
            try:
                state, stamp, values = parse(d, path.read_bytes())
            except Exception as exc:
                raise ValueError("Inspect " + name) from exc
        audit[state] += 1
        for k in (1, 2, 3):
            target = d + timedelta(days=k)
            if FIRST <= target < END:
                row = dict(
                    nominal_utc=d.isoformat() + "T22:00:00Z",
                    target_date=target.isoformat(),
                    days=k,
                    file=name,
                    issued_utc=stamp,
                    modified_utc=v.get("modified"),
                    state=state,
                )
                if state == "ok":
                    row.update(values[k - 1])
                rows.append(row)
    rows.sort(key=lambda row: (row["target_date"], -row["days"]))
    need(
        len(rows) == 4107 and len({(r["target_date"], r["days"]) for r in rows}) == 4107, "Calendar"
    )
    with output.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(
            f,
            fieldnames="nominal_utc target_date days file issued_utc modified_utc state daily_ap".split()
            + KP
            + PCT,
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(rows)
    print(
        "Identity",
        digest(output),
        "files",
        audit,
        "trajectories",
        len(rows),
        Counter(r["state"] for r in rows),
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    run(a.source, a.output)
