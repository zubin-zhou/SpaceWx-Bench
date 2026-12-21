"""As-of observations, actions and correlated release states. No loss calculations."""

import json
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from hashlib import sha256

from archive import DAY, HOURS, SCALE, dates, need, parse, units, upper
from frontier import subsets

HISTORICAL = "20240618RSGA-a383b940414d982e"
MAX_DELAY = 10800


@dataclass(frozen=True)
class Report:
    file: str
    release: str
    level: int
    curve: dict


@dataclass(frozen=True)
class Action:
    target: date
    h: int
    clock: str
    current: str
    x: int
    f: int
    change: int
    latest: str

    @property
    def state(self):
        # No magnitude thresholds or imputation of an unknown trend.
        z = self.change * (self.f - self.x)
        return (z > 0) - (z < 0)


def reports(source):
    readings = {r["doc"]: r for r in source.rows("report.csv")}
    result, ids = {}, {}
    for item in source.rows("documents.csv"):
        if item["kind"] != "RSGA":
            continue
        file = item["doc"]
        r = readings.pop(file)
        if item["status"] != "ready" or r["status"] != "ready":
            continue
        t = date.fromisoformat(item["origin"])
        release = max(upper(item["issued_utc"]), item["archive_utc"])
        need(
            t not in result
            and file.endswith(item["sha256"][:16])
            and str(t) == r["date"]
            and int(r["flux"]) > 0
            and str(t) + "T20:00:00Z" <= min(item["issued_utc"], item["archive_utc"])
            and release == item["eligible_utc"] == r["release"] <= "2026-12-13T15:09:54Z",
            file,
        )
        result[t] = Report(file, release, int(r["flux"]), {})
        ids[file] = t
    need(not readings and len(result) == 1363, "RSGA inventory")
    for v in source.rows("values.csv"):
        if v["doc"] not in ids or int(v["flux"] or 0) <= 0:
            continue
        t = ids[v["doc"]]
        y = date.fromisoformat(v["date"])
        curve = result[t].curve
        need(y not in curve and (y - t).days == int(v["position"]) in (1, 2, 3), "Printed dates")
        curve[y] = int(v["flux"])
    return result


def action(data, t, h, lost=()):
    n = (h + 3) // 24
    day = t - n * DAY
    clock = str(day) + "T23:00:00Z"

    def get(k):
        r = data.get(day - k * DAY)
        return r if r and r.release <= clock and r.file not in lost else None

    now = get(0)
    if now is None or t not in now.curve:
        backup = next((r for k in range(1, 8) if (r := get(k))), None)
        x = backup.level if backup else 100
        return Action(t, h, clock, "", x, x, 0, backup.release if backup else "")
    lag = get(n)
    return Action(
        t,
        h,
        clock,
        now.file,
        now.level,
        now.curve[t],
        now.level - lag.level if lag else 0,
        max(now.release, lag.release if lag else ""),
    )


def actions(data):
    rows = {(t, h): action(data, t, h) for t in dates(date(2023, 1, 1)) for h in HOURS}
    need(len(rows) == 4107 and all(a.latest <= a.clock for a in rows.values()), "View schedule")
    for h in HOURS:
        need(sum(bool(rows[t, h].current) for t in dates()) == 983, "Pair coverage")
    return rows


