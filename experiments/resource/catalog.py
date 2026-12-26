"""Audit development calls and their links to reliability queries."""
from pathlib import Path
from collections import Counter
import csv

ROOT = Path(__file__).resolve().parent


def read(name):
    with (ROOT / name).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def check(cond, message):
    if not cond:
        raise ValueError(message)


def key(r):
    return tuple(r[x] for x in ("task", "fold", "issue_utc", "target_utc", "group"))


def main():
    reg, calls, scores, links = map(read, ["registry.csv", "schedule.csv", "development.csv", "bridge.csv"])
    check(len(reg) == 13 and len(scores) == 75, "missing folds or scores")
    check(len(set(map(key, calls))) == len(calls) == 67028, "calendar keys")
    check(all(x["target_utc"] >= x["issue_utc"] for x in calls), "time order")
    print("Task   fold                    test  targets   reliability")
    for r in reg:
        task, fold = r["task"], r["fold"]
        sub = [x for x in calls if (x["task"], x["fold"]) == (task, fold)]
        check(len(sub) == int(r["calls"]) and len({x["target_utc"] for x in sub}) == int(r["targets"]), fold)
        print(f'{task}     {fold:21s} {len(sub):6d}  {r["targets"]:>6s}    {r["stress"]}')
    check(Counter(map(key, links)) == Counter(key(r) for r in calls if r["task"] in ("D7", "D5", "D6")), "join")
    for view, task, n, total in [("R1", "D7", 9018, 21557), ("R2", "D6", 2943, 5886), ("R3", "D5", 1794, 6492)]:
        counts = [int(r["test_options"]) for r in links if r["view"] == view and r["task"] == task]
        check(sum(x > 0 for x in counts) == n and sum(counts) == total, view)
        print(f"{task} -> {view}   {n} test calls with options, {total} input options")
    print("See experiments/resource/registry.csv, schedule.csv, bridge.csv and development.csv")


if __name__ == "__main__":
    main()
