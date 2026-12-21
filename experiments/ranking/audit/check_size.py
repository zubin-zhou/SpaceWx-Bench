"""Separate bound checks on re-parsed scores. Consume neither the LP nor its gap."""

import argparse
from fractions import Fraction
import json
from itertools import product
from math import gcd
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replica import Replica, raw, read, unique, ok, schedules, table_of_margins


def run(inputs, proofs, folder, result):
    book = unique(read(folder / "limits.csv"), lambda z: (z["panel"], z["unit"]))
    columns = unique(read(folder / "weights.csv"), lambda z: (z["panel"], z["unit"], z["column"]))
    v = Replica(raw(inputs))
    v.ridge()
    exact = 0
    widest = Fraction(0)
    simple = []
    n = 0
    for name, cap, table, idx, tags, files, current in schedules(v):
        margins, nominal = table_of_margins(table, idx, False)
        for unit in ["relative", "sfu"] if name.startswith("radio") else ["relative"]:
            r = book.pop((name, unit))
            c = proofs.pop(name + "_" + unit)
            used = set(c["files"])
            ok(
                used <= files.keys() and len(used) == int(r["files"]) == len(c["files"]),
                "Allocation",
            )
            den = [abs(x) if unit == "relative" else 1004 * 10**10 for x in nominal]
            lo, hi = Fraction(r["lower_exact"]), Fraction(r["upper_exact"])
            pick = [
                choices[tuple(f for f in max(choices, key=len) if f in used)]
                for choices in margins.values()
            ]
            achieved = min(Fraction(sum(row[j] for row in pick), d) for j, d in enumerate(den))
            ok(
                lo == achieved <= hi
                and abs(float(r["feasible"]) - float(lo)) <= 5.1e-11
                and abs(float(r["ceiling"]) - float(hi)) <= 5.1e-11,
                name,
            )
            w = c["weights"]
            solo, threshold = [], []
            for i, t in enumerate(tags):
                row = columns.pop((name, unit, t))
                high = sum(max(z[i] for z in d.values()) for d in margins.values())
                solo.append(Fraction(high, den[i]))
                ok(
                    w[i] == int(row["weight"])
                    and int(row["divisor"]) == den[i]
                    and solo[-1] == Fraction(row["maximum"]),
                    t,
                )
                g = gcd(*(z[i] - d[()][i] for d in margins.values() for z in d.values()))
                # A better result must exceed hi strictly in every column.
                base = -abs(nominal[i])
                threshold.append(base + g * ((hi * den[i] - base) // g + 1) if g else base)
            ok(
                abs(float(r["weakest_separate"]) - float(min(solo))) <= 5.1e-11
                and r["limited_by"].split() == [k for k, x in zip(tags, solo) if x == min(solo)],
                "Marginal",
            )

            def project(weight):
                return sum(
                    max(sum(x * y for x, y in zip(z, weight)) for z in d.values())
                    for d in margins.values()
                )

            if len(files) <= 9:
                # Enumerate binary schedules directly, even where the optimum is negative.
                ref = [sum(d[()][j] for d in margins.values()) for j in range(len(tags))]
                choices = [
                    [tuple(x - y for x, y in zip(r, d[()])) for r in d.values()]
                    for d in margins.values()
                    if len(d) > 1
                ]
                best = max(
                    min(
                        Fraction(x + sum(z), den[i])
                        for i, (x, z) in enumerate(zip(ref, zip(*state)))
                    )
                    for state in product(*choices)
                )
                ok(best == lo == hi, name)
            else:
                ok(
                    min(solo) <= hi or project(w) < sum(x * y for x, y in zip(threshold, w)),
                    "Upper bound",
                )
            if name.endswith("_H") and unit == "relative":
                for weight in [(1, 1, 1), (3, 2, 1)]:
                    summed = project(weight)
                    base = sum(x * y for x, y in zip(weight, den))
                    simple.append(
                        dict(
                            cap=cap,
                            weights=list(weight),
                            sum_before=base,
                            max_reversed_sum=summed,
                            divisor=1004 * 10**10,
                            upper=str(Fraction(summed, base)),
                        )
                    )
            widest = max(widest, hi - lo)
            exact += int(lo == hi)
            n += 1
    ok(
        n == 46 and not book and not columns and not proofs and widest < Fraction(1, 1000),
        "Roster or width",
    )
    summary = dict(brackets=n, exact=exact, widest=str(widest), H_checks=simple)
    with result.open("x", encoding="utf8", newline="\n") as f:
        json.dump(summary, f, sort_keys=True, indent=2)
        f.write("\n")
    print(n, "bounds checked,", exact, "coincident")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("inputs", "proofs", "limits", "output"):
        ap.add_argument(name, type=Path)
    p = ap.parse_args()
    certs = (
        {f.stem: json.loads(f.read_bytes()) for f in p.proofs.glob("*.json")}
        if p.proofs.is_dir()
        else json.loads(p.proofs.read_bytes())
    )
    run(p.inputs, certs, p.limits, p.output)
