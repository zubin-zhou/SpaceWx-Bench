"""Recount the published event records without observations or dependencies."""
import csv
from pathlib import Path


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def main():
    root = Path(__file__).resolve().parent
    with (root / "allocation.csv").open(encoding="utf-8", newline="") as f:
        data = list(csv.DictReader(f))
    with (root / "burden.csv").open(encoding="utf-8", newline="") as f:
        burden = {(r["group"], r["arm"]): r for r in csv.DictReader(f)}
    print("Proxy replay | 104 storms | timely intervals = covered storms + repeats")
    hits = {}
    for group, count, expected in [
        ("Ridge", 104, (29, 38)), ("LightGBM", 104, (24, 25)),
        ("TCN", 104, (30, 19)), ("Patch", 104, (30, 21)),
        ("Fixed", 39, (8, 13)), ("Cutoffs", 39, (5, 7)), ("Refit", 39, (5, 5)),
    ]:
        if group == "Fixed":
            print("Same 39 storms in 2026 | fixed, cutoffs only, then refit with new cutoffs")
        for arm, h in zip("BR", expected):
            rows = [r for r in data if (r["group"], r["arm"]) == (group, arm)]
            calendar = {r["onset"] for r in rows}
            if group in ("Ridge", "Fixed") and arm == "B":
                reference = calendar
            check(len(rows) == len(calendar) == count and calendar == reference, group)
            check(all((int(r["hours"]) >= 12) == (int(r["timely"]) > 0) for r in rows), arm)
            hits[group, arm] = {r["onset"] for r in rows if int(r["hours"]) >= 12}
            t = sum(int(r["timely"]) for r in rows)
            check(len(hits[group, arm]) == h, "Event count")
            b = burden[group, arm]
            quiet = int(b["flag24"]) + int(b["flag48"]) - int(b["both"])
            print(f"{group:10} {'Bulletin' if arm=='B' else 'History ':8} {t:2} = {h:2} + {t-h:2}"
                  f" | {3*quiet:4} false hours ({quiet/int(b['quiet']):.2%} of quiet targets)")
    shared = len(hits["TCN", "R"] & hits["Patch", "R"])
    check(shared == 14 and len(hits["Refit", "B"] & hits["Refit", "R"]) == 4, "Event overlap")
    print(f"TCN and Patch with history share {shared} hits. The two refits share four.")


if __name__ == "__main__":
    main()
