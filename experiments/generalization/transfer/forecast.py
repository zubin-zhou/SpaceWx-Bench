"""Construct scheduled forecasts without access to any verification value."""

import json
from collections import defaultdict
from zipfile import ZipFile

from wxio import (
    CREDIT,
    DAY,
    HERE,
    ISO,
    LIMIT,
    PANELS,
    archive,
    check,
    data_rows,
    days,
    dump,
    identity,
    sha,
    table,
)

B_CLOCKS = {
    "base": "13:00",
    "early": "12:30",
    "late": "14:00",
    "table": "13:00",
    "floor40": "13:00",
}
VERSIONS = ("original", "change_x", "change_f", "both")
EVALUATIONS = ("last", "first", "nonzero", "floor40")


def inputs():
    identity()
    fingerprints = json.loads((HERE / "screens.json").read_bytes())
    for name, key in [("SCREENS.md", "screen"), ("lock.json", "design"), ("inputs.json", "inputs")]:
        check(sha((HERE / name).read_bytes()) == fingerprints[key], name)
    expected = json.loads((HERE / "inputs.json").read_bytes())
    # Do not inflate or read the target member in a prediction or export step.
    with ZipFile(HERE / "inputs.zip") as z:
        check(z.namelist().count("events.csv") == 1, "event member")
        payload = z.read("events.csv")
    check(sha(payload) == expected["events.csv"], "modified events")
    return data_rows(payload)


def screens(panel):
    return (
        list(B_CLOCKS)
        if panel.startswith("B")
        else ["base", "floor40"] + (["same"] if panel == "N96" else [])
    )


def at(panel, regime, d):
    return str(d) + "T" + (B_CLOCKS[regime] if panel.startswith("B") else "23:00") + ":00Z"


def values(r):
    return tuple(int(r[k]) if r[k] else None for k in ("x", "f1", "f2", "f3"))


def by_origin(records):
    groups = defaultdict(lambda: defaultdict(list))
    for r in records:
        groups[r["group"]][ISO(r["day"])].append(r)
    return groups


def choose(items, key, first=False):
    if not items:
        return None
    target = (min if first else max)(map(key, items))
    latest = [r for r in items if key(r) == target]
    if len({values(r) for r in latest}) != 1:
        return None
    return min(latest, key=lambda r: r["key"])


def pool(groups, panel, screen):
    region = "B" if panel.startswith("B") else panel
    start, end = PANELS[panel]
    out = {}
    ledger = []
    for d, items in sorted(groups[region].items()):
        if str(d) > end:
            continue
        limit = at(panel, screen, d)
        kept = []
        for r in items:
            if r["status"] != "ready":
                continue
            stamp = max(r["stamp"], r["second"])
            check(
                stamp <= LIMIT
                and (r["stamp"][:10] == str(d) or region == "N24" and r["stamp"][:10] > str(d)),
                "stamp outside study",
            )
            if region not in ("N15", "N24") and stamp > limit:
                continue
            if region == "N24" and r["stamp"] < str(d) + "T20:00:00Z":
                continue
            if screen == "same" and r["stamp"] != r["second"]:
                continue
            if screen == "table" and (
                r["table_check"] != "aligned"
                or not r["table_issue"].startswith(str(d))
                or r["table_issue"] > limit
            ):
                continue
            if screen == "floor40" and any(v is not None and v < 40 for v in values(r)):
                continue
            kept.append(r)
        selected = choose(kept, lambda r: max(r["stamp"], r["second"]))
        if selected:
            moment = max(selected["stamp"], selected["second"])
            out[d] = (moment, *values(selected), selected["key"])
        if start <= str(d) <= end:
            ledger.append(
                dict(
                    panel=panel,
                    screen=screen,
                    day=d,
                    archives=len(items),
                    valid=sum(r["status"] == "ready" for r in items),
                    eligible=sum(max(r["stamp"], r["second"]) <= limit for r in kept),
                    winner=selected["key"]
                    if selected and max(selected["stamp"], selected["second"]) <= limit
                    else "",
                )
            )
    return out, ledger


