"""Score one ordered probability per event decision with the Python standard library.

Generate a blank CSV with reproduce/schedules.py --template learning/events.
Input rows must be in exactly that order. The full statistical runner in
score.py adds calendar block intervals, calibration bins and comparisons.
"""

import argparse
from collections import defaultdict
import csv
import io
from hashlib import sha256
from itertools import groupby
import json
from math import fsum, log
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "reproduce"))
import schedules
from value_rules import decimal_value

OBSERVATIONS = {
    "kp/data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    "kp/data-2026/observations.csv": "b013ac067e6c6f30f8597d05fcf3bc60eebf04676e1aca54a4b4eb42043c34cf",
    "kp/estimated.csv": "c80f05186d78076920d44267cf20237d8a48c9ce39bb29402abd11ca7945d0ee",
    "flare/data/days.csv": "1564140e678fccc09e3d3b0745525ac9525179cb1b3853c85d9602405f1c6478",
}
KEY = "task period clock cycle scheduled_utc decision_utc target_utc".split()


def require(ok, why):
    if not ok:
        raise ValueError(why)


def parse(path):
    with path.open("rb") as stream:
        raw = stream.read(16 * 1024**2 + 1)
    require(len(raw) <= 16 * 1024**2, "Submission over 16 MiB")
    reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
    require(next(reader, []) == KEY + ["probability"], "Submission header")
    panels = defaultdict(list)
    for i, (row, _) in enumerate(schedules.events(), 2):
        given = next(reader, [])
        require(given[:-1] == row[:-1], "Missing, duplicated or displaced test row " + str(i))
        v = given[-1]
        x = decimal_value(v, 1, "Expected probability at " + str(i))
        panels[tuple(row[:4])].append((row[6], x))
    require(
        next(reader, None) is None and sum(len(z) for z in panels.values()) == 43560,
        "Submission length",
    )
    return panels, sha256(raw).hexdigest()


def read_truth():
    result = {"D4": {"gfz": {}, "dgd": {}}, "D5": {"science": {}, "edited": {}}}
    for name, digest in OBSERVATIONS.items():
        content = (ROOT / "experiments" / name).read_bytes()
        require(sha256(content).hexdigest() == digest, "Changed verification file " + name)
        for r in csv.DictReader(io.StringIO(content.decode(), newline=""), strict=True):
            t = r["target_utc"]
            if name.startswith("flare/"):
                result["D5"]["science"][t] = int(r["flux"])
                result["D5"]["edited"][t] = int(r["edited"]) if r["edited"] else None
            elif name == "kp/estimated.csv":
                result["D4"]["dgd"][t] = int(int(r["estimated_thirds"]) >= 15)
            else:
                result["D4"]["gfz"][t] = int(int(r["kp_thirds"]) >= 15)
    return result


def precision(pairs, pos):
    if pos == 0:
        return ""
    # Each distinct threshold includes all tied forecasts.
    hit = total = 0
    terms = []
    for _, group in groupby(sorted(pairs, reverse=True), key=lambda z: z[0]):
        outcomes = [y for _, y in group]
        hit += sum(outcomes)
        total += len(outcomes)
        terms.append(sum(outcomes) * hit / total)
    return fsum(terms) / pos


def score(rows, labels):
    pairs = [(x, labels[t]) for t, x in rows if labels[t] is not None]
    n = len(pairs)
    positives = sum(y for x, y in pairs)

    def cost(x, y):
        p = max(1e-6, min(1 - 1e-6, x))
        return -log(p if y else 1 - p)

    return dict(
        total=len(rows),
        scored=n,
        lost=len(rows) - n,
        positives=positives,
        rate=positives / n,
        mean=fsum(x for x, _ in pairs) / n,
        brier=fsum((x - y) ** 2 for x, y in pairs) / n,
        log_loss=fsum(cost(x, y) for x, y in pairs) / n,
        average_precision=precision(pairs, positives),
    )


def run(submission, out):
    panels, h = parse(submission)
    observed = read_truth()
    scores = []
    for (task, year, clock, j), rows in panels.items():
        for source, labels in observed[task].items():
            scores.append(
                dict(
                    task=task,
                    period=year,
                    clock=clock,
                    labels=source,
                    cycle=j,
                    method="participant",
                    **score(rows, labels),
                )
            )
    require(len(scores) == 64, "Lost panel")
    # Preserve the task and clock order used in the original reference tables.
    scores.sort(
        key=lambda r: (
            r["task"],
            r["period"],
            r["clock"] == "header",
            r["labels"] in ("dgd", "edited"),
            r["cycle"],
        )
    )
    out.mkdir(exist_ok=False, parents=True)
    with (out / "scores.csv").open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(scores[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(scores)
    obj = dict(submission=h, rows=43560, metrics=len(scores), labels=OBSERVATIONS)
    (out / "report.json").write_bytes((json.dumps(obj, indent=2) + "\n").encode())
    print(len(scores), "point scores, two label sources per test panel")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--submission", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    try:
        run(a.submission, a.out)
    except (OSError, csv.Error, ValueError) as e:
        print(e, file=sys.stderr)
        sys.exit(2)
