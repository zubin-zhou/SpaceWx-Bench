"""How sensitive is the elementary H certificate? Run after the historical timing audit."""

from argparse import ArgumentParser
from datetime import date, timedelta
from pathlib import Path
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from matched import JOINT, source, SCALE, N, need, offers, dsd, digest, write, save
from panels import radio_events, IDS
from verifiers import readings

NAMES = ["original_" + s for s in IDS[:10]] + ["separate_" + s for s in IDS[:10]] + ["joint_H"]
T = 1006


def features(d):
    """Doubled integer margins. Preserve zeros at both ends of the calendar."""
    h = d[..., :3].sum(axis=-1, keepdims=True)
    return np.concatenate((-2 * d, 2 * np.maximum(d, 0) + d, -h - 2 * np.maximum(h, 0)), axis=-1)


def scale(x):
    return f"{float(x):.10f}"


def verified(archive, out):
    truth = dsd(archive)
    alt, log = readings(archive, truth)
    write(out / "verifiers.csv", log)
    need(
        digest(out / "verifiers.csv")
        == "00f5f1bf5707d970071f19393e565cde10678e1c48d896c646cbc4f6e1b5b806",
        "Field version",
    )
    menu = offers(archive)["radio"]

    def effects(verification):
        events = radio_events(menu, verification, 3542)
        need(
            all(
                len(e.states) <= 2 and not any(e.states[max(e.states, key=len)][:10])
                for e in events
            ),
            "Not a zero difference fallback",
        )
        return np.array([e.states[()][:10] for e in events], dtype=np.int64)

    d = effects(truth)
    days = [date.fromisoformat(r[0]) for r in menu]
    need(len(days) == T and d.shape == (T, 10), "Panel shape")
    variants = sorted(t for t, r in alt.items() if len(set(r.values())) > 1)
    need(
        len(variants) == 13 and max(len(set(r.values())) for r in alt.values()) == 2, "Edition menu"
    )
    changes = {t: next(q for q in alt[t].values() if q != truth[t][1]) for t in variants}
    modified = effects({t: (w, changes.get(t, y)) for t, (w, y) in truth.items()})
    impacted = np.any(modified != d, axis=1)
    gap = modified[impacted] - d[impacted]
    # One bit per target across all its decision days and all models.
    shift = np.zeros_like(gap)
    for i, day in enumerate(np.asarray(days)[impacted]):
        for j, label in enumerate(IDS[:10]):
            target = day + timedelta(days=(int(label[-2:]) + 3) // 24)
            if target in changes:
                shift[i, j] = 1 << variants.index(target)
            else:
                need(not gap[i, j], "Unexpected dependence")
    fixed = features(d[~impacted]).sum(axis=0)
    all_sums = []
    for start in range(0, 8192, 128):
        flags = np.arange(start, start + 128)[:, None, None]
        matrix = d[impacted] + ((flags & shift) > 0) * gap
        all_sums.append(fixed + features(matrix).sum(axis=1))
    full = np.vstack(all_sums)
    need(
        np.array_equal(full[0], features(d).sum(axis=0))
        and np.array_equal(full[-1], features(modified).sum(axis=0)),
        "Edge assignments",
    )
    return d, days, full, variants


def blocks(values, days, width, calendar=False):
    # The new sensitivity design fixes all three December days. The parent
    # policy analysis used two distinct 28-day blocks at that boundary.
    tags = [
        (d.year, (d.timetuple().tm_yday - 1) // width if calendar or d.year > 2023 else -1)
        for d in days
    ]
    levels = sorted(set(tags))
    partial = np.zeros((len(levels), len(NAMES)), dtype=np.int64)
    np.add.at(partial, [levels.index(k) for k in tags], values)
    sizes = np.array([tags.count(k) for k in levels], dtype=np.int64)
    need(int(np.abs(partial).max()) * len(levels) < 2**63, "Unsafe integer product")
    rng = np.random.default_rng(151201)
    freq = [sum(k[0] == y for k in levels) for y in sorted({d.year for d in days})]
    matrix = np.column_stack([rng.multinomial(n, [1 / n] * n, size=10000) for n in freq])
    if calendar:
        need(freq[0] == 2 and list(sizes[:2]) == [2, 1], "Prior calendar stub")
    else:
        need((matrix[:, 0] == 1).all() and sizes[0] == 3, "2023 stub")
    draws = ((matrix @ partial) / (matrix @ sizes)[:, None]) * (T / (2 * N * SCALE))
    estimate = values.sum(axis=0) / (2 * N * SCALE)
    deleted = (values.sum(axis=0) - partial) / (T - sizes[:, None]) * (T / (2 * N * SCALE))
    sd = draws.std(axis=0, ddof=1)
    need(min(sd) > 1e-12, "No variation")
    critical = np.sort((np.abs(draws - estimate) / sd).max(axis=1))[9500]
    summary = dict(
        width=width,
        units=len(levels),
        draws=len(draws),
        positive_draws=int((draws.min(axis=1) > 0).sum()),
        positive_deletions=int((deleted.min(axis=1) > 0).sum()),
    )
    tab = []
    omit = []
    for i, (y, k) in enumerate(levels):
        row = dict(width=width, year=y, block=k, n=int(sizes[i]))
        row.update({name: scale(x) for name, x in zip(NAMES, deleted[i])})
        omit.append(row)
    for i, name in enumerate(NAMES):
        x = estimate[i]
        error = sd[i] * critical
        tab.append(
            dict(
                width=width,
                margin=name,
                estimate=scale(x),
                sd=scale(sd[i]),
                critical=scale(critical),
                low=scale(x - error),
                high=scale(x + error),
                omit_low=scale(min(deleted[:, i])),
                omit_high=scale(max(deleted[:, i])),
                n_nonpositive=int((draws[:, i] <= 0).sum()),
            )
        )
    return summary, tab, omit


def run(path, out):
    need(
        digest(HERE / "SENSITIVITY.md")
        == "3b36be3ff6065a2cc9b5f3c74db167dab5ec3f2b846c125aab9262686d5fe78b"
        and digest(JOINT / "verifiers.py")
        == "31737979de818eae5ea072d4a8328cb065336008cb85db5848dfa76da94467ef",
        "Sensitivity provenance",
    )
    out.mkdir(parents=True)
    d, dates, full, variants = verified(source(path), out)
    denom = 2 * N * SCALE
    report = dict(
        editions=len(full),
        positive_editions=int((full.min(axis=1) > 0).sum()),
        target_dates=list(map(str, variants)),
        sensitivity=[],
    )
    write(
        out / "editions.csv",
        [
            dict(
                margin=tag,
                original=scale(full[0, i] / denom),
                minimum=scale(full[:, i].min() / denom),
                maximum=scale(full[:, i].max() / denom),
                minimum_mask=int(np.argmin(full[:, i])),
                maximum_mask=int(np.argmax(full[:, i])),
            )
            for i, tag in enumerate(NAMES)
        ],
    )
    bands, deleted = [], []
    for w in (28, 56):
        info, table, drop = blocks(features(d), dates, w)
        bands.extend(table)
        deleted.extend(drop)
        report["sensitivity"].append(info)
    # Keep an extra, separately labeled calendar alignment check.
    secondary, earlier, omitted = blocks(features(d), dates, 28, calendar=True)
    report["earlier_calendar"] = secondary
    write(out / "calendar28.csv", earlier)
    write(out / "calendar28_omit.csv", omitted)
    write(out / "bands.csv", bands)
    write(out / "deletions.csv", deleted)
    save(out / "summary.json", report)
    print(report)


if __name__ == "__main__":
    ap = ArgumentParser(description=__doc__)
    ap.add_argument("inputs", type=Path)
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    run(args.inputs, args.output)
