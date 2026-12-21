"""Submit dated daily Ap forecasts. Uses the standard library, no network or fitting.

One dispatch may cover up to three target dates. Give it one issue timestamp.
An absent row abstains. The local scores use the current US bulletin and then
10 Ap as fallback. The comparison asks whether to try a previous dispatch first.
"""

import argparse
from collections import defaultdict
import csv
from datetime import date, datetime, timedelta
from hashlib import sha256
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "reproduce"))
from value_rules import decimal_value

DATA = Path(__file__).resolve().parent / "data"
CALENDAR = {
    "early": (date(2010, 1, 3), date(2023, 1, 1)),
    "middle": (date(2023, 1, 1), date(2026, 1, 1)),
    "late": (date(2026, 1, 1), date(2026, 10, 1)),
}
DAY = timedelta(days=1)
COLUMNS = ["nominal", "target", "issued_utc", "prediction"]
LOCKS = {
    "gfz.csv": "333eb082c4be9134843ef09090ce0d4f24daa1f225634b803664ca1b4270582c",
    "noaa.csv": "200dde04a3b2ac278b706c5133ab671309f2c8dd03cfa888db5567456091d061",
}


def require(ok, note):
    if not ok:
        raise ValueError(note)


def released(name):
    file = DATA / name
    require(sha256(file.read_bytes()).hexdigest() == LOCKS[name], "Source digest " + name)
    with file.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def roster():
    for part, (a, b) in CALENDAR.items():
        for i in range((b - a).days):
            t = a + i * DAY
            for age in (3, 2, 1):
                yield part, str(t - age * DAY), str(t), age


def template(out):
    with out.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(COLUMNS)
        for _, d, t, _ in roster():
            writer.writerow([d, t, "", ""])


def load(path):
    require(path.stat().st_size <= 4 * 1024 * 1024, "File size")
    expected = {(d, t) for _, d, t, _ in roster()}
    table = {}
    sent = {}
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        r = csv.reader(stream, strict=True)
        require(next(r, []) == COLUMNS, "Expected " + ",".join(COLUMNS))
        for n, z in enumerate(r, 2):
            note = f" at CSV line {n}"
            require(len(z) == 4, "Field count" + note)
            d, t, u, s = z
            require((d, t) in expected and (d, t) not in table, "Duplicate or unknown key" + note)
            require(
                len(u) == 20 and datetime.strptime(u, "%Y-%m-%dT%H:%M:%SZ").isoformat() + "Z" == u,
                "UTC timestamp" + note,
            )
            require(
                d <= u < t and sent.setdefault(d, u) == u,
                "Use one dispatch per date, before the target" + note,
            )
            value = decimal_value(s, 400, "Ap" + note)
            table[d, t] = (u, value)
    return table


def us_reports():
    values = {}
    for r in released("noaa.csv"):
        if r["source"] == "daypre" or r["state"] != "ok":
            continue
        for i in range(1, 4):
            g = "early" if r["source"] == "early" else "later"
            t = str(date.fromisoformat(r["nominal"]) + i * DAY)
            k = g, r["nominal"], t
            require(k not in values, "Repeated bulletin")
            values[k] = (r["issued_utc"], r["copy_utc"], int(r["day" + str(i)]))
    return values


def choices(table):
    us = us_reports()
    rows = []
    for part, d, t, age in roster():
        if age == 3:
            history = []
        g = "early" if part == "early" else "later"
        history.append((d, table.get((d, t))))
        doc = us.get((g, d, t))
        for clock in ["printed"] if g == "early" else ["printed", "both"]:
            for rule in ["2345", "0000"]:
                end = (
                    d + "T23:45:00Z"
                    if rule == "2345"
                    else str(date.fromisoformat(d) + DAY) + "T00:00:00Z"
                )

                def ready(u):
                    return u <= end if rule == "2345" else u < end

                latest = next(
                    ((src, item[1]) for src, item in reversed(history) if item and ready(item[0])),
                    None,
                )
                current = latest and latest[0] == d
                has_us = (
                    doc and ready(doc[0]) and (clock == "printed" or (doc[1] and ready(doc[1])))
                )
                default = doc[2] if has_us else 10
                direct = latest[1] if current else default
                reused = latest[1] if latest else default
                rows.append(
                    dict(
                        period=part,
                        days=age,
                        clock=clock,
                        deadline=rule,
                        decision_utc=end,
                        nominal=d,
                        target=t,
                        direct=int(bool(current)),
                        current_us=int(bool(has_us)),
                        previous=latest[0] if latest and not current else "",
                        immediate=direct,
                        reuse=reused,
                    )
                )
    return rows


def evaluate(rows):
    truth = {r["target"]: int(r["daily_ap"]) for r in released("gfz.csv")}
    panels = defaultdict(list)
    for q in rows:
        k = q["period"], q["days"], q["clock"], q["deadline"]
        panels[k].append(q)
    scores = []
    for (p, j, c, d), r in sorted(panels.items()):
        n = len(r)
        s = dict(
            period=p,
            days=j,
            clock=c,
            deadline=d,
            n=n,
            direct=sum(x["direct"] for x in r),
            current_us=sum(x["current_us"] for x in r),
            reused=sum(bool(x["previous"]) for x in r),
            changed=sum(x["reuse"] != x["immediate"] for x in r),
        )
        for k in ["immediate", "reuse"]:
            a = [abs(truth[x["target"]] - x[k]) for x in r]
            s["rmse_" + k] = math.sqrt(math.fsum(v * v for v in a) / n)
            s["mae_" + k] = math.fsum(a) / n
        for m in ["rmse", "mae"]:
            s[m + "_difference"] = s[m + "_reuse"] - s[m + "_immediate"]
        scores.append(s)
    return scores


def save(out, rows):
    with out.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(a):
    if a.template:
        template(a.out)
        print("Wrote 18,345 scheduled Ap cells")
        return
    if a.constant is not None:
        require(0 <= a.constant <= 400, "Constant outside [0,400]")
        table = {(d, t): (d + "T23:30:00Z", a.constant) for _, d, t, _ in roster()}
    else:
        table = load(a.submission)
    rows = choices(table)
    scores = evaluate(rows)
    a.out.mkdir(exist_ok=False, parents=True)
    save(a.out / "decisions.csv", rows)
    save(a.out / "scores.csv", scores)
    proof = dict(
        cells=len(table),
        decisions=len(rows),
        panels=len(scores),
        constant=a.constant,
        submission=sha256(a.submission.read_bytes()).hexdigest() if a.submission else None,
    )
    (a.out / "report.json").write_bytes(
        (json.dumps(proof, indent=2, allow_nan=False) + "\n").encode()
    )
    print(json.dumps(proof))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    m = p.add_mutually_exclusive_group(required=True)
    m.add_argument("--template", action="store_true", help="Create a blank CSV")
    m.add_argument("--submission", type=Path)
    m.add_argument(
        "--constant",
        type=lambda t: decimal_value(t, 400, "Ap"),
        help="Use a constant dispatched daily at 23:30",
    )
    p.add_argument(
        "--out", required=True, type=Path, help="New score directory or template filename"
    )
    try:
        run(p.parse_args())
    except (ValueError, OSError, csv.Error) as err:
        print(err, file=sys.stderr)
        sys.exit(2)
