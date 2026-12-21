"""Evaluate predeclared feedback policies without the test verification table.

The annual calibration loader reads only earlier DSD rows released before the
fold boundary. The on-line process observes dated RSGA feedback, never DSD.
"""

import json
from datetime import date
from pathlib import Path

from archive import HOURS, LAST, LOCK, Archive, N, dates, digest, need, save, write
from menus import actions, reports

POLICIES = ("A", "Am", "Bm", "B", "C", "D")
FIRST = date(2023, 1, 1)


def boundary(year):
    return f"{year - 1}-12-05T00:00:00Z"


def annual_truth(source, fence):
    # Gate each row by its dated release before inspecting the numerical label.
    released = {}
    for row in source.rows("daily.csv"):
        if row["date"] < str(FIRST) or row["eligible_utc"] >= fence:
            continue
        t = date.fromisoformat(row["date"])
        at = max(row["issue_upper_utc"], row["modified_utc"])
        need(
            row["primary"] == "1"
            and t not in released
            and str(t) + "T20:00:00Z" < at == row["eligible_utc"] < fence,
            "Annual release",
        )
        released[t] = (at, int(row["flux"]))
    return released


class History:
    def __init__(self):
        self.loss = [0] * 5
        self.n = 0
        self.latest = ""
        self.last_day = ""

    def push(self, obs, at, a):
        need(a.current and a.clock < str(a.target) + "T20:00:00Z" < at and obs > 0, "Feedback")
        for i in range(5):
            self.loss[i] += abs(4 * (a.x - obs) + i * (a.f - a.x))
        self.n += 1
        self.latest = max(self.latest, at)
        self.last_day = max(self.last_day, str(a.target))

    def send(self, a, tag, fence, out):
        need(self.latest < fence <= a.clock and self.last_day < str(a.target), "Late training")
        i = min(range(5), key=lambda z: (self.loss[z], abs(z - 2), z))
        out[tag + "_n"] = self.n
        out[tag + "_at"] = self.latest
        out[tag + "_last"] = self.last_day
        out[tag + "_quarters"] = i
        out[tag + "_value4"] = 4 * a.x + i * (a.f - a.x)


def annual(views, data, h, dsd_prior, year):
    cutoff = boundary(year)
    by = {tag: History() for tag in POLICIES[:4]}
    for t in dates(FIRST):
        if str(t) + "T20:00:00Z" >= cutoff:
            break
        a = views[t, h]
        if not a.current:
            continue
        r = data.get(t)
        has_report = r and r.release < cutoff
        if t in dsd_prior:
            when, flux = dsd_prior[t]
            by["A"].push(flux, when, a)
            if has_report:
                # The matched subset is known only after both releases.
                by["Am"].push(flux, max(when, r.release), a)
                by["Bm"].push(r.level, max(when, r.release), a)
        if has_report:
            by["B"].push(r.level, r.release, a)
    need(0 < by["Am"].n == by["Bm"].n <= min(by["A"].n, by["B"].n), "Unmatched dates")
    return by


def issue(views, data, h, prior):
    # The pending queue orders deliveries. Unreleased values are not inspected.
    queue = sorted((r.release, t) for t, r in data.items() if FIRST <= t <= LAST)
    start, cursor = 0, 0
    global_rule = History()
    groups = {1: History(), -1: History()}
    for t in dates():
        if t.year != start:
            start = t.year
            fixed = annual(views, data, h, prior[start], start)
        a = views[t, h]
        while cursor < len(queue) and queue[cursor][0] < a.clock:
            at, u = queue[cursor]
            cursor += 1
            b = views[u, h]
            if b.current:
                need(b.clock < b.target.isoformat() + "T20:00:00Z" < at < a.clock, "Causality")
                global_rule.push(data[u].level, at, b)
                if b.state:
                    groups[b.state].push(data[u].level, at, b)
        conditional = bool(a.state and groups[a.state].n)
        local = groups[a.state] if conditional else global_rule
        row = dict(
            target=str(t),
            lead=h,
            decision=a.clock,
            pair=int(bool(a.current)),
            release=a.latest,
            current=a.current,
            x=a.x,
            f=a.f,
            trend2=2 * a.x + a.change,
            state=a.state,
            conditional=int(conditional),
        )
        for tag, history in fixed.items():
            history.send(a, tag, boundary(start), row)
        global_rule.send(a, "C", a.clock, row)
        local.send(a, "D", a.clock, row)
        yield row


def freeze(source, out):
    out.mkdir(parents=True)
    data = reports(source)
    views = actions(data)
    view = out / "actions.csv"
    write(view, (vars(a) for a in views.values()))
    need(source.seen == {"report.csv", "values.csv", "documents.csv"}, "Feature inputs")
    before = digest(view)
    prior = {y: annual_truth(source, boundary(y)) for y in (2024, 2025, 2026)}
    forecasts = out / "decisions.csv"
    write(forecasts, (r for h in HOURS for r in issue(views, data, h, prior)))
    need(digest(view) == before, "Changed actions")
    seal = dict(
        design=LOCK,
        actions=before,
        decisions=digest(forecasts),
        keys=N * len(HOURS),
        annual={y: [len(rows), max(v[0] for v in rows.values())] for y, rows in prior.items()},
    )
    save(out / "seal.json", seal)
    return seal


def check_lock(folder):
    record = json.loads((folder / "seal.json").read_bytes())
    need(
        record["design"] == LOCK
        and record["keys"] == 3012
        and digest(folder / "actions.csv") == record["actions"]
        and digest(folder / "decisions.csv") == record["decisions"],
        "Decision lock",
    )
    return record


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("archive", type=Path)
    p.add_argument("new_output", type=Path)
    a = p.parse_args()
    print(json.dumps(freeze(Archive(a.archive), a.new_output), sort_keys=True))
