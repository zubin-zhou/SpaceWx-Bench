"""Optional comparison with the historical publication on main."""

from argparse import ArgumentParser
import csv
from datetime import date, timedelta
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def need(ok, detail):
    if not ok:
        raise ValueError(detail)


def check(folder, study):
    lock = json.loads((HERE / "lock.json").read_bytes())
    need(
        sha256((folder / "joint.csv").read_bytes()).hexdigest() == lock["parent_scores"],
        "Parent revision",
    )
    old = [v for v in read(folder / "joint.csv") if "_reverse_" in v["scenario"]]
    new = {v["panel"]: v for v in read(study / "matched/comparison.csv") if v["ratio"] == "0.0"}
    outages = {v["group"]: v for v in read(folder / "outages.csv")}
    need(len(old) == len(new) == 25 and len(outages) == 7, "Panels")
    for v in old:
        label = v["scenario"].replace("_reverse_pair", "").replace("_reverse_", "_")
        r = new[label]
        for j, k in [
            ("eligible", "exposed"),
            ("max_separate", "all_lower"),
            ("minimum", "all_joint"),
            ("episodes", "decisions"),
        ]:
            need(v[j] == r[k], (label, k))
        if label.startswith("radio_3542_"):
            outage = outages[label.split("_")[-1]]
            need((outage["days"], outage["first"]) == (r["range_days"], r["range_start"]), label)
            if r["range_days"]:
                end = date.fromisoformat(r["range_start"]) + timedelta(
                    days=int(r["range_days"]) - 1
                )
                need(outage["last"] == str(end), label)
    cost = {(v["key"], v["column"]): v for v in read(study / "matched/columns.csv")}
    hits = 0
    for v in read(folder / "marginal.csv"):
        if v["mode"] != "reverse":
            continue
        tag = v["comparison"]
        head = v["archive"] + "_" + v["cap_or_period"]
        labels = [""] if v["archive"] != "radio" else ["_" + tag[:-2]]
        if v["archive"] == "radio" and tag[0] in "HPGQ":
            labels.append("_all10")
        for suffix in labels:
            item = cost[head + suffix + "_r0_all", tag]
            need(
                all(v[k] == item[k] for k in ("sum", "divisor", "gap"))
                and v["minimum"] == item["single"],
                (head, tag),
            )
        hits += 1
    need(hits == 56, "Marginal count")
    print(
        "Matched",
        len(old),
        "historical reversal panels,",
        hits,
        "margins and",
        len(outages),
        "outage lengths",
    )


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("results", type=Path)
    p.add_argument("study", type=Path)
    a = p.parse_args()
    check(a.results, a.study)
