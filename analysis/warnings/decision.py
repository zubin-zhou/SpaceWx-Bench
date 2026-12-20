"""Compare four matched services and silence, with exact pairwise intersections."""

import argparse
import csv
from fractions import Fraction as Q
from pathlib import Path

base = Path(__file__).resolve().parents[1] / "decisions"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--out", type=Path, required=True, help="New result directory")
args = parser.parse_args()
if not __debug__:
    parser.error("Run without -O")
args.out.mkdir(parents=True, exist_ok=False)


def read(f):
    with (base / f).open(encoding="utf8") as h:
        return list(csv.DictReader(h))


def save(name, x):
    with (args.out / (name + ".csv")).open("x", newline="", encoding="utf8") as f:
        w = csv.DictWriter(f, list(x[0]))
        w.writeheader()
        w.writerows(x)


episodes = {r["onset"]: int(r["peak_thirds"]) >= 21 for r in read("coverage/episodes.csv")}
assert len(episodes) == 104 and sum(episodes.values()) == 10
storms = read("storms.csv")
days = read("daily.csv")
policies = read("policies.csv")


def frontier(lines):
    # Intersection of half-lines where a service weakly dominates every competitor.
    for k, (m, b) in lines.items():
        lo, hi = Q(0), float("inf")
        for n, a in lines.values():
            if m > n:
                lo = max(lo, Q(a - b, m - n))
            elif m < n:
                hi = min(hi, Q(a - b, m - n))
            elif b < a:
                hi = -1
        if lo <= hi:
            yield k, str(lo), str(hi), float(lo), float(hi)


data = []
results = []
for yr in ["2025", "2026", "all"]:

    def match(t, yr=yr):
        return yr == "all" or t.startswith(yr)

    e = {k for k in episodes if match(k)}
    lines = {"Silent": (0, 0)}
    sev = {"Silent": (0, 0)}
    for model, code in zip(["Bulletin", "History", "Probability", "Both"], ["B", "R", "S", "SR"]):
        z = {
            r["onset"]: int(r["notice_h"]) >= 12
            for r in storms
            if r["model"] == model.lower() and match(r["onset"])
        }
        assert set(z) == e
        H = sum(z.values())
        S = sum(z[t] for t in e if episodes[t])
        N = H - S
        d = [r for r in days if r["model"] == model.lower() and match(r["date"])]
        F = sum(int(r["false_h"]) for r in d)
        (row,) = [
            r
            for r in policies
            if (r["year"], r["policy"], r["cap"], r["model"]) == (yr, "equal", "5", "Q_" + code)
        ]
        assert H == sum(int(r["hits"]) for r in d) == int(row["hits"]) and F == int(row["false_h"])
        data.append(
            {
                "year": yr,
                "model": model,
                "events": len(e),
                "intense": sum(episodes[t] for t in e),
                "H": H,
                "S": S,
                "N": N,
                "F": F,
                "U48": 48 * H - F,
            }
        )
        lines[model] = (H, -F)
        sev[model] = (48 * S, 48 * N - F)
    for axis, reg in [("credit", lines), ("weight", sev)]:
        for model, l, h, a, b in sorted(frontier(reg), key=lambda r: r[3]):
            results.append(
                {"year": yr, "axis": axis, "model": model, "start": l, "end": h, "lo": a, "hi": b}
            )
save("choices", data)
save("envelope", results)
for r in results:
    print(r["year"], r["axis"], r["model"], r["start"], "to", r["end"])
