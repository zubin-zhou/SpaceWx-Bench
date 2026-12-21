"""Select the available daily-maximum forecasts. No observation inputs."""

import argparse
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path

from weekly import HERE, LOCK, SEC, STOP, digest, need, validate, write_csv

SOURCES = {
    **LOCK,
    "weekly.csv": "e21329996288ebce29b96f2e8b47d8e99c3159b998cca5b936ef7733cf8080f7",
    "../kp/data/updates.csv": "4608ece4d429a2f53b72fa3cdb9346ff2c8dece23450a51720e244c215752a11",
    "../kp/data-2026/updates.csv": "39f8efc50f808a15aa1303e7b0464d10c881263a8ff8656b57b96ae62983e451",
    "../seven/evening.csv": "fc619c14f75b689ff4413ef1821c8e839a66121f5c05fbf52688024bde31f61a",
}
START = datetime(2023, 1, 1)
DATES = tuple(START + timedelta(days=x) for x in range((STOP - START).days))
LEADS = (72, 48, 24)
RULES = ("latest", "first")
POLICIES = ("weekly", "short", "combined", "carry", "constant", "rounded")
# For midnight of the target day, these are the nominal leads of all near-term slots.
SLOTS = (3000, 2850, 2130, 1560, 1410, 690, 120)


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f)


def ts(s):
    return datetime.strptime(s, SEC)


@dataclass(frozen=True)
class Edition:
    channel: str
    file: str
    start: datetime
    issued: datetime
    evidence: datetime
    peak: int

    @property
    def ready(self):
        return max(self.start, self.issued, self.evidence)


def weekly():
    known = {d: [] for d in DATES}
    seen = set()
    for r in read(HERE / "weekly.csv"):
        d = datetime.fromisoformat(r["target_date"])
        first = datetime.fromisoformat(r["week"])
        tag = r["file"]
        q = int(r["largest_kp"])
        need(
            first <= d < first + timedelta(days=27) and 0 <= q <= 9 and (tag, d) not in seen,
            "Weekly key",
        )
        seen.add((tag, d))
        if d in known:
            h = ts(r["issued_utc"])
            m = ts(r["wmo_utc"])
            need(m.strftime("WEKOUT_%Y%m%d%H%M.txt") == tag, "Transmission time")
            known[d].append(Edition("weekly", tag, first, h, m, 3 * q))
    return known


def trajectories():
    paths = {d: [] for d in DATES}
    slots = set()

    def add(day, nominal, channel, r, values):
        delta = (day - nominal).total_seconds() / 60
        need(
            day in paths and delta in SLOTS and (day, nominal) not in slots,
            "Duplicate or unexpected slot",
        )
        slots.add((day, nominal))
        if not r["issued_utc"]:
            need(not r["modified_utc"] and not any(values), "Unissued path")
            return
        need(len(values) == 8 and all(0 <= int(v) <= 27 for v in values), "Invalid path")
        paths[day].append(
            Edition(
                channel,
                r["file"],
                nominal,
                ts(r["issued_utc"]),
                ts(r["modified_utc"]),
                max(map(int, values)),
            )
        )

    for r in read(HERE.parent / "seven/evening.csv"):
        add(
            datetime.fromisoformat(r["target_date"]),
            ts(r["nominal_utc"]),
            "evening",
            r,
            [r[f"kp_{j:02d}"] for j in range(0, 24, 3)],
        )
    for folder in ("data", "data-2026"):
        bins = {}
        for r in read(HERE.parent / "kp" / folder / "updates.csv"):
            target = ts(r["target_utc"])
            d = target.replace(hour=0)
            group = (d, ts(r["scheduled_utc"]))
            if group not in bins:
                bins[group] = (r, [""] * 8, set())
            first, values, seen = bins[group]
            j = target.hour // 3
            need(
                target == d + timedelta(hours=3 * j)
                and j not in seen
                and all(first[k] == r[k] for k in ("file", "modified_utc", "issued_utc")),
                "Mixed file or bin",
            )
            seen.add(j)
            values[j] = r["kp_thirds"]
        for (d, nominal), (r, values, seen) in bins.items():
            need(len(seen) == 8, "Incomplete slots")
            add(d, nominal, "twice", r, values)
    need(len(slots) == len(SLOTS) * len(DATES), "Trajectory calendar")
    return paths


def week_choice(available, rule):
    if not available:
        return None
    recent = max(f.start for f in available)
    copies = [f for f in available if f.start == recent]
    if rule == "printed":
        best = max(f.issued for f in copies)
        tied = [f for f in copies if f.issued == best]
        need(len({x.peak for x in tied}) == 1, "Conflicting values at one printed time")
        return min(tied, key=lambda f: f.evidence)
    need(rule in RULES, "Edition selector")
    func = max if rule == "latest" else min
    return func(copies, key=lambda f: (f.evidence, f.issued))


def daily_choice(available):
    return max(available, key=lambda f: f.start, default=None)


def fields(key, pick, now):
    if not pick:
        return {key + "_file": "", key + "_thirds": "", key + "_age_s": ""}
    age = int((now - pick.issued).total_seconds())
    need(pick.ready <= now and age >= 0, "Forecast beyond deadline")
    return {key + "_file": pick.file, key + "_thirds": pick.peak, key + "_age_s": age}


def make():
    validate(SOURCES)
    w = weekly()
    paths = trajectories()
    panel = []
    for day in DATES:
        for lead in LEADS:
            t = day - timedelta(hours=lead)
            ok = [x for x in w[day] if x.ready <= t]
            last = week_choice(ok, "latest")
            first = week_choice(ok, "first")
            short = daily_choice([x for x in paths[day] if x.ready <= t])
            # Deliberately constrain this diagnostic to identities. Never score such values.
            diag_w = week_choice([x for x in w[day] if max(x.issued, x.start) <= t], "printed")
            diag_s = daily_choice([x for x in paths[day] if max(x.issued, x.start) <= t])
            need(lead != 72 or short is None, "Illegal 72 h trajectory")
            panel.append(
                dict(
                    target=day.date().isoformat(),
                    lead_h=lead,
                    deadline=t.strftime(SEC),
                    **fields("latest", last, t),
                    **fields("first", first, t),
                    **fields("short", short, t),
                    short_channel=short.channel if short else "",
                    weekly_print_changes=int(last != diag_w),
                    weekly_print_too_soon=int(bool(diag_w and diag_w.ready > t)),
                    short_print_changes=int(short != diag_s),
                    short_print_too_soon=int(bool(diag_s and diag_s.ready > t)),
                )
            )
    return panel


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    file = p.parse_args().output
    rows = make()
    write_csv(file, rows)
    print("Decisions", len(rows), digest(file))
