"""Useful boundary and adversarial tests, plus independent user submissions."""

import csv
import io
import subprocess
import sys
from copy import deepcopy
from itertools import permutations, product
from pathlib import Path

from association import margins
from forecast import by_origin, inputs, make, pool, schedule
from participate import annotate, parse_and_score, roster, score
from wxio import HERE, PANELS, check, put, table


def exhaustive():
    # Every possible assignment of loss pairs within two tiny months.
    docs = {
        "1998-01-01": (3, -1, 1),
        "1998-01-02": (-1, 3, -2),
        "1998-01-03": (3, 3, 1),
        "1998-02-01": (-2, 1, 3),
        "1998-02-02": (1, -3, 1),
    }
    s, c = margins(docs)

    def possible(group):
        cols = list(zip(*group, strict=True))
        for b, a in product(permutations(cols[1]), permutations(cols[2])):
            yield list(zip(cols[0], b, a, strict=True))

    cases = list(docs.values())
    top = [0] * 6
    for a, b in product(possible(cases[:3]), possible(cases[3:])):
        for flags in product(range(2), repeat=5):
            drop = sum(f * sum(x) for f, x in zip(flags, a + b, strict=True))
            for k in range(sum(flags), 6):
                top[k] = max(top[k], drop)
    check(top == c["month"], "assignment test")
    check(s["file"] >= s["month"], "ordering")
    check(margins({"a": (-1, -2, -3)})[0]["file"] == 0, "nonpositive")
    check(margins({"a": (1, 2, 3), "b": (2, 2, 3)})[0]["result"] == "tie", "tie")


def clocks():
    cases = by_origin(inputs())
    checks = 0
    for p in PANELS:
        ledger, _ = pool(cases, p, "base")
        selected = next(r for r in schedule(p, "base", ledger) if r["active"] and r["step"] == 2)
        from datetime import date

        day = date.fromisoformat(selected["day"])

        def same(source):
            return next(
                r
                for r in schedule(p, "base", source)
                if r["target"] == selected["target"] and r["step"] == 2
            )

        before = selected["deadline"]
        altered = {k: v for k, v in ledger.items() if k <= day}
        check(same(altered) == selected, "prefix mismatch")
        backup = selected["backup"]
        altered[day] = (before[:-3] + "01Z", 999, 999, 999, 999, "poison")
        miss = same(altered)
        check(not miss["active"] and miss["x"] == miss["direction"] == 2 * backup, "late report")
        altered[day] = (before, 112, 122, 123, 124, "literal")
        accepted = same(altered)
        check(accepted["active"] and accepted["raw"] == 246, "inclusive instant")
        checks += 3
    check(make(50, 54, None, 70)["direction"] == 104, "missing trend")
    check(make(50, 54, 55, 70)["direction"] == 100, "opposite trend")
    return checks + 2


def examples(results):
    records = []
    for k in ["calendar", "linked", "mae"]:
        with (results / (k + ".csv")).open(encoding="utf8") as f:
            records.extend(
                (k, row)
                for row in csv.DictReader(f)
                if row["screen"] == "base"
                and row["pair"] == "direction"
                and row.get("scope", "calendar") == "calendar"
            )
    expected = {(r["panel"], k): r for k, r in records}
    controls = {}
    folder = results / "examples"
    folder.mkdir(exist_ok=False)
    for p in PANELS:
        source = Path(folder) / (p + "-source.csv")
        submission = Path(folder) / (p + "-submit.csv")
        annotate(source)
        put(source, roster(p))
        subprocess.run(
            [sys.executable, "-IBS", str(HERE / "external.py"), str(source), str(submission)],
            check=True,
        )
        row = score(p, submission)[0]
        for field in ("gain", "scheduled", "scored", "lower", "upper"):
            check(str(row[field]) == expected[p, "mae"][field], p + " score")
        for name, k in [("calendar_first", "calendar"), ("complete_first", "linked")]:
            check(row[name] == int(expected[p, k]["file"]), p + " crossing")
        check(row["complete_month"] == int(expected[p, "linked"]["month"]), p + " month")
        controls[p] = [row["scheduled"], row["complete_first"], row["complete_month"]]
    with submission.open(encoding="utf8") as src:
        data = list(csv.DictReader(src))
    defects = 0

    def reject(payload):
        nonlocal defects
        try:
            parse_and_score(p, io.StringIO(payload.decode("utf8")))
        except ValueError:
            defects += 1
        else:
            raise AssertionError("invalid submission accepted")

    for bad in ["NaN", "9.1234567", "1e25", "inf", "", "=1"]:
        reject(table([dict(data[0], estimate=bad)] + data[1:]))
    for key in [
        "reading",
        "step",
        "target_day",
        "decision_utc",
        "file_id",
        "panel",
        "available",
        "prior",
        "backup",
        "forecast",
    ]:
        reject(table([dict(data[0], **{key: "tampered"})] + data[1:]))
    reject(table(data[:-1]))
    reject(table([data[0]] + data))
    reject(table([data[1], data[0]] + data[2:]))
    reject(table([{**r, "label": "1"} for r in data]))
    bad = deepcopy(data)
    next(row for row in bad if row["available"] == "0")["estimate"] = "-1"
    reject(table(bad))
    return dict(external=controls, invalid=defects)


def run(results):
    exhaustive()
    return dict(assignments=144, clock_and_rule_checks=clocks(), **examples(results))