def evidence(groups, regime):
    # Explicit same-day as-of gate even on already screened input rows.
    out = {}
    for channel in ("DAYPRE", "3HRCON"):
        out[channel] = {}
        for d, items in groups[channel].items():
            choices = [
                r
                for r in items
                if r["status"] == "ready"
                and r["stamp"][:10] == r["second"][:10] == str(d)
                and max(r["stamp"], r["second"]) <= at("N24", "base", d)
            ]
            if regime in ("nonzero", "floor40"):
                minimum = 40 if regime == "floor40" else 1
                choices = [
                    r for r in choices if min(x for x in values(r) if x is not None) >= minimum
                ]
            row = choose(choices, lambda r: (r["stamp"], r["second"]), first=regime == "first")
            if row:
                out[channel][d] = row
    return out


def make(x, f, prior, backup):
    # Integer half-sfu units. Presence is explicit even if a change is zero.
    if x is None or f is None:
        x = f = backup
        prior = None
    trend = x - prior if prior is not None else 0
    product = trend * (f - x)
    return dict(
        x=2 * x,
        raw=2 * f,
        mid=x + f,
        trend=2 * x + trend,
        capped=2 * x + max(-3, min(3, f - x)),
        direction=2 * f if product > 0 else 2 * x if product < 0 else x + f,
    )


def schedule(panel, screen, ledger, channels=None, version="original"):
    start, end = PANELS[panel]
    shift = int(panel.startswith("B"))
    for target in days(start, end):
        for n in (1, 2, 3):
            d = target - (n - shift) * DAY
            clock = at(panel, screen, d)

            def prior(k):
                row = ledger.get(d - k * DAY)
                return row if row and row[0] <= clock else None

            current = prior(0)
            history = [prior(i) for i in range(1, 8)]
            old = history[n - 1]
            backup = next((row[1] for row in history if row), 100)
            x = f = None
            obsid = predid = ""
            if current and current[n + 1] is not None:
                x, f = current[1], current[n + 1]
                obsid = predid = current[-1]
            if version in ("change_x", "both"):
                obs = channels["3HRCON"].get(d)
                x = int(obs["x"]) if obs else None
                obsid = obs["key"] if obs else ""
            if version in ("change_f", "both"):
                doc = channels["DAYPRE"].get(d)
                f = int(doc[f"f{n}"]) if doc else None
                predid = doc["key"] if doc else ""
            active = x is not None and f is not None
            previous = old[1] if old else None
            pred = make(x, f, previous if active else None, backup)
            check(active or len(set(pred.values())) == 1, "common backup")
            yield dict(
                day=str(d),
                target=str(target),
                step=n,
                deadline=clock,
                active=int(active),
                observation=obsid,
                forecast=predid,
                history=old[-1] if old else "",
                prior=previous or "",
                backup=backup,
                **pred,
            )


def forecasts(root):
    groups = by_origin(inputs())
    output = {"CREDIT.txt": (CREDIT + "\n").encode()}
    logs = []
    for panel in PANELS:
        for screen in screens(panel):
            ledger, selection = pool(groups, panel, screen)
            logs.extend(selection)
            output[panel + "-" + screen + ".csv"] = table(schedule(panel, screen, ledger))
    for regime in EVALUATIONS:
        ledger, _ = pool(groups, "N24", "floor40" if regime == "floor40" else "base")
        channels = evidence(groups, regime)
        for alt in VERSIONS[1:]:
            output[regime + "-" + alt + ".csv"] = table(
                schedule("N24", "base", ledger, channels, alt)
            )
    output["selection.csv"] = table(logs)
    root.mkdir(parents=True, exist_ok=False)
    seal = archive(root / "issued.zip", output)
    dump(root / "issued.json", seal)
    return seal


def read_panel(rows):
    for row in data_rows(rows):
        for k in ("step", "active", "backup", "x", "raw", "mid", "trend", "capped", "direction"):
            row[k] = int(row[k])
        yield row
