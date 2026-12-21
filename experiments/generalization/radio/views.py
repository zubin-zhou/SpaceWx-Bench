"""Materialize separate training and feature-only test inputs for each lead and year.

The public labels are also used to verify earlier years. Do not give a
training program the benchmark directory or any other fold's data.
"""

from argparse import ArgumentParser
from collections import defaultdict
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from source import require, sha, PLAN
from grid import read, export, save, HORIZONS, KEY, DATES, decision

TABLES = {
    "features.csv": "31c3e7077c8fc4fcc6a638ec39feeef2617e0eb048cf52a2df61142934312b70",
    "routes.csv": "a70f2cbf3e9293d7b892221162d3ba8d5a9348effef66338d10a348184258b83",
    "schedule.csv": "83e5b379fcd19c62e108c83d27a931193e76aedfb2c33d1a4b0cf51fb1bc80db",
}
LABELS = "acd31ae683b325a811f10122215a919ac7c49ebbd2be418f86b222089c9ee05b"
DATES_AUDIT = "f1dc0fe2a29e4801c06c4d8e1fbf27f87df6541e67c80529e52dadf697e649cb"
YEARS = tuple(range(2019, 2027))


def histories(path):
    require(sha(path) == TABLES["features.csv"], "Wrong forecast features")
    panels = defaultdict(list)
    for row, (d, h) in zip(read(path), ((d, h) for d in DATES for h in HORIZONS), strict=True):
        target = {k: str(v) for k, v in decision(d, h).items()}
        require(
            {k: row[k] for k in KEY} == target and row["latest_release"] <= row["decision_utc"],
            "Feature clocks",
        )
        panels[h].append(row)
    return panels


def archived_labels():
    path = HERE / "data/daily.csv"
    require(sha(path) == LABELS, "Different verification copy")
    out = {}
    for row in read(path):
        if row["primary"] == "0":
            continue
        d = row["date"] + "T20:00:00Z"
        require(
            d not in out
            and d < row["eligible_utc"] == max(row["issue_upper_utc"], row["modified_utc"]),
            "Label evidence",
        )
        out[d] = row
    require(len(out) == len(DATES), "Missing observation status")
    return out


def boundary(y):
    return f"{y - 1}-12-05T00:00:00Z"


def fold_id(y, h):
    return f"{y}-{h}"


def train_and_test(features, labels, y):
    stop = boundary(y)
    train = []
    test = []
    for r in features:
        when = r["target_utc"]
        if when < stop and r["decision_utc"] < stop:
            label = labels[when]
            if label["eligible_utc"] < stop and label["flux"]:
                train.append(dict(**r, label_release=label["eligible_utc"], observed=label["flux"]))
        elif when[:4] == str(y):
            require(r["decision_utc"] > stop, "Test decision too early")
            test.append(r)
    return train, test


def build(grid, out, year=None, lead=None):
    require(sha(HERE / "protocol.md") == PLAN and sha(HERE / "timing.md") == DATES_AUDIT, "Plans")
    inputs = histories(grid / "features.csv")
    labels = archived_labels()
    out.mkdir(parents=True, exist_ok=False)
    files = {}
    for y in YEARS:
        if year and y != year:
            continue
        for h in HORIZONS:
            if lead and h != lead:
                continue
            key = fold_id(y, h)
            root = out / key
            root.mkdir()
            train, test = train_and_test(inputs[h], labels, y)
            require(len(test) == sum(d.year == y for d in DATES) and len(train) > 0, "Fold sizes")
            export(root / "train.csv", train)
            export(root / "test.csv", test)
            meta = dict(
                year=y,
                lead=h,
                cutoff=boundary(y),
                first_train=train[0]["target_utc"],
                last_train=train[-1]["target_utc"],
                last_label=max(r["label_release"] for r in train),
                train_count=len(train),
                test_count=len(test),
                train=sha(root / "train.csv"),
                test=sha(root / "test.csv"),
            )
            require(meta["last_train"] < meta["last_label"] < meta["cutoff"], "Fold leakage")
            save(root / "fold.json", meta)
            files[key] = sha(root / "fold.json")
    save(out / "views.json", dict(protocol=PLAN, plan=DATES_AUDIT, files=files))
    print("Training/test views", len(files), sha(out / "views.json"))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("--grid", type=Path, required=True)
    p.add_argument("--year", type=int, choices=YEARS)
    p.add_argument("--lead", type=int, choices=HORIZONS)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    build(a.grid, a.out, a.year, a.lead)
