"""Synthetic boundary tests plus integrity tests against the live replay."""
from datetime import date
from pathlib import Path
import sys

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import issue
import score


def tests(root, sealed, out):
    passed = []

    def verify(name, test):
        issue.need(test, name)
        passed.append(name)

    def reject(name, func, substring):
        try:
            func()
        except ValueError as exc:
            verify(name, substring in str(exc))
            return
        raise ValueError("Accepted " + name)

    day = date(2023, 1, 1)

    def b(i, x, f, clock="22:00:59", delay=0):
        t = day + i*issue.ONE
        at = str(t+delay*issue.ONE) + "T" + clock + "Z"
        return issue.Bulletin(t, "doc" + str(i), at, x, {1: f, 2: f+1, 3: f+2})

    known = {o.day: o for o in (b(-8, 9, 9), b(-2, 103, 98), b(-1, 99, 105), b(0, 102, 104))}
    get = lambda d: issue.inputs(known, day, d)
    verify("lead relative to origin", get(1)["state"] == 1 and get(2)["state"] == -1
           and get(2)["lag"] == "doc-2")
    verify("missing lag", get(3)["state"] == 0 and get(3)["lag"] == "")
    known[day] = b(0, 99, 106)
    verify("flat trend", get(1)["state"] == 0)
    known[day] = b(0, 102, 102)
    verify("zero revision", get(1)["state"] == 0)
    known[day].forecasts.clear()
    verify("no current prediction", (get(1)["x"], get(1)["f"], get(1)["pair"]) == (99, 99, 0))
    backup = b(-7, 82, 110)
    known = {backup.day: backup}
    verify("day seven included", get(1)["x"] == 82)
    known = {(day - 8*issue.ONE): b(-8, 82, 110)}
    verify("day eight excluded", get(1)["x"] == 100 and get(1)["release"] == "")
    verify("central tie", issue.Pool().best() == 2)
    verify("lower weight tie", issue.Pool([2, 0, 1, 0, 2]).best() == 1)
    hist = {0: issue.Pool([4, 3, 2, 1, 0], 1), 1: issue.Pool(), -1: issue.Pool()}
    verify("empty group fallback", set(issue.weights(hist).values()) == {4})

    def sim(items):
        return issue.simulate(sorted(items, key=lambda z: z.available), 21, day, day, day+4*issue.ONE)[0]

    data = [b(-2, 90, 100), b(-1, 100, 110), b(0, 110, 120, "23:00:00"),
            b(1, 120, 127, "23:00:01"), b(2, 140, 142), b(3, 141, 145)]
    run = sim(data)
    verify("input at equality", run[1]["x"] == 110 and run[1]["pair"])
    verify("feedback at equality withheld", run[1]["C_n"] == 0 and run[2]["C_n"] == 1)
    verify("late current report", not run[2]["pair"] and run[2]["x"] == run[2]["f"] == 110)
    verify("feedback for paired origins only", run[3]["C_n"] == 2)
    verify("frozen stays fixed", run[4]["C_quarters"] != 2 and
           all(x["frozen_quarters"] == 2 for x in run))
    verify("later feedback cannot recast earlier decisions",
           sim(data[:3] + [b(1, 404, 409, "23:00:01")]+data[4:])[:3] == run[:3])
    more = sim(data[:2] + [b(0, 117, 120, delay=2)]+data[3:])
    verify("out of order delivery", more[2]["C_n"] == 0 and more[3]["C_n"] == 1 and
           more[3]["C_last"] == str(day))
    reject("training at cutoff", lambda: issue.Pool().train(run[0], data[2], data[2].available),
           "Causality")
    reject("bad report identity", lambda: sim(data+[data[0]]), "duplicate")
    reject("after cutoff", lambda: issue.checked_time("2026-12-13T15:09:55Z"), "Archive time")
    reject("duplicate key", lambda: score.index(run + [run[0]], ["target", "lead"]), "Duplicate")
    reject("missing label", lambda: score.labels([]), "Incomplete")
    fake = dict(date="2024-01-01", primary="1", flux="115", modified_utc="2024-04-01T00:00:00Z",
                issue_upper_utc="2024-04-02T00:00:00Z", eligible_utc="2024-04-02T00:00:00Z")
    reject("duplicate verification", lambda: score.labels([fake, fake]), "Duplicate")
    reject("bad verification clock", lambda: score.labels([dict(fake, eligible_utc=issue.LIMIT)]),
           "Verifier time")

    # Exercise the actual pin and seal. Keep original data and decisions read-only.
    out.mkdir(parents=True, exist_ok=False)
    (out / "joint").mkdir()
    (out / "joint/inputs.zip").write_bytes(b"altered")
    reject("wrong input identity", lambda: score.validate_files(out), "Wrong version")
    (out / "seal.json").write_bytes((sealed / "seal.json").read_bytes())
    (out / "initial.csv").write_bytes((sealed / "initial.csv").read_bytes())
    altered = (sealed / "policy.csv").read_bytes().replace(b"2024-01-01,21,", b"2024-01-01,22,", 1)
    (out / "policy.csv").write_bytes(altered)
    reject("changed forecast", lambda: score.validate_seal(out), "Changed policy")
    (out / "seal.json").write_bytes(b"{}")
    reject("replaced seal", lambda: score.validate_seal(out), "Unknown decision")
    score.validate_files(root)
    score.validate_seal(sealed)
    return passed


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    for name in ("root", "sealed", "out"):
        p.add_argument(name, type=Path)
    opts = p.parse_args()
    print(tests(opts.root, opts.sealed, opts.out))
