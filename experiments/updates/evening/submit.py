"""Submit end-lead flare probabilities. Uses only the standard library and archived tables."""

from argparse import ArgumentParser
from collections import defaultdict
from datetime import timedelta
import csv
import json
from math import fsum
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1] / "reproduce")]
from calendar_x import (
    SLOTS,
    INDEX,
    PERIODS,
    LEADS,
    PRODUCTS,
    FORECASTS,
    LABELS,
    verify,
    digest,
    stamp,
    parse,
    period,
    roster,
    labels,
    midnight,
    need,
    sources,
    write,
)
from value_rules import decimal_value

HEADER = "origin_utc target_utc end_h latest_input_utc posted_utc probability".split()
BACKUP = 0.05


def create(file, mode):
    with file.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER)
        for d, h, cut in roster():
            if mode == "template":
                payload = ["", "", ""]
            elif h == 72:
                payload = ["fixed", stamp(cut - timedelta(minutes=1)), "0.06"]
            elif h == 48:
                # Deliberately too late at the current decision. Still eligible at 24 h.
                payload = ["fixed", stamp(cut), "0.03"]
            else:
                continue
            w.writerow([stamp(cut), stamp(d), h, *payload])


def participant(file):
    before = digest(file)
    plan = {(stamp(c), stamp(d), str(h)): (d, h, c) for d, h, c in roster()}
    out = {}
    with file.open(encoding="utf8", newline="") as f:
        rows = csv.reader(f, strict=True)
        need(next(rows, None) == HEADER, "Expected " + ",".join(HEADER))
        for number, r in enumerate(rows, 2):
            need(
                len(r) == len(HEADER) and all(x and x == x.strip() for x in r),
                f"Malformed row {number}",
            )
            key = tuple(r[:3])
            need(key in plan, f"Repeated or unknown deadline at row {number}")
            d, h, c = plan.pop(key)
            last, posting, s = r[3:]
            at = parse(posting)
            need(at < d, "Every posting must precede the target day")
            if last != "fixed":
                available = parse(last)
                need(
                    available <= at and available < c,
                    "An input postdates issuance or misses the cutoff",
                )
            out[d, h] = at, decimal_value(s, 1)
    need(digest(file) == before, "Submission changed while reading")
    return before, out


def choose(values, d, h, cut):
    """A late prediction can first enter at a later decision about this day."""
    for previous in LEADS[::-1]:
        candidate = values.get((d, previous))
        if previous >= h and candidate is not None and candidate[0] < cut:
            return previous, candidate[0], candidate[1]
    return 0, None, BACKUP


def route(values, product):
    ref = midnight(sources(), product)
    for d, h, cut in roster():
        record = dict(period=period(d), origin_utc=stamp(cut), target_utc=stamp(d), end_h=h)
        lead, posting, prob = choose(values, d, h, cut)
        current = values.get((d, h))
        record.update(
            submitted=int(current is not None),
            current_on_time=int(lead == h),
            source_end_h=lead,
            source_posted=stamp(posting) if posting else "",
            candidate=prob,
        )
        for family in ("all", "twice", "evening"):
            r = ref[d, h, family]
            if r:
                need(r[2] < cut and SLOTS.index(r[0]) <= INDEX[h], "Bad reference clock")
            record[family] = r[1] / 100 if r else BACKUP
            record[family + "_slot"] = r[0] if r else ""
            record[family + "_available"] = stamp(r[2]) if r else ""
            record[family + "_version"] = r[3] if r else ""
        yield record


def scores(rows):
    y = labels()
    by = defaultdict(list)
    for r in rows:
        by[r["period"], r["end_h"]].append((r, *y[parse(r["target_utc"])]))
    need(len(by) == len(PERIODS) * len(LEADS), "Incomplete calendar")
    for (p, h), data in by.items():
        common = dict(
            period=p,
            end_h=h,
            scheduled=len(data),
            submitted=sum(r["submitted"] for r, *_ in data),
            current=sum(r["current_on_time"] for r, *_ in data),
            reused=sum(r["source_end_h"] > h for r, *_ in data),
            fallback=sum(r["source_end_h"] == 0 for r, *_ in data),
        )
        for name, support in (
            ("all", "complete"),
            ("twice", "complete"),
            ("evening", "complete"),
            ("evening", "paired_current"),
        ):
            matched = [
                r
                for r in data
                if r[0]["current_on_time"] and r[0]["evening_slot"] == SLOTS[INDEX[h]]
            ]
            cases = data if support == "complete" else matched
            row = dict(
                **common,
                ref=name,
                support=support,
                n=len(cases),
                events=sum(x[1] for x in cases),
                ambiguous=sum(x[3] for x in cases),
                reference_backups=sum(not x[0][name + "_slot"] for x in cases),
            )
            if not cases:
                yield row
                continue
            cells = []
            for r, truth, alt, unknown in cases:
                a, b = r["candidate"], r[name]
                loss = lambda p, t: (p - t) ** 2
                gap = lambda t: loss(a, t) - loss(b, t)
                deltas = (gap(0), gap(1)) if unknown else (gap(truth),)
                cells.append(
                    (loss(a, truth), loss(b, truth), gap(truth), gap(alt), min(deltas), max(deltas))
                )
            cols = ("brier", "ref_brier", "delta", "scaled_delta", "low_label", "high_label")
            row.update(
                {k: fsum(values) / len(values) for k, values in zip(cols, zip(*cells), strict=True)}
            )
            yield row


def run(file, out, product):
    sha, values = participant(file)
    plans = list(route(values, product))
    out.mkdir(parents=True, exist_ok=False)
    # Retain full binary64 round trips for independent participant scoring.
    ledger = out / "decisions.csv"
    with ledger.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(plans[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(plans)
    receipt = dict(
        product=product,
        choice="first",
        backstop=BACKUP,
        submission=sha,
        rows=len(values),
        scheduled=len(plans),
        forecasts=FORECASTS,
        decisions=digest(ledger),
    )
    with (out / "issued.json").open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(receipt, indent=2) + "\n")
    verify(LABELS)
    write(out / "scores.csv", list(scores(plans)))
    print("Scored", len(values), "submitted rows on", len(plans), "scheduled decisions")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    group = p.add_mutually_exclusive_group(required=True)
    group.add_argument("--template", action="store_true")
    group.add_argument("--demo", action="store_true")
    group.add_argument("--submission", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--product", choices=PRODUCTS, default="DAYPRE")
    a = p.parse_args()
    try:
        if a.submission:
            run(a.submission, a.out, a.product)
        else:
            create(a.out, "template" if a.template else "demo")
    except (ValueError, OSError, csv.Error) as err:
        p.error(str(err))
