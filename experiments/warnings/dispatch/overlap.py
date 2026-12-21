"""Measure agreement before treating the two source archives as different forecasts."""

import argparse
from collections import defaultdict
import csv
from hashlib import sha256
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def need(v, why):
    if not v:
        raise ValueError(why)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def records(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def audit(private, outputs):
    protocol = digest(HERE / "overlap.md")
    need(protocol == "ba9595014bb8766286272425620222b08419fdfe00a4ae3a287765b0233ad1ff", "Protocol")
    need(
        digest(private / "issues.csv")
        == "79b1111d88f9de832da693bd1b1cf7b9279d93a5d232c9559938a34a239c71dd",
        "Filings",
    )
    need(
        digest(private / "decisions.csv")
        == "f14a6bd88b3d1acc2fc0f7556cfcee8e8b37883b61c6bb226fc78b358da2816f",
        "Decisions",
    )
    groups = defaultdict(list)
    for r in records(private / "issues.csv"):
        groups[r["period"], r["nominal"]].append(r)
    filings = []
    for period, n in [("early", 4746), ("middle", 1096), ("late", 273)]:
        cells = [g for (p, _), g in groups.items() if p == period and len(g) == 3]
        need(
            len(cells) == n - 2 and all({r["days"] for r in g} == {"1", "2", "3"} for g in cells),
            "Three days",
        )
        complete = [g for g in cells if all(r["us"] and r["au"] for r in g)]
        identical = sum(all(int(r["us"]) == int(r["au"]) for r in g) for g in complete)
        filings.append(
            dict(period=period, all_three=len(cells), complete=len(complete), identical=identical)
        )

    def key(r):
        return (r["period"], r["days"], r["clock"], r["deadline"])

    panels = defaultdict(list)
    for z in records(private / "decisions.csv"):
        panels[key(z)].append(z)
    results = []
    for r in records(outputs / "services.csv"):
        if r["backup"] != "RSGA" or r["subset"] != "all":
            continue
        group = panels[key(r)]
        direct = [z for z in group if z["au_current"] and z["us_current"]]
        reuse = [z for z in group if not z["au_current"] and z["au_previous"]]
        with_us = [z for z in reuse if z["us_current"]]
        without_us = [z for z in reuse if not z["us_current"]]
        common = sum(int(z["au_current"]) == int(z["us_current"]) for z in direct)
        changed = sum(int(z["au_previous"]) != int(z["us_current"]) for z in with_us)
        default = sum(int(z["au_previous"]) != 10 for z in without_us)
        need(
            len(group) == int(r["n"])
            and len(reuse) == int(r["reused"])
            and changed + default == int(r["changed"]),
            "Policy count",
        )
        results.append(
            dict(
                period=r["period"],
                days=int(r["days"]),
                clock=r["clock"],
                deadline=r["deadline"],
                paired=len(direct),
                same=common,
                different=len(direct) - common,
                old_vs_current=len(with_us),
                changed_vs_current=changed,
                old_vs_10=len(without_us),
                changed_vs_10=default,
            )
        )
    need(len(panels) == len(results) == 30, "All scenarios")
    return dict(status="passed", design=protocol, filings=filings, panels=results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("private", type=Path)
    p.add_argument("outputs", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    result = audit(a.private, a.outputs)
    with a.out.open("x", encoding="utf8", newline="\n") as f:
        json.dump(result, f, indent=2)
        f.write("\n")
    print("Verified", len(result["panels"]), "scenarios", result["filings"])
