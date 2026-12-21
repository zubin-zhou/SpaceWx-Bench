"""Submit a numerical forecast of daily maximum Kp by three exact start deadlines."""

import argparse
import csv
from datetime import timedelta
from decimal import Decimal
import json
from pathlib import Path
import re
import sys

BASE = Path(__file__).resolve().parent
sys.path[:0] = [str(BASE), str(BASE.parents[1] / "reproduce")]
from deadlines import DATES, LEADS, make, ts
from policies import (
    PERIODS,
    POINT,
    EMPTY,
    Forecast,
    calendar,
    choices,
    actions,
    counts,
    coefficients,
    observations,
    residual,
    stats,
    regions,
)
from value_rules import decimal_value
from weekly import digest, need, SEC, write_csv

HEADER = "origin_utc target_utc start_h latest_input_utc posted_utc edition_id peak_kp".split()
IDENTITY = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}")


def stamp(t):
    return t.strftime(SEC)


def parse(value):
    t = ts(value)
    need(stamp(t) == value, "Use YYYY-MM-DDTHH:MM:SSZ")
    return t


def schedule():
    for d in DATES:
        for h in LEADS:
            t = d - timedelta(hours=h)
            yield (stamp(t), stamp(d), str(h)), (d, h, t)


def create(out, demo):
    with out.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(HEADER)
        for key, (d, h, t) in schedule():
            if not demo:
                writer.writerow([*key, "", "", "", ""])
            elif h != 24:
                post = t + timedelta(seconds=int(h == 48))
                writer.writerow(
                    [
                        *key,
                        "fixed",
                        stamp(post),
                        d.strftime("ex%Y%m%d-") + str(h),
                        4 if h == 72 else 5,
                    ]
                )


def extract(file):
    before = digest(file)
    roster = dict(schedule())
    issued = {}
    lineage = {}
    byday = {}
    with file.open(encoding="utf8", newline="") as f:
        reader = csv.reader(f, strict=True)
        need(next(reader, None) == HEADER, "Expected " + ",".join(HEADER))
        for i, row in enumerate(reader, 2):
            msg = f"Row {i}. "
            need(
                len(row) == len(HEADER) and all(x and x.strip() == x for x in row),
                msg + "Blank field or extra column",
            )
            key = tuple(row[:3])
            need(key in roster, msg + "Duplicate or unknown decision")
            d, h, t = roster.pop(key)
            last, release, tag, raw = row[3:]
            need(IDENTITY.fullmatch(tag), msg + "Invalid edition ID")
            post = parse(release)
            need(post < d, msg + "Posting reaches the target")
            if last != "fixed":
                need(parse(last) <= min(post, t), msg + "Input beyond posting or origin")
            need(
                lineage.setdefault(tag, (last, release)) == (last, release),
                msg + "Edition timestamps changed",
            )
            peak = decimal_value(raw, 9)
            need(
                (3 * peak >= 15) == (Decimal(raw) >= 5),
                msg + "Reduce decimal precision near threshold",
            )
            need(
                byday.setdefault((d, tag), Decimal(raw)) == Decimal(raw),
                msg + "Edition changes the forecast for one target",
            )
            issued[d, h] = (post, tag, peak, last)
    need(digest(file) == before, "Submission changed")
    return issued, before


def route(issued, d, h, t):
    # The highest priority belongs to the newest eligible origin. A late copy
    # enters only when both its origin and posting have passed.
    for j in (24, 48, 72):
        if j < h or (d, j) not in issued:
            continue
        posted, tag, peak, last = issued[d, j]
        if posted <= t:
            return (
                j,
                Forecast(3 * peak, "candidate", tag, int((t - posted).total_seconds()), tag),
                last,
                stamp(posted),
            )
    return 0, EMPTY, "", ""


