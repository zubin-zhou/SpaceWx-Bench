"""Replay dual-feed availability and routing offline. No observations or labels are used.

The default reads three strings of 0/1 history gates per segment. With
--reference, regenerate the strings from the released predictions first.
A participant may supply two columns of numerical forecasts for routing.
A circular shift is only applied to already computed *sets*, never to model
inputs or policy decisions. All shifts have equal weight for the reference.
"""

import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import submit

GATES = HERE / "gates.json"
FEEDS = ("M45", "O", "M1")
LEADS = (24, 48, 72)
FORECAST = "forecasts/streams/forecast.csv.gz"


def need(condition, text):
    if not condition:
        raise ValueError(text)


def metadata():
    files = json.loads((HERE.parents[1] / "benchmark/update-results.json").read_bytes())["files"]
    return files[FORECAST]


def dump(obj):
    return (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode("ascii")


def extract(ref):
    import gzip
    from itertools import zip_longest

    source = ref / FORECAST
    stamp = metadata()
    need(
        source.stat().st_size == stamp["bytes"]
        and sha256(source.read_bytes()).hexdigest() == stamp["sha256"],
        "Reference forecast digest",
    )
    masks = {s: {} for s in submit.DAYS}
    with gzip.open(source, "rt", encoding="ascii", newline="") as f:
        for key, r in zip_longest(submit.schedule(), csv.DictReader(f, strict=True)):
            need(key and r and [r[k] for k in submit.HEAD[:4]] == key, "Bad forecast key")
            segment, _, time, _ = key
            val = tuple(r[k + "_emit"] for k in FEEDS)
            need(set(val) <= {"0", "1"} and val[0] <= val[2], "Contradictory gate")
            need(masks[segment].setdefault(time, val) == val, "Different gates by horizon")
    series = {}
    for segment, m in masks.items():
        times = sorted(m)
        fields = {k: "".join(m[t][j] for t in times) for j, k in enumerate(FEEDS)}
        series[segment] = dict(start_utc=times[0], end_utc=times[-1], step_hours=3, **fields)
    return dump(dict(sha256=stamp["sha256"], segments=series))


def gates(blob):
    obj = json.loads(blob)
    need(
        obj["sha256"] == metadata()["sha256"] and list(obj["segments"]) == list(submit.DAYS),
        "Unexpected source or segments",
    )
    issues = {s: [] for s in submit.DAYS}
    for seg, h, t, _ in submit.schedule():
        if h == "24":
            issues[seg].append(t)
    ans = {}
    for seg, times in issues.items():
        block = obj["segments"][seg]
        need(
            block["start_utc"] == times[0]
            and block["end_utc"] == times[-1]
            and block["step_hours"] == 3,
            "Wrong gate period",
        )
        for field in FEEDS:
            need(
                len(block[field]) == len(times) and set(block[field]) <= {"0", "1"}, "Invalid mask"
            )
        for i, t in enumerate(times):
            need(block["M45"][i] <= block["M1"][i], "M45 must be a subset of M1")
            ans[seg, t] = {k: block[k][i] == "1" for k in FEEDS}
    return ans


def rotations(x, y, n):
    # Bit i denotes a recoverable decision in the observed calendar.
    mask = (1 << n) - 1
    a = sum(1 << i for i in x)
    b = sum(1 << i for i in y)
    need((a | b) <= mask and n > 0, "Invalid offset")
    counts = []
    for _ in range(n):
        counts.append((a & b).bit_count())
        a = ((a << 1) & mask) | (a >> (n - 1))
    need(sum(counts) == len(x) * len(y) and counts[0] == len(x & y), "Shift identity")
    ordered = sorted(counts)
    return dict(
        shifts=n,
        observed=counts[0],
        expected=format(sum(ordered) / n, ".12g"),
        minimum=ordered[0],
        q025=ordered[(n - 1) // 40],
        median=ordered[(n - 1) // 2],
        q975=ordered[(39 * n - 1) // 40],
        maximum=ordered[-1],
    )


def describe(name, h, chosen, feed):
    left, right = chosen[feed], chosen["O"]
    n = len(left)
    for tag, rule in [
        ("issued", lambda k: k == h),
        ("missed", lambda k: k != h),
        ("recoverable", lambda k: k > h),
        ("no_direct_or_earlier", lambda k: k == 0),
    ]:
        a, b = ({i for i, k in enumerate(v) if rule(k)} for v in (left, right))
        diff = sum(left[i] != right[i] for i in a & b) if tag == "recoverable" else ""
        keys = dict(segment=name, feed_a=feed, feed_b="O", lead=h)
        union = len(a | b)
        result = dict(
            **keys,
            set=tag,
            n=n,
            a=len(a),
            b=len(b),
            both=len(a & b),
            only_a=len(a - b),
            only_b=len(b - a),
            neither=n - union,
            either=union,
            jaccard=format(len(a & b) / union, ".12g") if union else "",
            different_older=diff,
        )
        control = dict(**keys, **rotations(a, b, n)) if tag == "recoverable" else None
        yield result, control


def route(available, values):
    grid = {seg: {} for seg in submit.DAYS}
    for seg, h, t, y in submit.schedule():
        grid[seg].setdefault(y, {})[int(h)] = t
    for seg, dates in grid.items():
        for y, issues in dates.items():
            if 72 not in issues:
                continue
            need(sorted(issues) == list(LEADS), "Unpaired target")
            for h in LEADS:
                leads = [k for k in LEADS if k >= h]
                picks = {
                    s: next((k for k in leads if available[seg, issues[k]][s]), 0) for s in FEEDS
                }
                r = dict(
                    segment=seg,
                    lead=h,
                    target_utc=y,
                    **{s + "_source_h": k for s, k in picks.items()},
                )
                if values is not None:
                    for j, s in enumerate(submit.SIDES):
                        r[s + "_now"] = values[seg, h, y][j]
                        r[s + "_reuse"] = values[seg, picks[s] or h, y][j]
                yield r


def save(path, rows):
    with path.open("x", encoding="ascii", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


def run(a):
    blob = GATES.read_bytes()
    need(
        sha256(blob).hexdigest()
        == "ce9fead03ff262c072c1e8509802fb321128cedc19964158809defc43ce870b6",
        "History gate digest",
    )
    if a.reference:
        need(extract(a.reference) == blob, "Issued-forecast masks differ from release")
    available = gates(blob)
    v = None
    if a.submission:
        data = submit.load(a.submission)
        v = {}
        counters = {k: iter(x) for k, x in data.items()}
        for s, h, t, y in submit.schedule():
            v[s, int(h), y] = next(counters[s, int(h)])
    a.out.mkdir(exist_ok=False, parents=True)
    decisions = list(route(available, v))
    need(len(decisions) == 58887, "Incomplete paired schedule")
    records = []
    controls = []
    for seg in submit.DAYS:
        for h in LEADS:
            rows = [r for r in decisions if (r["segment"], r["lead"]) == (seg, h)]
            chosen = {k: [r[k + "_source_h"] for r in rows] for k in FEEDS}
            for feed in ["M45", "M1"]:
                for row, extra in describe(seg, h, chosen, feed):
                    records.append(row)
                    if extra:
                        controls.append(extra)
    if a.tables:
        with (a.tables / "streams/overlap.csv").open(encoding="ascii", newline="") as f:
            target = [
                r
                for r in csv.DictReader(f, strict=True)
                if r["feed_a"] in ("M1", "M45") and r["lead"] != "0"
            ]

        def sortkey(d):
            return d["segment"], d["feed_a"], d["lead"], d["set"]

        strings = [{k: str(x) for k, x in r.items()} for r in records]
        need(
            len(target) == 72 and sorted(strings, key=sortkey) == sorted(target, key=sortkey),
            "Different overlap results",
        )
    save(a.out / "decisions.csv", decisions)
    save(a.out / "counts.csv", records)
    save(a.out / "shifts.csv", controls)
    for row in controls:
        if row["lead"] == 24 and row["feed_a"] == "M45":
            print(
                row["segment"],
                "observed",
                row["observed"],
                "mean across all shifts",
                row["expected"],
            )
    print(
        len(decisions), "aligned decisions,", len(records), "set comparisons. No outcomes accessed."
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--reference", type=Path, help="Check masks against full companion")
    p.add_argument("--tables", type=Path, help="Check 72 rows against reference/outputs")
    p.add_argument("--submission", type=Path, help="Also route two columns of Dst predictions")
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    run(a)
