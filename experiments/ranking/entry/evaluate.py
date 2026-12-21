"""Evaluate sealed warning streams at three decision times on exactly the same events.

All code after the call to prep() uses already fixed warning sequences.
No Dst numbers or entry times are exported.
"""

import argparse
from datetime import timedelta
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from issue import prep
from streams import ERAS, LEADS, SHARED, NETS, need, save, table, digest, scheme, entries

ISSUED = "3f470b6f88ae9c930745c0e363df56afae03a88547acc7014f1de2c715a79d5b"
CUTOFFS = "294f376236f0de49dbd478728a7d27e09b437ae92b17092d1e5809df89d5272a"
METRICS = ("recall", "recall_6h", "test_fpr", "false_per_100_days", "brier")
BASE_PAIRS = (
    [(name, base) for a, base in SHARED.items() for name in (a, "fixed_" + a)]
    + [(name, "native") for name in ("inclusive", "linear", *NETS)]
    + [("conv72", "conv24"), ("patch72", "patch24")]
)


def match(start, k, events, sent):
    """Index of the single entry in each window, and best actual lead by entry."""
    idx = np.searchsorted(events, start)
    positive = idx < np.searchsorted(events, start + 24)
    idx[~positive] = -1
    matched = positive & sent
    event = idx[matched]
    lead = events[event] - start[matched] + k - 24
    need(np.all((lead >= k - 24) & (lead < k)), "Window error")
    best = np.full(len(events), -1, dtype=np.int64)
    np.maximum.at(best, event, lead)
    full = np.bincount(idx[positive], minlength=len(events)) == 8
    return positive, best, full


def fraction(hits, total):
    return float(hits / total) if total else None


def brief(positive, p, sent, best, full, windows, events):
    fired = sent & windows
    total = int(windows.sum())
    n = int(events.sum())
    valid = total - int(positive[windows].sum())
    false = int((fired & ~positive).sum())
    good = int(fired.sum()) - false
    detected = best[events & (best >= 0)]
    timely = int((detected >= 6).sum())
    whole = int((events & full).sum())
    all_hits = int((events & full & (best >= 0)).sum())
    all_six = int((events & full & (best >= 6)).sum())
    return dict(
        windows=total,
        negative_windows=valid,
        positive_windows=total - valid,
        brier=float(np.mean((p[windows] - positive[windows]) ** 2)),
        sent=int(fired.sum()),
        positive_messages=good,
        false_alarms=false,
        test_fpr=fraction(false, valid),
        false_per_100_days=fraction(false * 800, total),
        events=n,
        full_opportunity=whole,
        full_hits=all_hits,
        full_hits_6h=all_six,
        hits=len(detected),
        misses=n - len(detected),
        hits_0h=int((detected == 0).sum()),
        hits_6h=timely,
        hits_12h=int((detected >= 12).sum()),
        hits_24h=int((detected >= 24).sum()),
        hits_48h=int((detected >= 48).sum()),
        recall=fraction(len(detected), n),
        recall_6h=fraction(timely, n),
        first_min=int(detected.min()) if len(detected) else None,
        first_median=float(np.median(detected)) if len(detected) else None,
        first_max=int(detected.max()) if len(detected) else None,
    )


def buckets(origin, t):
    days = t // 24
    index = {i: origin + timedelta(days=int(i)) for i in np.unique(days)}
    years = np.array([index[i].year for i in days])
    within = {i: (dt - dt.replace(month=1, day=1)).days for i, dt in index.items()}
    return years, np.array([within[i] for i in days])


def design(years, days, length, all_years):
    if length == 0:
        pos = years - all_years[0]
        return pos, len(all_years), None
    rng = np.random.default_rng(141225)
    pieces = []
    pos = np.zeros(len(years), dtype=int)
    n = 0
    for y in all_years:
        mask = years == y
        # Calendar days, including empty windows at the end of a panel.
        d = 366 if y % 4 == 0 and (y % 100 != 0 or y % 400 == 0) else 365
        size = (d + length - 1) // length
        pos[mask] = n + days[mask] // length
        n += size
        pieces.append(rng.multinomial(size, [1 / size] * size, size=10000))
    return pos, n, np.concatenate(pieces, axis=1).astype(float)


def uncertainty(diff, denom, blocks):
    """Every column is one paired contrast, with a shared support vector per metric."""
    totals = diff.sum(axis=0)
    count = denom.sum()
    need(count > 0, "Empty population")
    out = [
        dict(delta=float(x / count), changed=int(np.count_nonzero(diff[:, j])))
        for j, x in enumerate(totals)
    ]
    for width, (index, n, draws) in blocks.items():
        nums = np.zeros((n, diff.shape[1]))
        np.add.at(nums, index, diff)
        units = np.bincount(index, weights=denom, minlength=n)
        if not width:
            good = count > units
            jack = (totals - nums[good]) / (count - units[good, None])
            for j, row in enumerate(out):
                row.update(
                    delete_min=float(jack[:, j].min()) if len(jack) else None,
                    delete_max=float(jack[:, j].max()) if len(jack) else None,
                )
            continue
        active = np.zeros_like(nums, dtype=bool)
        np.logical_or.at(active, index, diff != 0)
        den = draws @ units
        take = den > 0
        z = (draws[take] @ nums) / den[take, None]
        m = active.sum(axis=0)
        limits = np.percentile(z, [2.5, 97.5], axis=0) if len(z) >= 9500 else None
        for j, row in enumerate(out):
            eligible = limits is not None and m[j] >= 2
            row.update(
                {
                    f"blocks_{width}": int(m[j]),
                    f"usable_{width}": len(z),
                    f"low_{width}": float(limits[0, j]) if eligible else None,
                    f"high_{width}": float(limits[1, j]) if eligible else None,
                }
            )
    return out


