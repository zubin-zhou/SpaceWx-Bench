"""Score one service's new Dst-entry probabilities. Python 3.11 standard library.

Use --template for the required rows, --constant to check the clock with
a fixed forecast or --submission for a complete CSV. No model files, NumPy
or test labels are needed to create the template. Scoring uses locked
OMNI2 data in a local cache and never downloads data or uploads entries.
"""

import argparse
from bisect import bisect_left
import csv
from datetime import datetime, timedelta
from hashlib import sha256
import json
from math import fsum
from pathlib import Path
from statistics import median
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "reproduce"))
from value_rules import decimal_value

PANELS = {
    "early": (1975, 1984, "decision"),
    "historical": (1997, 2009, "early"),
    "recent": (2023, 2025, "omni"),
}
HEADER = "partition,end_h,issue_utc,start_utc,end_utc,probability".split(",")
HOUR = timedelta(hours=1)


def require(v, msg):
    if not v:
        raise ValueError(msg)


def clock(t):
    return t.strftime("%Y-%m-%dT%H:%M:%SZ")


def check_probability(s):
    return decimal_value(s, 1, "Probability")


def periods(era):
    a, z, _ = PANELS[era]
    base = datetime(a, 1, 1)
    by = (datetime(a, 12, 5) - base) // HOUR
    length = (datetime(z + 1, 1, 1) - base) // HOUR
    val = range(48, by - 25, 3)
    test = range((datetime(a + 1, 1, 1) - base) // HOUR, length - 23, 3)
    require(val[-1] + 25 < by < test[0] - 48, "Calibration clock")
    return base, val, test


def template(era):
    t0, val, test = periods(era)
    yield HEADER
    for k in (24, 48, 72):
        for subset, when in (("validation", val), ("test", test)):
            for s in when:
                t = t0 + s * HOUR
                yield [
                    subset,
                    str(k),
                    clock(t + (24 - k) * HOUR),
                    clock(t),
                    clock(t + 24 * HOUR),
                    "",
                ]


def write_template(era, file):
    with file.open("x", encoding="utf8", newline="") as f:
        csv.writer(f, lineterminator="\n").writerows(template(era))


def read_service(era, path, constant):
    _, val, test = periods(era)
    if path is None:
        v = check_probability(constant)
        return {k: ([v] * len(val), [v] * len(test)) for k in (24, 48, 72)}
    require(path.stat().st_size < 32 * 1024**2, "Submission exceeds size limit")
    d = {k: ([], []) for k in (24, 48, 72)}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        keys = template(era)
        require(next(reader, None) == next(keys), "Header")
        for i, key in enumerate(keys, 2):
            row = next(reader, None)
            require(row is not None and row[:-1] == key[:-1], f"Missing or wrong key on row {i}")
            d[int(row[1])][int(row[0] == "test")].append(check_probability(row[-1]))
        require(next(reader, None) is None, "Unexpected extra row")
    return d


def observed(cache, era, validation):
    """Stream hourly rows in chronological order, with the index in OMNI2 field 41."""
    a, z, folder = PANELS[era]
    t0 = periods(era)[0]
    source = HERE.parent / "dst-history"
    filename, lock = (
        ("decision/lock.json", "91a8d9b1e9e1a01b1c99a5d6360b12c4455e638d38d26ef651a945762a8933b4")
        if era == "early"
        else ("lock.json", "df07e9446e62fad61617004a2942e798a4b71003700963a4b3ab7698389e7d73")
    )
    cfg = (source / filename).read_bytes()
    require(sha256(cfg).hexdigest() == lock, "Source manifest")
    expected = json.loads(cfg)["years"]
    entries = []
    before = 0
    now = 0
    for year in range(a, (a if validation else z) + 1):
        data = (cache / folder / f"omni2_{year}.dat").read_bytes()
        require(sha256(data).hexdigest() == expected[str(year)]["sha256"], "Changed OMNI2 year")
        lines = data.splitlines()
        require(
            len(lines) == (datetime(year + 1, 1, 1) - datetime(year, 1, 1)) // HOUR, "Year length"
        )
        for j, row in enumerate(lines):
            if validation and t0 + (now + 2) * HOUR >= datetime(a, 12, 5):
                return entries
            cols = row.split()
            require(tuple(map(int, cols[:3])) == (year, j // 24 + 1, j % 24), "OMNI2 chronology")
            y = int(cols[40])
            require(abs(y) < 9999, "Unknown Dst")
            if y <= -50:
                if before >= 24:
                    entries.append(now)
                before = 0
            else:
                before += 1
            now += 1
    return entries


def calibration(when, known, values, level=None):
    negative = [
        p
        for s, p in zip(when, values, strict=True)
        if bisect_left(known, s) == bisect_left(known, s + 24)
    ]
    n = len(negative)
    require(n, "No validation negatives")
    if level is None:
        level = sorted(negative, reverse=True)[n // 20]
    ties = sum(v == level for v in negative)
    fp = sum(v > level for v in negative)
    return dict(
        threshold=level,
        validation=len(when),
        negatives=n,
        tied_negative=ties,
        validation_fp=fp,
        validation_fpr=fp / n,
    )


def decide(values, level):
    raw = [p > level for p in values]
    sent = []
    i = 0
    while i < len(raw):
        if raw[i]:
            sent.extend([True] + [False] * 7)
            i += 8
        else:
            sent.append(False)
            i += 1
    return raw, sent[: len(values)]


def opportunities(test, entries):
    """Find every decision covering an entry by working outwards from the event."""
    visible = [v for v in entries if test[0] <= v < test[-1] + 24]
    windows = []
    mask = [False] * len(test)
    for e in visible:
        possible = range(bisect_left(test, e - 23), bisect_left(test, e + 1))
        require(1 <= len(possible) <= 8, "Boundary")
        for i in possible:
            require(not mask[i], "Repeated outcome in one window")
            mask[i] = True
        windows.append(possible)
    return visible, windows, mask


def leads(test, events, windows, decisions, k):
    answer = []
    for e, candidates in zip(events, windows, strict=True):
        first = next((i for i in candidates if decisions[i]), None)
        answer.append(-1 if first is None else e - (test[first] + 24 - k))
    return answer


def ratio(v, n):
    return v / n if n else None


def statistics(prob, sent, truth, first, possible):
    n = len(truth)
    n_events = len(possible)
    false = sum(r and not y for r, y in zip(sent, truth, strict=True))
    detected = [v for v in first if v >= 0]
    complete = [h for h, ix in zip(first, possible, strict=True) if len(ix) == 8]
    hits = len(detected)
    timely = sum(h >= 6 for h in detected)
    brier = fsum((v - y) ** 2 for v, y in zip(prob, truth, strict=True)) / n
    return dict(
        windows=n,
        negative_windows=n - sum(truth),
        positive_windows=sum(truth),
        brier=brier,
        sent=sum(sent),
        positive_messages=sum(sent) - false,
        false_alarms=false,
        test_fpr=ratio(false, n - sum(truth)),
        false_per_100_days=false * 800 / n,
        events=n_events,
        full_opportunity=len(complete),
        full_hits=sum(h >= 0 for h in complete),
        full_hits_6h=sum(h >= 6 for h in complete),
        hits=hits,
        misses=n_events - hits,
        hits_0h=detected.count(0),
        hits_6h=timely,
        hits_12h=sum(h >= 12 for h in detected),
        hits_24h=sum(h >= 24 for h in detected),
        hits_48h=sum(h >= 48 for h in detected),
        recall=ratio(hits, n_events),
        recall_6h=ratio(timely, n_events),
        first_min=min(detected, default=None),
        first_median=median(detected) if detected else None,
        first_max=max(detected, default=None),
    )


def score(era, data, cache, out):
    out.mkdir(exist_ok=False, parents=True)
    base, val, test = periods(era)
    known = observed(cache, era, True)
    calibration_rows = {}
    actions = {}
    decisions = out / "decisions.csv"
    with decisions.open("x", encoding="utf8", newline="") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(HEADER[1:] + ["signal", "sent_24h"])
        for k, (past, current) in data.items():
            cfg = calibration(val, known, past)
            calibration_rows[k] = cfg
            fire = decide(current, cfg["threshold"])
            actions[k] = fire
            for s, p, a, c in zip(test, current, *fire, strict=True):
                t = base + s * HOUR
                w.writerow(
                    [
                        k,
                        clock(t + (24 - k) * HOUR),
                        clock(t),
                        clock(t + 24 * HOUR),
                        p,
                        int(a),
                        int(c),
                    ]
                )
    receipt = sha256(decisions.read_bytes()).hexdigest()
    info = dict(era=era, thresholds=calibration_rows, decisions_sha256=receipt)
    (out / "before-test.json").write_bytes((json.dumps(info, indent=2) + "\n").encode())
    events, mapping, truth = opportunities(test, observed(cache, era, False))
    rows = []
    for k, (_, current) in data.items():
        for cooldown, fired in zip((0, 24), actions[k]):
            first = leads(test, events, mapping, fired, k)
            row = statistics(current, fired, truth, first, mapping)
            rows.append(dict(era=era, end_h=k, cooldown_h=cooldown, **row))
            print(
                k,
                cooldown,
                "hits at least six hours ahead",
                row["hits_6h"],
                "/",
                len(events),
                "false alarms",
                row["false_alarms"],
            )
    with (out / "scores.csv").open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--era", choices=PANELS, required=True)
    p.add_argument("--cache", type=Path)
    p.add_argument("--out", type=Path, required=True)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--template", action="store_true")
    g.add_argument("--submission", type=Path)
    g.add_argument("--constant")
    a = p.parse_args()
    try:
        if a.template:
            write_template(a.era, a.out)
        else:
            if a.cache is None:
                p.error("Scoring requires --cache")
            score(a.era, read_service(a.era, a.submission, a.constant), a.cache, a.out)
    except (OSError, ValueError, csv.Error) as err:
        print(err, file=sys.stderr)
        sys.exit(2)