def sealed(source, views):
    predictions = defaultdict(dict)
    for file in ("predictions.csv", "translated.csv"):
        observed = set()
        for r in source.rows(file):
            when, h = r.pop("target_utc"), int(r.pop("lead"))
            key = date.fromisoformat(when[:10]), h
            need(
                when[10:] == "T20:00:00Z"
                and key not in observed
                and r.pop("decision_utc") == views[key].clock,
                "Prediction key",
            )
            observed.add(key)
            predictions[key].update({k: units(v) for k, v in r.items()})
        need(observed == {(t, h) for t in dates() for h in HOURS}, "Sealed forecast roster")
    for key, f in predictions.items():
        a = views[key]
        need(
            f["x"] == a.x * SCALE and f["f"] == a.f * SCALE and 2 * f["half"] == f["f"] + f["x"],
            "Forecast mismatch",
        )
        if not a.current:
            need(set(f.values()) == {a.x * SCALE}, "Common fallback")
        f["trend"] = (2 * a.x + a.change) * (SCALE // 2)
    return dict(predictions)


def radio_options(source, data, views, forecasts):
    revised = {}
    for r in source.rows("older.csv"):
        clock, late = r.pop("decision"), r.pop("lost")
        t, h = date.fromisoformat(r.pop("target")[:10]), int(r.pop("lead"))
        need(
            late == HISTORICAL and clock == views[t, h].clock and (t, h) not in revised,
            "Old release",
        )
        revised[t, h] = {k: units(v) for k, v in r.items()}
    deadlines = defaultdict(list)
    for key in sorted(forecasts):
        deadlines[views[key].clock].append(key)
    ambiguous = defaultdict(dict)
    for report in data.values():
        stamp = parse(report.release)
        clock = str(stamp.date()) + "T23:00:00Z"
        sec = int((parse(clock) - stamp).total_seconds())
        if 0 <= sec < MAX_DELAY and clock in deadlines:
            ambiguous[clock][report.file] = sec + 1
    out, changed = [], set()
    for clock, keys in sorted(deadlines.items()):
        first = ambiguous[clock]
        states = {}
        for absent in subsets(first):
            values = {}
            for t, h in keys:
                a = action(data, t, h, absent)
                if not a.current:
                    row = {k: a.x * SCALE for k in forecasts[t, h]}
                elif HISTORICAL in absent:
                    row = revised[t, h]
                    changed.add((t, h))
                else:
                    need(not absent, ("Unknown history effect", clock))
                    row = forecasts[t, h]
                need(
                    row["x"] == a.x * SCALE
                    and row["f"] == a.f * SCALE
                    and row["trend"] == (2 * a.x + a.change) * (SCALE // 2),
                    "Affected inputs",
                )
                values[h] = (str(t), row)
            states[absent] = values
        out.append((clock[:10], first, states))
    need(
        changed == set(revised)
        and len(changed) == 3
        and len(out) == 1006
        and sum(len(a) for _, a, _ in out) == 986,
        "Release menu",
    )
    return out


def bulletin_options(source):
    messages = {}
    for r in source.rows("messages.csv"):
        s = r["archive"]
        if r["status"] != {"iem": "chosen", "ncei": "retained"}[s]:
            continue
        key = (s, parse(r["scheduled_utc"]))
        need(key not in messages and key[1].hour in (0, 12) and key[1].minute == 30, "Schedule")
        release = max(
            upper(r["issued_utc"]), upper(r["stamp_utc"]) if s == "iem" else r["stamp_utc"]
        )
        messages[key] = (parse(release), r)
    need(len(messages) == 4221, "Archive roster")
    for s in ("iem", "ncei"):
        cases = []
        for day in dates(date(2023, 1, 1)):
            deadline = parse(str(day - DAY) + "T12:35:00Z")
            first, slots = {}, {}
            for i in range(4):
                slot = deadline - timedelta(minutes=5, hours=12 * i)
                if (s, slot) not in messages:
                    continue
                clock, r = messages[s, slot]
                if clock > deadline:
                    continue
                slack = int((deadline - clock).total_seconds())
                name = r["sha256"]
                if slack < MAX_DELAY:
                    first[name] = slack + 1
                prefix = "d" + str((day - slot.date()).days) + "_"
                keys = [f"kp{k:02d}" for k in range(0, 24, 3)] + ["r3"]
                numbers = tuple(int(r[prefix + k]) for k in keys)
                need(all(0 <= z <= 27 for z in numbers[:-1]) and 0 <= numbers[-1] <= 100, "Units")
                slots[i] = name, numbers
            states = {}
            for absent in subsets(first):
                usable = {i: nums for i, (file, nums) in slots.items() if file not in absent}
                new = usable.pop(0, None)
                old = usable[min(usable)] if usable else (6,) * 8 + (5,)
                states[absent] = (old if new is None else new, old)
            cases.append((str(day), first, states))
        yield s, cases


def menu_hash(rows):
    h = sha256()
    for t, first, states in rows:
        entry = [t, first, sorted(states.items())]
        h.update(json.dumps(entry, sort_keys=True, separators=(",", ":")).encode() + b"\n")
    return h.hexdigest()
