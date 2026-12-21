"""Check each SQLite selection independently against a chronological Python replay.

No input labels. A second check tests synthetic updates in an in-memory database.
Run after plan.py or study.py. Requires only the Python standard library.
"""

import argparse
from collections import defaultdict
from datetime import datetime, timedelta
from hashlib import sha256
from pathlib import Path
import sqlite3
import struct
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from plan import HERE, check, db, dump, need, read, PERIODS, TASKS

sys.path.insert(0, str(HERE.parents[1] / "reproduce"))
import bulletins as b


def candidates():
    rows = {i: r for i, r in enumerate(read(HERE / "messages.csv"), 1)}
    archive = defaultdict(list)
    for num, r in rows.items():
        if r["scheduled_utc"]:
            archive[r["scheduled_utc"]].append(
                (max(r["issued_utc"], r["stamp_utc"]), r["archive"], num)
            )
    for s, m in archive.items():
        m.sort()
        for source in ("iem", "ncei"):
            v = [k for t, n, k in m if n == source]
            if v and source == "iem":
                need(rows[v[0]]["status"] == "chosen", "IEM priority")
                need(all(rows[i]["status"] == "revision" for i in v[1:]), "IEM sequence")
            if source == "ncei":
                need(len(v) <= 1, "Retained version")
    return rows, archive


def appointed(archive, slots, grace, due):
    """Construct all eligible lists in chronological order, then update each policy."""
    records = {}
    for j, s in enumerate(slots):
        cutoff = due[s, grace]
        options = {k: (0, -1) for k in ("ncei", "first", "latest", "dual")}
        for p, k in enumerate(slots[: j + 1]):
            available = [(n, num) for t, n, num in archive.get(k, []) if t <= cutoff]
            if available:
                options["dual"] = (available[0][1], p)
            wire = [num for n, num in available if n == "iem"]
            if wire:
                options["first"] = (wire[0], p)
                options["latest"] = (wire[-1], p)
            for n, num in available:
                if n == "ncei":
                    options["ncei"] = (num, p)
        records[j] = options
    return records


