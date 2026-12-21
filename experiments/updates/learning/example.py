"""Write a test template, or enter the raw issue with a training-rate fallback.

Stand-alone example. No test outcomes or third-party libraries are read.
"""

import argparse
import csv
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path


def records(path):
    with path.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def export(folder, out, blank):
    spec = folder / "snapshots.json"
    if (
        sha256(spec.read_bytes()).hexdigest()
        != "81d0bec7b4760dc68ed6983c7062272c42bf098c06af5829e9352edeb7d7c494"
    ):
        raise ValueError("Expected the frozen feature inventory")
    for name, h in json.loads(spec.read_bytes())["files"].items():
        if sha256((folder / name).read_bytes()).hexdigest() != h:
            raise ValueError("Changed " + name)
    labels = defaultdict(dict)
    for r in records(folder / "train.csv"):
        if r["event"]:
            if r["label_copy_utc"] >= "2025-02-01T00:00:00Z":
                raise ValueError("Late label")
            labels[r["task"]][r["target_utc"]] = int(r["event"])
    rate = {k: sum(d.values()) / len(d) for k, d in labels.items()}
    keys = "task period clock cycle scheduled_utc decision_utc target_utc".split()
    with out.open("x", newline="", encoding="utf8") as f:
        w = csv.writer(f, lineterminator="\n")
        w.writerow(keys + ["probability"])
        count = 0
        for r in records(folder / "test.csv"):
            # Every candidate in this row has passed the availability rule for this one decision.
            p = rate[r["task"]]
            for i in range(int(r["cycle"]) + 1):
                if r["value_" + str(i)]:
                    if r[f"ready_{i}_utc"] > r["decision_utc"]:
                        raise ValueError("Future forecast")
                    x = float(r["value_" + str(i)])
                    p = float(x >= 5) if r["task"] == "D4" else x
            w.writerow([r[k] for k in keys] + ["" if blank else p])
            count += 1
    print(count, "test keys written")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("rows", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument(
        "--template", action="store_true", help="Write only keys and an empty probability column"
    )
    a = p.parse_args()
    export(a.rows, a.out, a.template)