def run(file, out):
    issued, hfile = extract(file)
    out.mkdir(exist_ok=False, parents=True)
    locked = out / "reference.csv"
    write_csv(locked, make())
    ref = [choices(group, "latest") for group in calendar(locked)]
    ledger = []
    series = {}
    for i, d in enumerate(DATES):
        for j, h in enumerate(LEADS):
            t = d - timedelta(hours=h)
            source, q, last, posted = route(issued, d, h, t)
            series[i, j] = source, q
            cur = ref[i]["combined"][j]
            ledger.append(
                dict(
                    origin_utc=stamp(t),
                    target_utc=stamp(d),
                    start_h=h,
                    attempted=int((d, h) in issued),
                    source_lead=source,
                    latest_input_utc=last,
                    posted_utc=posted,
                    edition_id=q.file,
                    peak_kp=format(q.value / 3, ".17g"),
                    reference_file=cur.file,
                    reference_thirds=cur.value,
                )
            )
    trace = out / "decisions.csv"
    write_csv(trace, ledger)
    proof = dict(
        sha256=hfile,
        submitted=len(issued),
        decisions=len(ledger),
        ledger=digest(trace),
        reference=digest(locked),
        backup_kp=3,
        version="latest",
    )
    with (out / "issued.json").open("x", encoding="utf8", newline="") as f:
        json.dump(proof, f, indent=2)
        f.write("\n")
    # Verification starts after recording the predictions and every source choice.
    obs = observations()
    summary = []
    costs = []
    for period, ix in PERIODS.items():
        for label, values in obs.items():
            meta = dict(period=period, truth=label)
            y = [values[i] for i in ix]
            for j, h in enumerate(LEADS):
                pick = [series[i, j][1] for i in ix]
                base = [ref[i]["combined"][j] for i in ix]
                for support in ("direct", "service"):
                    used = [
                        i
                        for i in range(len(ix))
                        if support == "service" or series[ix[i], j][0] == h
                    ]
                    forecasts = [pick[u] for u in used]
                    checks = [base[u] for u in used]
                    truth = [y[u] for u in used]
                    a = stats(forecasts, truth)
                    b = stats(checks, truth)
                    gap = (a["error_thirds"] - b["error_thirds"]) / (3 * len(used)) if used else ""
                    summary.append(
                        dict(
                            **meta,
                            start_h=h,
                            support=support,
                            calendar=len(ix),
                            submitted=sum((DATES[i], h) in issued for i in ix),
                            timely=sum(series[i, j][0] == h for i in ix),
                            reused=sum(series[i, j][0] > h for i in ix),
                            constant=sum(series[i, j][0] == 0 for i in ix),
                            n=a["n"],
                            mae=a["mae"],
                            hits=a["hits"],
                            misses=a["misses"],
                            false_alarms=a["false_alarms"],
                            correct_negatives=a["correct_negatives"],
                            reference_mae=b["mae"],
                            delta_mae=gap,
                        )
                    )
            for method in ("candidate", "reference"):
                acts = [
                    actions(
                        [series[i, j][1] for j in range(3)]
                        if method == "candidate"
                        else ref[i]["combined"],
                        ref[i]["short"],
                    )
                    for i in ix
                ]
                totals = {k: counts([r[k] for r in acts], y) for k in acts[0]}
                cells = regions(totals)
                for name, v in totals.items():
                    loss = float(residual(coefficients(v), POINT) / (2 * len(y)))
                    costs.append(
                        dict(
                            **meta, service=method, rule=name, **v, **cells[name], cost_per_day=loss
                        )
                    )
    write_csv(out / "scores.csv", summary)
    write_csv(out / "actions.csv", costs)
    print("Scored", len(issued), "submitted rows on", len(ledger), "scheduled decisions")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--template", action="store_true")
    g.add_argument("--demo", action="store_true")
    g.add_argument("--submission", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        if a.submission:
            run(a.submission, a.out)
        else:
            create(a.out, a.demo)
    except (ValueError, OSError, csv.Error) as exc:
        p.error(str(exc))