def replay(path):
    expected = check(path)
    design = {k: sha256() for k in expected}
    lookup, archive = candidates()
    due = {}
    selected = defaultdict(list)
    reused = original = total = cross = 0
    for task in TASKS:
        for period in PERIODS:
            grid = list(b.schedule(task, period))
            baseline = {}
            for stream, clock in (("first", "wmo_5"), ("ncei", "modified_5")):
                baseline[stream] = b.reference(task, period, grid, clock)[0]
            for target, slots, _ in grid:
                field = "r3" if task == "D5" else "kp" + target[11:13]
                scale, default = (3, 6) if task == "D4" else (100, 5)
                for grace in (0, 1, 5, 60):
                    for s in slots:
                        if (s, grace) not in due:
                            at = datetime.fromisoformat(s) + timedelta(minutes=grace)
                            due[s, grace] = at.strftime("%Y-%m-%dT%H:%M:%SZ")
                    answers = appointed(archive, slots, grace, due)
                    truth = {
                        k: b.route(slots, target, v, grace, default / scale)
                        for k, v in baseline.items()
                    }
                    for j, people in answers.items():
                        for k, (idx, src) in people.items():
                            value = default
                            ready = None
                            if idx:
                                record = lookup[idx]
                                value = int(record["d" + str(2 - src // 2) + "_" + field])
                                ready = max(record["issued_utc"], record["stamp_utc"])
                                need(ready <= due[slots[j], grace] < target, "Available before use")
                                reused += int(src != j)
                            row = (idx, src, value)
                            selected[task, period, grace, j, k].append(row)
                            design[k, grace].update(struct.pack("<HbB", *row))
                            total += 1
                            if k in truth:
                                ref = truth[k][j]
                                need(
                                    (src, value / scale, ready)
                                    == (
                                        ref["source"],
                                        ref["complete"],
                                        ref["source_available_utc"],
                                    ),
                                    "Original router mismatch",
                                )
                                original += 1
                                cross += int(k == "first" or grace == 5)
    for k, h in design.items():
        need(h.hexdigest() == expected[k], "Decision digest " + str(k))
    need(total == 788544 and original == 394272 and cross == 246420, "Decision support")
    return selected, dict(
        decisions=total,
        reused=reused,
        streams=len(design),
        against_earlier_sources=original,
        against_earlier_settings=cross,
    )


def synthetic():
    """Insert synthetic evidence only inside rolled-back local transactions."""
    con = sqlite3.connect(":memory:")
    failures = 0
    try:
        db.prepare(con)
        slot = "2025-05-31T12:30:00Z"
        get = lambda k="latest": list(db.query(con, k, 5, slot))
        ref = get()
        need(len(ref) == 18 and ref == get("first"), "Known later correction")
        # No change in any previous choice if all post-deadline cells are altered.
        con.execute("SAVEPOINT cutoff")
        con.execute("""UPDATE cells SET scaled=(scaled+1)%27 WHERE message_id IN (
                      SELECT id FROM messages WHERE ready_utc>'2025-05-31T12:35:00Z')""")
        need(ref == get(), "Later version changed the past")
        con.execute("ROLLBACK TO cutoff")
        # A future nominal slot is excluded even if posted implausibly early.
        con.execute("""UPDATE messages SET ready_utc='2025-05-31T12:31:30Z',
            issued_utc='2025-05-31T12:31:00Z', stamp_utc='2025-05-31T12:31:30Z'
            WHERE scheduled_utc='2025-06-01T00:30:00Z' AND archive='iem'""")
        need(ref == get(), "Used a future slot")
        con.execute("ROLLBACK TO cutoff")
        # Place one version exactly on the deadline, then one second later.
        for second in ("00", "01"):
            when = "2025-05-31T12:35:" + second + "Z"
            n = con.execute(
                """UPDATE messages SET ready_utc=?,stamp_utc=?,
                        issued_utc='2025-05-31T12:32:00Z'
                        WHERE scheduled_utc=? AND status='revision'""",
                (when, when, slot),
            ).rowcount
            need(n == 1, "Revision fixture")
            got = get()
            need(
                sum(x[-1] != y[-1] for x, y in zip(got, ref)) == (10 if second == "00" else 0),
                "Deadline edge",
            )
            need(get("first") == ref, "Changed earliest transmission")
            con.execute("ROLLBACK TO cutoff")
        for bad in (
            "UPDATE cells SET scaled=28 WHERE task='D4'",
            "UPDATE cells SET scaled=-1 WHERE task='D5'",
            "UPDATE messages SET ready_utc='2020' WHERE id=1",
            "UPDATE messages SET status='revision' WHERE status='ambiguous_clock'",
            "UPDATE messages SET scheduled_utc='2025-01-01T00:31:00Z' WHERE id=1",
            "UPDATE messages SET archive='other' WHERE id=1",
            "UPDATE messages SET sha256=(SELECT sha256 FROM messages WHERE id=1) WHERE id=2",
            "UPDATE messages SET issued_utc='2025-05-31T12:30:00Z',stamp_utc='2025-05-31T12:31:00Z',ready_utc='2025-05-31T12:31:00Z' WHERE status='revision' AND scheduled_utc='2025-05-31T12:30:00Z'",
            "UPDATE targets SET end_utc=target_utc WHERE task='D4'",
        ):
            try:
                con.execute(bad)
            except sqlite3.IntegrityError:
                failures += 1
            else:
                raise ValueError("Constraint ignored: " + bad)
            con.execute("ROLLBACK TO cutoff")
        for args in (
            ("dual", 2, slot),
            ("unknown", 5, slot),
            ("dual", 5, slot.replace("30", "32")),
            ("first", 0, "2025-01-01"),
        ):
            try:
                list(db.query(con, *args))
            except ValueError:
                failures += 1
            else:
                raise ValueError("Bad request accepted")
        con.rollback()
    finally:
        con.close()
    return dict(
        rejected=failures,
        at_deadline=10,
        second_after=0,
        later_cells_invariant=True,
        future_slot_invariant=True,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("path", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    report = replay(a.path)[1]
    report.update(synthetic())
    print(report)
    dump(a.out, report)
