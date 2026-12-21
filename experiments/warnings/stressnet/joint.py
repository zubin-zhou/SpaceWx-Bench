"""Post-hoc simultaneous reversal check. Enumerate every list with up to two runs."""

from run import *
from collections import Counter

ORDER = ("KP", "D4", "D5")


def tables(p, cap, w):
    # Single run damage by length and start. Add only terms a run contains.
    d = np.zeros((cap + 1, p.n + 1), np.int64)
    across = np.zeros((w + 1, w + 1, w + 1, p.n + 1), np.int64)
    for term, c in p.terms.items():
        lo, hi = term[0], term[-1]
        lengths = np.arange(hi - lo + 1, cap + 1)
        d[lengths, np.maximum(0, hi - lengths + 1)] += c
        d[lengths, lo + 1] -= c
        # A cross term must touch both runs and skip every index in the gap.
        for e in range(lo + 1, hi):
            for g in range(1, hi - e + 1):
                if all(j < e or j >= e + g for j in term):
                    across[e - lo :, hi - e - g + 1 :, g, e] += c
    return d.cumsum(1), across


def enumerate_two(problems, cap, all_three=None):
    n = problems[0].n
    check(all(p.reports == problems[0].reports for p in problems), "Unaligned report universe")
    w = max(p.width for p in problems)
    check(w <= 5 and 0 < cap < n, "Interval enumeration limits")
    prepared = [tables(p, cap, w) for p in problems]
    base = [p.gain for p in problems]
    check(all(base), "Zero margin")
    counts = Counter()
    best = {}
    extrema = [[v, v] for v in base]

    # Every pair of disjoint runs has unique lengths, start and positive gap.
    def collect(a, b, values, n1, n2=None):
        bits = np.zeros(len(n1), np.uint8)
        for i, q in enumerate(values):
            extrema[i][0] = min(extrema[i][0], int(q.min()))
            extrema[i][1] = max(extrema[i][1], int(q.max()))
            bits |= ((q < 0) if base[i] > 0 else (q > 0)).astype(np.uint8) << i
        hist = np.bincount(bits, minlength=8)
        if all_three is not None and hist[7]:
            for z in np.flatnonzero(bits == 7):
                left = int(n1[z])
                entry = list(range(left, left + a))
                if b:
                    right = int(n2[z])
                    entry += list(range(right, right + b))
                all_three.append(entry)
        for pattern, v in enumerate(hist):
            if not v:
                continue
            counts[a + b, pattern] += int(v)
            if pattern not in best:
                z = int(np.argmax(bits == pattern))
                i = int(n1[z])
                mask = tuple(range(i, i + a))
                if b:
                    j = int(n2[z])
                    mask += tuple(range(j, j + b))
                check(
                    all(p.value(mask) == int(q[z]) for p, q in zip(problems, values)),
                    "Joint witness",
                )
                best[pattern] = mask

    for total in range(1, cap + 1):
        j = np.arange(n - total + 1)
        collect(total, 0, [p.gain - d[total, j] for p, (d, _) in zip(problems, prepared)], j)
        i, z = np.triu_indices(n - total)
        near = np.flatnonzero(z - i + 1 < w)
        gap = z[near] - i[near] + 1
        for a in range(1, total):
            b = total - a
            j = z + a + 1
            e = i[near] + a
            arr = []
            for p, (d, c) in zip(problems, prepared):
                q = p.gain - d[a, i] - d[b, j]
                q[near] -= c[min(w, a), min(w, b), gap, e]
                arr.append(q)
            collect(a, b, arr, i, j)
        check(
            sum(counts[total, t] for t in range(8))
            == n - total + 1 + (total - 1) * (n - total) * (n - total + 1) // 2,
            "Enumeration coverage",
        )
    return counts, best, extrema


def read_rows(folder, k, name):
    with (folder / k / (name + ".csv")).open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def picked(record):
    return (record["classic"],), tuple(record["neural"].split("|"))


def main(folder, out, bank):
    out.mkdir(parents=True)
    cross = []
    all_counts = []
    all_joint = []
    for t in ("2025", "2026"):
        panels = []
        problems = []
        sources = []
        for k in ORDER:
            d = Panel(k, t, bank)
            (r,) = [
                r
                for r in read_rows(folder, k, "ranges")
                if (r["period"], r["mode"], r["strategy"], r["budget"], r["percent"], r["runs"])
                == (t, "primary", "full", "6", "5", "2")
            ]
            pair = picked(r)
            z = delta(d, pair)
            panels.append((d, pair, z, r))
            problems.append(z[1])
            saved = json.loads((folder / k / "masks.json").read_bytes())
            check(saved["rosters"][t] == [[f, d.slots[f]] for f in d.names], "Saved calendar")
            for key in ("low", "high"):
                sources.append((k, key, saved["masks"][r[key + "_id"]][1]))
        for origin, endpoint, lost in sources:
            for d, pair, (raw, p, den), r in panels:
                value = p.value(lost)
                d.replay(raw, lost, value)
                cross.append(
                    dict(
                        period=t,
                        origin=origin,
                        endpoint=endpoint,
                        scored=d.k,
                        missing=len(lost),
                        nominal=p.gain / den,
                        delta=value / den,
                        reversal=int(value * p.gain < 0),
                    )
                )
        cap = d.n * 5 // 100
        counts, best, extrema = enumerate_two(problems, cap)
        print(t, cap, sum(counts.values()), flush=True)
        for (_, _, (_, p, den), r), (lo, hi) in zip(panels, extrema):
            check(
                abs(lo / den - float(r["low"])) < 1e-10
                and abs(hi / den - float(r["high"])) < 1e-10,
                "Enumeration and DP disagree",
            )
        for m in range(1, cap + 1):
            for pattern in range(8):
                all_counts.append(
                    dict(period=t, missing=m, pattern=pattern, lists=counts[m, pattern])
                )
        for goal in range(1, 8):
            ok = [pat for pat in best if pat & goal == goal]
            found = min([best[pat] for pat in ok], key=lambda q: (len(q), q), default=None)
            total = sum(c for (n, pat), c in counts.items() if pat & goal == goal)
            first = len(found) if found else ""
            val = {}
            if found:
                for pidx, (d, _, (raw, p, den), _) in enumerate(panels):
                    v = p.value(found)
                    d.replay(raw, found, v)
                    if goal >> pidx & 1:
                        check(v * p.gain < 0, "No joint reversal")
                    val[d.k] = v / den
            all_joint.append(
                dict(
                    period=t,
                    required="+".join(k for i, k in enumerate(ORDER) if goal >> i & 1),
                    cap=cap,
                    total_lists=sum(counts.values()),
                    qualifying=total,
                    minimum=first,
                    indices=" ".join(map(str, found or [])),
                    **{k: val.get(k, "") for k in ORDER},
                )
            )
    write(out / "joint.csv", all_joint)
    write(out / "patterns.csv", all_counts)
    write(out / "transfer.csv", cross)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--bank", type=Path, default=HERE / "bank")
    a = p.parse_args()
    main(a.run, a.out, a.bank)
