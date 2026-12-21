"""D5 on archived first or last editions. Negative Brier gaps favor the first named option."""

from argparse import ArgumentParser
from datetime import datetime
from pathlib import Path
from functools import lru_cache
import numpy as np
from threadpoolctl import threadpool_limits

from issued import check, ROWS
from calendar_x import DATES, PERIODS, SLOTS, LEADS, labels, need, write

N = 10000


def designs():
    for name, (a, b) in PERIODS.items():
        for skip in (0, 3):
            cut = datetime(a, 1, 1)
            ids = [i for i, d in enumerate(DATES) if (d - cut).days >= skip and d.year < b]
            yield name, skip, np.array(ids)
    for year in range(2013, 2026):
        yield str(year), 0, np.array([i for i, d in enumerate(DATES) if d.year == year])


def groups(ids):
    by = [(DATES[i].year, (DATES[i] - datetime(DATES[i].year, 1, 1)).days // 28) for i in ids]
    codes = {q: j for j, q in enumerate(dict.fromkeys(by))}
    sizes = tuple(sum(q[0] == y for q in codes) for y in sorted(set(z[0] for z in codes)))
    return np.array([codes[q] for q in by]), sizes


@lru_cache(maxsize=4)
def draws(sizes):
    rng = np.random.default_rng(172201)
    return np.column_stack([rng.multinomial(n, np.full(n, 1 / n), size=N) for n in sizes]).astype(
        float
    )


def interval(records, idx, sizes):
    """Vectorized bootstrap using exact integer counts and squared percentages."""
    totals = np.zeros((sum(sizes), 3 * len(records)), dtype=np.int64)
    x = np.column_stack([a for (_, parts) in records for a in parts])
    np.add.at(totals, idx, x)
    need(abs(totals).max() * sum(sizes) < 2**52, "Preserve integral sums")
    active = (totals[:, 2::3] > 0).sum(0)
    sampled = draws(sizes) @ totals.astype(float)
    for k, (r, _) in enumerate(records):
        num = sampled[:, 3 * k]
        gap = sampled[:, 3 * k + 1]
        changed = active[k]
        n = num > 0
        r.update(changed_blocks=int(changed), valid_draws=int(n.sum()))
        if changed >= 2 and n.mean() >= 0.95:
            r["low"], r["high"] = np.quantile(gap[n] / (10000 * num[n]), [0.025, 0.975])


def accuracy(r, a, b, x, y):
    """Complete or intersected service Brier scores. Minus one is never a valid percentage."""
    mask = (a >= 0) & (b >= 0)
    m = mask.astype("int64")
    verify, scale, unknown = y.T
    changed = (a != b) & mask
    loss = (a - 100 * verify) ** 2
    rival = (b - 100 * verify) ** 2
    diff = m * (loss - rival)
    count = int(m.sum())
    r.update(
        days=len(a),
        positive=int(verify.sum()),
        n=count,
        events=int(verify[mask].sum()),
        changes=int(changed.sum()),
        source_changes=int((x & mask).sum()),
        improve=int((diff < 0).sum()),
        worsen=int((diff > 0).sum()),
        equal_after_change=int(((diff == 0) & changed).sum()),
        ambiguous=int(unknown[mask].sum()),
        affected=int(unknown[changed].sum()),
        signed_sum=int(diff.sum()),
    )
    if count:
        den = count * 10000
        effect0 = m * (a - b) * (a + b)
        effect1 = m * (a - b) * (a + b - 200)
        l0 = np.where(unknown, np.minimum(effect0, effect1), diff)
        l1 = np.where(unknown, np.maximum(effect0, effect1), diff)
        alt = np.where(scale, effect1, effect0)
        need((l0 <= diff).all() and (diff <= l1).all(), "Unknown event bound")
        r.update(
            mean_a=a[mask].mean() / 100,
            mean_b=b[mask].mean() / 100,
            mean_abs_change=abs(a - b)[mask].mean() / 100,
            a_brier=loss[mask].sum() / den,
            b_brier=rival[mask].sum() / den,
            delta=diff.sum() / den,
            scaled_delta=alt.sum() / den,
            minimum=l0.sum() / den,
            maximum=l1.sum() / den,
        )
    return r, (m, diff, changed.astype("int64"))


def decisions(raw):
    p = raw["percent"]
    base = np.full(len(p), 5)
    empty = np.full(len(p), -1)

    def emit(pos):
        return np.where(pos >= 0, p[ROWS, pos], 5)

    direct = np.where(raw["direct"], p, -1)
    triple = (direct[:, 2:5] >= 0).all(axis=1)
    for k, name in enumerate(SLOTS):
        final = raw["service"][:, k]
        reduced = raw["withheld"][:, k]
        previous = raw["service"][:, k - 1] if k > 0 else empty
        old = emit(previous)
        value = emit(final)
        mid = emit(reduced)
        yield ("new_slot", name, value, mid, final != reduced)
        yield ("chronological", name, value, old, final != previous)
        yield ("delayed", name, mid, old, reduced != previous)
        if k:
            yield ("direct", name, direct[:, k], direct[:, k - 1], base > 0)
        if k in (3, 4):
            yield (
                "triple",
                name,
                np.where(triple, direct[:, k], -1),
                np.where(triple, direct[:, k - 1], -1),
                base > 0,
            )
    for i, h in enumerate(LEADS):
        for a, b in (("all", "twice"), ("all", "evening"), ("evening", "twice")):
            v = raw[a][:, i]
            w = raw[b][:, i]
            yield (a + "-" + b, str(h), emit(v), emit(w), v != w)


def run(folder):
    archive = check()
    y = np.array(list(labels().values()), dtype=np.int64)
    transitions = []
    midnight = []
    counts = []
    for (pil, choice), raw in archive.items():
        scenarios = list(decisions(raw))
        for name, skip, ids in designs():
            header = dict(product=pil, choice=choice, period=name, skip=skip)
            for k, slot in enumerate(SLOTS):
                val = raw["percent"][ids, k]
                present = val >= 0
                eligible = raw["direct"][ids, k]
                selected = raw["service"][ids, k]
                counts.append(
                    dict(
                        **header,
                        slot=slot,
                        days=len(ids),
                        available=present.sum(),
                        eligible=eligible.sum(),
                        late=(present & ~eligible).sum(),
                        carry=((selected >= 0) & (selected < k)).sum(),
                        fallback=(selected < 0).sum(),
                        positive=y[ids, 0].sum(),
                        direct_positive=y[ids[eligible], 0].sum(),
                    )
                )
            for i, h in enumerate(LEADS):
                for family in ("all", "evening", "twice"):
                    source = raw[family][ids, i]
                    d = dict(
                        **header,
                        slot=family + "-" + str(h),
                        days=len(ids),
                        positive=y[ids, 0].sum(),
                        fallback=int((source < 0).sum()),
                        eligible=int((source >= 0).sum()),
                        direct_positive=int(y[ids[source >= 0], 0].sum()),
                    )
                    d.update({s: int((source == k).sum()) for k, s in enumerate(SLOTS)})
                    counts.append(d)
            rows = []
            for study, slot, a, b, different in scenarios:
                dest = midnight if slot.isnumeric() else transitions
                row = dict(**header, study=study, slot=slot)
                rows.append(
                    accuracy(
                        row, a[ids].astype("int64"), b[ids].astype("int64"), different[ids], y[ids]
                    )
                )
                dest.append(row)
            interval(rows, *groups(ids))
        print(pil, choice, flush=True)
    folder.mkdir(parents=True, exist_ok=False)
    write(folder / "cycles.csv", transitions)
    write(folder / "midnight.csv", midnight)
    write(folder / "coverage.csv", counts)
    print(len(transitions), len(midnight), len(counts))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    with threadpool_limits(limits=1):
        run(p.parse_args().out)
