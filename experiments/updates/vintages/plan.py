"""Freeze all as-of decisions without reading observations, using SQLite.

Run on Python 3.11 with the standard library only. The receipt hashes the
ordered triples (file ID, source cycle or -1, delivered integer forecast).
File IDs are one-based data-row numbers in messages.csv, with 0 for backup.
"""

from collections import Counter, defaultdict
import csv
from datetime import timedelta
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from struct import Struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import archive as db
from extract import HERE, digest, read, need, dump, utc

PERIODS = ("2023-25", "2026")
TASKS = ("D4", "D5")
DEFAULT = {"D4": 6, "D5": 5}
DENOM = {"D4": 3, "D5": 100}
TRIPLE = Struct("<HbB")


def write(path, rows):
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        for r in rows:
            need(r.keys() == rows[0].keys(), "Wrong output fields")
            w.writerow(r)


def aliases():
    return {i: r for i, r in enumerate(read(HERE / "messages.csv"), 1)}


def coverage(c, allused):
    """A message can first become eligible on a later decision for that target."""
    rows = []
    for minutes in db.DELAYS:
        grace = "+" + str(minutes) + " minutes"
        for group in ("retained", "chosen", "revision"):
            total, on_time, possible = c.execute(
                """
                SELECT count(*),
                       sum(ready_utc<=strftime('%Y-%m-%dT%H:%M:%SZ',scheduled_utc,?)),
                       sum(EXISTS (
                           SELECT 1 FROM cells x
                           JOIN schedule d ON x.task=d.task AND x.target_utc=d.target_utc
                           WHERE x.message_id=m.id AND d.scheduled_utc>=m.scheduled_utc
                             AND ready_utc<=strftime('%Y-%m-%dT%H:%M:%SZ',d.scheduled_utc,?)
                       ))
                FROM messages m WHERE m.status=?
                """,
                (grace, grace, group),
            ).fetchone()
            raw = c.execute("SELECT id FROM messages WHERE status=?", (group,))
            ids = {k for (k,) in raw}
            used = {s: len(ids & allused[s, minutes]) for s in db.POLICIES}
            need(all(n <= possible for n in used.values()), "Unreachable message")
            rows.append(
                dict(
                    minutes=minutes,
                    status=group,
                    files=total,
                    own=on_time,
                    any_decision=possible,
                    **{"used_" + s: n for s, n in used.items()},
                )
            )
    return rows


def generate(out):
    out.mkdir(parents=True, exist_ok=False)
    conn = sqlite3.connect(":memory:")
    try:
        base = db.prepare(conn)
        info = aliases()
        ids = {r["member"]: k for k, r in info.items()}
        plan = defaultdict(list)
        checks = []
        used = defaultdict(set)
        for policy in db.POLICIES:
            for grace in db.DELAYS:
                h = sha256()
                counts = Counter()
                for (
                    task,
                    t,
                    j,
                    s,
                    due,
                    source,
                    archive,
                    name,
                    sha,
                    issued,
                    stamp,
                    ready,
                    route,
                    value,
                    pred,
                ) in db.query(conn, policy, grace):
                    need(s <= due < t and j in range(4), "Calendar")
                    if name:
                        idx = ids[name]
                        r = info[idx]
                        need(
                            (archive, sha, issued, stamp, source)
                            == tuple(
                                r[k]
                                for k in (
                                    "archive",
                                    "sha256",
                                    "issued_utc",
                                    "stamp_utc",
                                    "scheduled_utc",
                                )
                            ),
                            "Inconsistent source",
                        )
                        need(ready == max(issued, stamp) <= due and source <= s, "Late source")
                        gap = db.clock(s) - db.clock(source)
                        src = j - gap // timedelta(hours=12)
                        need(0 <= src <= j and gap == timedelta(hours=12 * (j - src)), "Slot order")
                        need(
                            source
                            == utc(
                                db.clock(t).replace(hour=0, minute=0)
                                + timedelta(hours=src * 12 - 48, minutes=30)
                            ),
                            "Wrong target",
                        )
                        need(route == ("direct" if src == j else "older"), "Route")
                        used[policy, grace].add(idx)
                    else:
                        need(
                            all(
                                x is None
                                for x in (source, archive, sha, issued, stamp, ready, value)
                            )
                            and route == "backup",
                            "Default decision",
                        )
                        idx, src, value = 0, -1, DEFAULT[task]
                    need(pred == value / DENOM[task], "Scale")
                    a = (idx, src, value)
                    h.update(TRIPLE.pack(*a))
                    period = PERIODS[int(t[:4] == "2026")]
                    plan[policy, grace, task, period, j].append(a)
                    counts[route] += 1
                need(sum(counts.values()) == base["schedule"], "Missing rows")
                checks.append(
                    dict(
                        policy=policy,
                        minutes=grace,
                        sha256=h.hexdigest(),
                        **{k: counts[k] for k in ("direct", "older", "backup")},
                    )
                )
        write(out / "availability.csv", coverage(conn, used))
        receipt = dict(
            messages=digest(HERE / "messages.csv"),
            sql=digest(HERE / "asof.sql"),
            schema=digest(HERE / "schema.sql"),
            base=base,
            ordered=checks,
            decisions=len(checks) * base["schedule"],
        )
        dump(out / "before-labels.json", receipt)
        print(
            "Sealed",
            receipt["decisions"],
            "decisions",
            digest(out / "before-labels.json"),
            flush=True,
        )
        return plan
    finally:
        conn.close()


def check(out):
    expected = json.loads((out / "before-labels.json").read_bytes())
    need(expected["messages"] == digest(HERE / "messages.csv"), "Message seal")
    return {(r["policy"], r["minutes"]): r["sha256"] for r in expected["ordered"]}


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("Usage: python plan.py NEW_DIRECTORY")
    generate(Path(sys.argv[1]))
