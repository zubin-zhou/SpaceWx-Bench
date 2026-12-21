"""Try a real deadline policy with Python's standard library. No network or fitting."""

import csv, datetime as dt, argparse
from collections import defaultdict
from pathlib import Path
from math import fsum, isclose

HERE = Path(__file__).resolve().parent


def policy(old):
    """Change this function. Only two bits from the old window are available."""
    return old["dst"]


def run(select=policy, start=1975, stop=2025):
    annual = defaultdict(list)
    with (HERE / "data/days.csv").open() as f:
        for row in csv.DictReader(f):
            day = dt.date.fromisoformat(row["date"])
            if start <= day.year <= stop:
                flag = select({key: bool(int(row[key])) for key in ("dst", "bz")})
                if type(flag) != bool:
                    raise ValueError("policy must return bool")
                annual[day.year].append((flag, row))
    if set(annual) != set(range(start, stop + 1)):
        raise ValueError("year outside 1975-2025")
    n = sum(map(len, annual.values()))
    k = sum(a for year in annual.values() for a, _ in year)
    result = {}
    for event in ("entry", "occupancy"):
        scores = []
        for y, year in annual.items():
            flags = [a for a, _ in year]
            count = sum(flags)
            d = [float(z["O_W_" + event]) for _, z in year]
            intact = fsum(float(z["W_D_" + event]) for _, z in year)
            scores.append(
                [
                    intact,
                    intact + fsum(x for x, a in zip(d, flags) if a),
                    intact + count * fsum(d) / len(d),
                    intact + fsum(sorted(d)[:count]),
                    intact + fsum(sorted(d, reverse=True)[:count]),
                ]
            )
        result[event] = [1000 * fsum(x) / n for x in zip(*scores)]
    return n, k, result


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument(
        "--when", choices=["dst", "bz", "either", "both", "never"], default="dst"
    )
    p.add_argument("--years", nargs=2, type=int, default=[1975, 2025])
    a = p.parse_args()
    rules = {
        "dst": policy,
        "bz": lambda t: t["bz"],
        "either": lambda t: any(t.values()),
        "both": lambda t: all(t.values()),
        "never": lambda t: False,
    }
    n, k, result = run(rules[a.when], *a.years)
    print(f"D2 | {n:,} midnight targets | fallback on {k:,} | {a.when}")
    print("Brier x 1000 relative to refreshing Dst. Negative favors wind.")
    print(
        "                wind    policy   uniform     best*    worst*   policy-uniform"
    )
    for event, s in result.items():
        print(f"{event:12}", *(f"{x:9.3f}" for x in s), f"{s[1] - s[2]:12.3f}")
    print("Uniform and *bounds match each year's count. The bounds use hindsight.")
    print("Simulation only. Existing gaps stay. Fallback reuses the old forecast.")
