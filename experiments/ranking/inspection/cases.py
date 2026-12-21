"""Two distinct masked comparisons built from frozen forecasts and metadata.

The clock view uses known outcomes and minute-only report times. The label view
uses exact proxy times and no outcomes. Each is a separate experiment.
"""

from collections import defaultdict
from dataclasses import replace
from functools import lru_cache
from hashlib import sha256
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "vintages")]
from proof import Panel, Record, need
import precision as prior
from precision import b

SPEC = "fb0cd62ebd4b22f3a17fa05f124d63edda70f0a8c79c5bd046e22ea0c9085fda"
VIEWS = ("time_total", "time_scheduled", "kp_bin", "kp_day", "flare")
EDGES = tuple(f"{i}{j}" for i, j in prior.EDGES)
PERIODS = ("2023-25", "2026")
MAIN = 30


def digest(obj):
    return sha256(
        json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()
    ).hexdigest()


@lru_cache(1)
def forecasts():
    need(sha256((HERE / "protocol.md").read_bytes()).hexdigest() == SPEC, "Changed protocol")
    plans, seal = prior.preflight()
    need(json.loads(seal)["minute_only"], "Clock masking")
    return {k: v for k, v in plans.items() if k[0] == "ncei"}


@lru_cache(1)
def times():
    observed = {}
    for r in prior.source():
        if r["archive"] == "ncei" and r["status"] == "retained":
            slot = r["scheduled_utc"]
            second = int(max(r["issued_utc"], r["stamp_utc"])[17:19])
            need(slot not in observed and 0 <= second <= 59, "Proxy second")
            observed[slot] = second
    return observed


@lru_cache(1)
def coarse():
    return prior.bounds(forecasts())[2]


def timing(name, period, ij, kind):
    table = coarse()
    first, second = map(int, ij)
    a, c = [table["ncei", t, period, first, second, kind] for t in ("D4", "D5")]
    _, x, k0, dx, _, _ = a
    _, y, k1, dy, _, _ = c
    need(set(dx) == set(dy), "Time keys across tasks")
    items = tuple(
        Record(k, (min(0, dx[k]), min(0, dy[k])), (max(0, dx[k]), max(0, dy[k])))
        for k in sorted(dx)
    )
    return Panel(name, ("D4_" + kind, "D5_" + kind), (k0, k1), (x, y), items)


def endpoint_copy(panel, s):
    need(0 <= s <= 59 and panel.name.startswith("time_"), "Clock view")
    if s != 59:
        return panel
    zero = (0, 0)
    # No integer time in a recorded minute can exceed the last second.
    return replace(panel, records=tuple(Record(r.key, zero, zero) for r in panel.records))


def time_answers(panel, s):
    values = times()
    return {
        r.key: tuple(a + b for a, b in zip(r.low, r.high, strict=True))
        if values[r.key] > s
        else (0, 0)
        for r in panel.records
    }


def label_task(view):
    need(view in ("kp_bin", "kp_day", "flare"), "Label view")
    return "D5" if view == "flare" else "D4"


def loss_change(x, a, c, y):
    return abs(x - y) - abs(a - y), abs(x - y) - abs(c - y)


def contribution(view, forecast, y):
    top, old, fixed = forecast
    if view == "flare":
        need(y in (0, 100), "Binary observation in percentage points")
        now = (top - y) ** 2
        return now - (old - y) ** 2, now - (fixed - y) ** 2
    need(0 <= y <= 27, "Kp thirds")
    return loss_change(top, old, fixed, y)


def group(view, k):
    return k[:10] if view == "kp_day" else k


@lru_cache(24)
def issued(task, period, ij):
    # No outcome table access here.
    i, j = map(int, ij)
    panels = forecasts()["ncei", task, period]
    obs = times()
    data = {}
    for seq, (k, _, _) in zip(panels, b.schedule(task, period), strict=True):

        def decision(c):
            slot, vals = seq[c]
            late = slot and obs[slot] > MAIN
            return vals[c if late else c + 1]

        # Only the newest possible file can be ambiguous at its own slot.
        # Truncating at i but evaluating at j is the fixed-time counterfactual.
        data[k] = (decision(j), decision(i), seq[j][1][i + 1])
    need(len(data) == len(panels), "Repeated target")
    return data


def label_panel(name, period, ij, view):
    task = label_task(view)
    data = issued(task, period, ij)
    agg = defaultdict(lambda: [0] * 4)
    for k, fc in data.items():
        a = contribution(view, fc, 0)
        bnd = contribution(view, fc, 100 if task == "D5" else 27)
        # Both signed absolute- and squared-loss changes are monotone in
        # the observation on these domains (possibly in opposite directions).
        v = agg[group(view, k)]
        for j in (0, 1):
            v[j] += min(a[j], bnd[j])
            v[j + 2] += max(a[j], bnd[j])
    items = tuple(Record(k, tuple(v[:2]), tuple(v[2:])) for k, v in sorted(agg.items()))
    factor = len(data) * (3 if task == "D4" else 10000)
    return Panel(name, (task + "_total", task + "_scheduled"), (factor, factor), (0, 0), items)


@lru_cache(4)
def labels(task, period):
    return prior.losses(task, period)


def label_answers(view, period, ij):
    task = label_task(view)
    data = issued(task, period, ij)
    out = defaultdict(lambda: [0, 0])
    for (k, fc), y in zip(data.items(), labels(task, period), strict=True):
        v = out[group(view, k)]
        a, c = contribution(view, fc, y)
        v[0] += a
        v[1] += c
    return {k: tuple(v) for k, v in out.items()}


def view(name):
    kind, period, ij = name.split("/")
    need(kind in VIEWS and period in PERIODS and ij in EDGES, "Unknown panel")
    if kind.startswith("time_"):
        return timing(name, period, ij, kind.split("_")[1])
    return label_panel(name, period, ij, kind)


def answers(panel, s=MAIN):
    kind, period, ij = panel.name.split("/")
    if kind.startswith("time_"):
        return time_answers(panel, s)
    need(s == MAIN, "Labels at +30 seconds only")
    return label_answers(kind, period, ij)


def names():
    return ["/".join((kind, period, ij)) for kind in VIEWS for period in PERIODS for ij in EDGES]
