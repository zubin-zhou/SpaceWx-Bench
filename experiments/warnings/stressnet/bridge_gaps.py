"""Cost a missing 12-hour slot when a failure spans it. Count distinct eligible lists."""

from joint import *
from losses import stamp, runs


def calendar(d, lost):
    breaks = []
    for left, right in zip(lost, lost[1:]):
        step = (
            stamp(d.slots[d.names[right]]) - stamp(d.slots[d.names[left]])
        ).total_seconds() / 43200
        check(step >= 1 and step.is_integer(), "Off cadence")
        if step > 1:
            breaks.append((right > left + 1, int(step - 1)))
    forced = sum(flag for flag, n in breaks)
    check(forced <= 1, "Too many eligible runs")
    gaps = sorted(n for flag, n in breaks if not flag)
    # Keep a break at any retained report. A spare run can skip the longest pure gap.
    cost = len(lost) + sum(gaps[: len(gaps) - min(len(gaps), 1 - forced)])
    return 1 + len(breaks), cost


def main(folder, out, bank):
    out.mkdir(parents=True)
    results = []
    for t in ("2025", "2026"):
        panels = []
        problems = []
        for k in ORDER:
            d = Panel(k, t, bank)
            (r,) = [
                r
                for r in read_rows(folder, k, "ranges")
                if (r["period"], r["mode"], r["strategy"], r["budget"], r["percent"], r["runs"])
                == (t, "primary", "full", "6", "5", "2")
            ]
            pair = picked(r)
            raw, p, den = delta(d, pair)
            panels.append((d, pair, raw, p, den))
            problems.append(p)
        masks = []
        cap = d.n * 5 // 100
        enumerate_two(problems, cap, masks)
        check(len({tuple(m) for m in masks}) == len(masks), "Duplicate list")
        for m in masks:
            n, cost = calendar(d, m)
            row = dict(
                period=t,
                eligible=len(m),
                strict_runs=n,
                slots=cost,
                affordable=int(cost <= cap),
                indices=" ".join(map(str, m)),
            )
            for u, pair, raw, p, den in panels:
                u.replay(raw, m, p.value(m))
                check(p.value(m) * p.gain < 0, "Not a joint flip")
                row[u.k] = p.value(m) / den
            results.append(row)
        print(t, len(masks), "lists", flush=True)
    write(out / "bridges.csv", results)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--bank", type=Path, default=HERE / "bank")
    a = p.parse_args()
    main(a.run, a.out, a.bank)
