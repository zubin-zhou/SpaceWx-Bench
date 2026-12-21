"""Build a forecast-only SQLite database or query a historical decision.

Calendar keys use UTC. Hold the nominal slot fixed while selecting among
copies actually eligible at this deadline. A slot has up to eighteen cells.
Requires Python 3.11 and SQLite with window functions. No web access.
"""

import argparse
import csv
from datetime import datetime, timedelta
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract import START, END, HERE, COLUMNS, META, utc, read, digest, need

LOCK = "ab1d61e6383133cf54df2fcb615e06134091e8b48fadbd02fc5b78182a7bc62b"
POLICIES = ("ncei", "first", "latest", "dual")
DELAYS = (0, 1, 5, 60)
ASOF = (HERE / "asof.sql").read_text(encoding="utf8")


def clock(s):
    t = datetime.fromisoformat(s[:-1])
    need(utc(t) == s, "UTC seconds required")
    return t


def calendar():
    for offset in range((END - START).days):
        date = START + timedelta(days=offset)
        for task, width in (("D4", 3), ("D5", 24)):
            for h in range(0, 24, width):
                t = date + timedelta(hours=h)
                period = "2026" if t.year == 2026 else "2023-25"
                slots = [utc(date + timedelta(hours=j * 12 - 48, minutes=30)) for j in range(4)]
                yield task, utc(t), utc(t + timedelta(hours=width)), period, slots


def prepare(conn):
    seal = HERE / "seal.json"
    need(digest(seal) == LOCK, "Release manifest")
    cfg = json.loads(seal.read_bytes())
    need(
        cfg["messages"] == digest(HERE / "messages.csv")
        and cfg["design"] == digest(HERE / "protocol.md"),
        "Version lock",
    )
    conn.executescript((HERE / "schema.sql").read_text(encoding="utf8"))
    dates = list(calendar())
    members = sorted(set(s for *_, slots in dates for s in slots))
    conn.executemany("INSERT INTO slots VALUES (?)", [(s,) for s in members])
    conn.executemany("INSERT INTO targets VALUES (?,?,?,?)", [r[:4] for r in dates])
    conn.executemany(
        "INSERT INTO schedule VALUES (?,?,?,?)",
        [(a, b, i, s) for a, b, _, _, slots in dates for i, s in enumerate(slots)],
    )
    cells = []
    for i, row in enumerate(read(HERE / "messages.csv"), 1):
        need(list(row) == META + COLUMNS, "Version fields")
        s = row["scheduled_utc"] or None
        issued, stamp = row["issued_utc"], row["stamp_utc"]
        ready = utc(max(clock(issued), clock(stamp)))
        need(ready <= cfg["cutoff"], "Late source object")
        conn.execute(
            "INSERT INTO messages VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                i,
                row["archive"],
                row["member"],
                row["sha256"],
                s,
                issued,
                stamp,
                row["evidence"],
                ready,
                row["status"],
            ),
        )
        if not s:
            need(not any(row[k] for k in COLUMNS), "Unassigned message")
            continue
        today = clock(s).replace(hour=0, minute=0)
        for pos, name in enumerate(COLUMNS):
            t = today + timedelta(days=1 + pos // 9, hours=0 if pos % 9 == 8 else 3 * (pos % 9))
            need(bool(row[name]) == (START <= t < END), "Panel support")
            if row[name]:
                task = "D5" if name.endswith("r3") else "D4"
                cells.append((i, s, task, utc(t), int(row[name])))
    conn.executemany("INSERT INTO cells VALUES (?,?,?,?,?)", cells)
    conn.commit()
    totals = {}
    for table, n in [
        ("slots", 2740),
        ("targets", 12321),
        ("schedule", 49284),
        ("messages", 4243),
        ("cells", 76230),
    ]:
        totals[table] = conn.execute("SELECT count(*) FROM " + table).fetchone()[0]
        need(totals[table] == n, "Invalid table " + table)
    need(not list(conn.execute("PRAGMA foreign_key_check")), "Key mismatch")
    need(list(conn.execute("PRAGMA integrity_check")) == [("ok",)], "Integrity check")
    return totals


def open_store(path):
    con = sqlite3.connect(path.resolve(strict=True).as_uri() + "?mode=ro", uri=True)
    con.execute("PRAGMA query_only=ON")
    need(con.execute("PRAGMA user_version").fetchone() == (1,), "Unexpected database version")
    return con


def query(conn, policy, minutes, slot=None):
    need(policy in POLICIES and minutes in DELAYS, "Invalid policy or grace")
    if slot:
        clock(slot)
        need(
            conn.execute("SELECT 1 FROM slots WHERE scheduled_utc=?", (slot,)).fetchone(),
            "Off-grid time",
        )
    return conn.execute(ASOF, dict(policy=policy, minutes=minutes, slot=slot))


def run(a):
    if a.build:
        with a.build.open("xb"):
            pass
        con = sqlite3.connect(a.build)
        try:
            print(json.dumps(prepare(con)))
        finally:
            con.close()
        return
    con = open_store(a.db)
    try:
        cursor = query(con, a.policy, a.minutes, a.slot)
        with a.out.open("x", encoding="utf8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow([v[0] for v in cursor.description])
            total = 0
            for row in cursor:
                w.writerow(row)
                total += 1
        print(total, "decisions", a.policy, a.minutes, "minute grace")
    finally:
        con.close()


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    g = p.add_mutually_exclusive_group(required=True)
    g.add_argument("--build", type=Path, help="Create the database at a new path")
    g.add_argument("--db", type=Path, help="Existing database for a query")
    p.add_argument("--slot", help="Nominal slot, e.g. 2025-12-30T00:30:00Z. Omit for all")
    p.add_argument("--policy", choices=POLICIES, default="dual")
    p.add_argument("--minutes", type=int, choices=DELAYS, default=5)
    p.add_argument("--out", type=Path, help="New decision CSV")
    a = p.parse_args()
    if a.db and not a.out or a.build and (a.slot or a.out):
        p.error("Use --build FILE by itself, or --db FILE with --out CSV")
    try:
        run(a)
    except (OSError, ValueError, sqlite3.Error) as err:
        print(err, file=sys.stderr)
        sys.exit(2)
