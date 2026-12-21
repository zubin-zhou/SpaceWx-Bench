"""Example forecaster. Reads only a blank template and the public test inputs.

Predict the median of the last three observed daily slots when all three
are present. Abstain otherwise. No training, network, labels or package
installation. Use this to check coverage and backup behavior.
"""

from argparse import ArgumentParser
import csv
from hashlib import sha256
import json
from pathlib import Path
from statistics import median


def read(file):
    with file.open("r", newline="", encoding="ascii") as f:
        return list(csv.DictReader(f, strict=True))


def forecasts(views):
    for fold in json.loads((views / "views.json").read_bytes())["files"]:
        path = views / fold
        config = json.loads((path / "fold.json").read_bytes())
        test = path / "test.csv"
        if sha256(test.read_bytes()).hexdigest() != config["test"]:
            raise ValueError("Unexpected test file")
        for row in read(test):
            if "label_release" in row or "observed" in row:
                raise ValueError("Expected test covariates")
            value = None
            if all(row[f"missing{k}"] == "0" for k in (1, 2, 3)):
                value = median(int(row[f"lag{k}"]) for k in (1, 2, 3))
            yield (row["target_utc"], row["lead"], row["decision_utc"]), value


def fill(views, blank, out):
    slots = dict(forecasts(views))
    rows = read(blank)
    for r in rows:
        if r["status"] != "withheld" or r["posted_utc"] or r["sfu"]:
            raise ValueError("Expected blank template")
        y = slots.pop((r["target_utc"], r["lead"], r["decision_utc"]))
        if y is not None:
            r.update(status="issued", posted_utc=r["decision_utc"], sfu=y)
    if slots:
        raise ValueError("Template missing dates")
    with out.open("x", newline="", encoding="ascii") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(rows)


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--views", type=Path, required=True)
    p.add_argument("--template", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    fill(a.views, a.template, a.out)