def score(decisions, cache, out):
    summaries, annual, leads, pairs = [], [], [], []
    for era in ERAS:
        origin, s, _, test = scheme(era)
        start = s[test]
        events = entries(cache, era)
        events = events[(events >= start[0]) & (events < start[-1] + 24)]
        wy, wd = buckets(origin, start)
        ey, ed = buckets(origin, events)
        years = [int(y) for y in np.unique(wy)]
        layouts = {}
        for mode, yr, day in (("event", ey, ed), ("window", wy, wd)):
            layouts[mode] = {u: design(yr, day, u, years) for u in (0, 27, 28)}
        for k in LEADS:
            panel = {}
            services = []
            for (group, h, name), (p, raw, suppressed) in decisions.items():
                if (group, h) != (era, k):
                    continue
                services.append(name)
                for cooldown, fired in ((0, raw), (24, suppressed)):
                    positive, best, full = match(start, k, events, fired)
                    need((best >= 0).sum() <= (positive & fired).sum(), "Event accounting")
                    if cooldown:
                        need((best >= 0).sum() == (positive & fired).sum(), "Repeated alert")
                    item = dict(era=era, end_h=k, service=name, cooldown_h=cooldown)
                    allscore = brief(positive, p, fired, best, full, wy > 0, ey > 0)
                    summaries.append(item | allscore)
                    freq = np.bincount(best[best >= 0] - (k - 24), minlength=24)
                    need(len(freq) == 24, "Lead range")
                    leads.append(
                        item
                        | dict(
                            start_h=k - 24, **{f"offset_{j:02d}": int(freq[j]) for j in range(24)}
                        )
                    )
                    for year in years:
                        annual.append(
                            item
                            | dict(year=year)
                            | brief(positive, p, fired, best, full, wy == year, ey == year)
                        )
                    false = (fired & ~positive).astype(float)
                    panel[name, cooldown] = (
                        allscore,
                        {
                            "recall": (best >= 0).astype(float),
                            "recall_6h": (best >= 6).astype(float),
                            "test_fpr": false,
                            "false_per_100_days": 800 * false,
                            "brier": (p - positive) ** 2,
                        },
                    )
            comparisons = [((a, c), (b, c)) for a, b in BASE_PAIRS for c in (0, 24)]
            comparisons += [((k, 24), (k, 0)) for k in services]
            for metric in METRICS:
                is_event = metric.startswith("recall")
                unit = (
                    np.ones(len(events))
                    if is_event
                    else (~positive).astype(float)
                    if metric == "test_fpr"
                    else np.ones(len(start))
                )
                diffs = np.column_stack(
                    [panel[a][1][metric] - panel[b][1][metric] for a, b in comparisons]
                )
                results = uncertainty(diffs, unit, layouts["event" if is_event else "window"])
                for (a, b), d in zip(comparisons, results):
                    left, right = panel[a][0][metric], panel[b][0][metric]
                    need(abs(left - right - d["delta"]) < 1e-12, "Mismatch of point contrast")
                    pairs.append(
                        dict(
                            era=era,
                            end_h=k,
                            a=a[0],
                            b=b[0],
                            a_cooldown=a[1],
                            b_cooldown=b[1],
                            metric=metric,
                            n=int(unit.sum()),
                            a_score=left,
                            b_score=right,
                            **d,
                        )
                    )
    result = {"services": summaries, "years": annual, "leads": leads, "contrasts": pairs}
    for name, rows in result.items():
        table(
            out / (name + ".csv"),
            [
                {k: format(v, ".12g") if isinstance(v, float) else v for k, v in row.items()}
                for row in rows
            ],
        )
    return {name: len(rows) for name, rows in result.items()}


def run(a):
    thresholds = a.reference / "outputs/entry/thresholds.csv" if a.reuse else None
    if thresholds:
        need(digest(thresholds) == CUTOFFS, "Changed thresholds")
    f = a.reference / "forecasts"
    decisions = prep(f / "rolling", f / "neural", a.cache, a.out, thresholds)
    need(digest(a.out / "issued.json") == ISSUED, "Forecast or warning decisions changed")
    counts = score(decisions, a.cache, a.out)
    counts["thresholds"] = len(decisions)
    need(
        counts == dict(services=378, years=2898, leads=378, contrasts=2565, thresholds=189),
        "Incomplete results",
    )
    hashes = {k: digest(a.out / (k + ".csv")) for k in counts}
    if a.check:
        for k, v in hashes.items():
            need(digest(a.reference / "outputs/entry" / (k + ".csv")) == v, "Different table " + k)
    save(a.out / "evaluation.json", dict(decisions=ISSUED, counts=counts, sha256=hashes))
    print(counts, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache", type=Path, required=True)
    p.add_argument("--reference", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--check", action="store_true")
    p.add_argument("--reuse", action="store_true", help="Replay stored thresholds")
    run(p.parse_args())
