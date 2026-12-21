"""Verify all emitted continuity scores from directly evaluated predictions by block."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
import json
from pathlib import Path
import numpy as np
from threadpoolctl import threadpool_limits

from check_raw import read, load, check, indexed, need, STATS

CONTROLS = ("immediate", "replace", "half", "shrink")
METHODS = (*CONTROLS, "learn_old", "learn_mean", "both")
CONTRASTS = (
    ("both", "immediate"),
    ("both", "learn_mean"),
    ("both", "replace"),
    ("both", "shrink"),
    ("both", "half"),
    ("both", "learn_old"),
    ("shrink", "immediate"),
    ("half", "immediate"),
    ("replace", "immediate"),
    ("half", "shrink"),
    ("learn_old", "immediate"),
    ("learn_mean", "immediate"),
    ("learn_old", "learn_mean"),
)


def verify_leads(a, spans):
    h = read(a.basis / "horizons.csv")
    roster = indexed(read(a.results / "annual_leads.csv"), "period", "task", "lead", "model")
    for p, years in spans.items():
        grouped = defaultdict(Counter)
        for r in h:
            if int(r["year"]) not in years:
                continue
            key = (p, r["task"], r["lead"], r["model"])
            for col in ("scheduled", "direct", "sq", "absolute", "positives", "predicted"):
                if r[col]:
                    grouped[key][col] += float(r[col])
        for key, z in grouped.items():
            row = roster.pop(key)
            n = int(z["direct"])
            check(row, n=n, scheduled=int(z["scheduled"]))
            if key[1] == "entry" and n:
                check(
                    row,
                    brier=z["sq"] / n,
                    positive=int(z["positives"]),
                    mean_probability=z["predicted"] / n,
                )
            elif n:
                check(row, rmse=(z["sq"] / n) ** 0.5, mae=z["absolute"] / n)
            else:
                need(
                    not any(
                        row[k] for k in ("brier", "rmse", "mae", "positive", "mean_probability")
                    ),
                    "No lead support",
                )
            STATS["lead_tables"] += 1
    need(not roster, "Unused leads")


def counts(basis):
    info = Counter()
    for row in read(basis / "blocks.csv"):
        key = (int(row["year"]), row["task"], row["fallback"])
        for k in ("n", "failed", "use48", "use72"):
            info[(key, k)] += int(row[k])
    return info


def temporal(sizes):
    rng = np.random.default_rng(141219)
    block = np.concatenate([rng.multinomial(n, [1 / n] * n, size=10000) for n in sizes], axis=1)
    if len(sizes) < 2:
        return block, None
    y = len(sizes)
    return block, rng.multinomial(y, [1 / y] * y, size=10000)


def deltas(r, low, high, z):
    if z is None:
        need(not r[low] and not r[high], "Insufficient changes")
    else:
        z = np.sort(z)
        # Linear percentile interpolation at 2.5% and 97.5% for exactly 10,000 replicates.
        check(r, **{low: 0.025 * z[249] + 0.975 * z[250], high: 0.975 * z[9749] + 0.025 * z[9750]})
        STATS["intervals"] += 1


def validate(a):
    last = load(a.basis / "summary.json")["last"]
    spans = {str(y): [y] for y in range(1975, last + 1)}
    spans.update(
        {
            "added": list(range(1985, 1997)) + list(range(2010, 2023)),
            "1985-96": range(1985, 1997),
            "2010-22": range(2010, 2023),
            "1980-84": range(1980, 1985),
            "1997-2009": range(1997, 2010),
            "2023-25": range(2023, 2026),
            "1980-2025": range(1980, 2026),
            "1975-2025": range(1975, 2026),
        }
    )
    verify_leads(a, spans)
    count = counts(a.basis)
    direct = {
        (v["year"], v["task"], v["fallback"]): v["columns"] for v in load(a.raw / "direct.json")
    }
    pairs = indexed(read(a.results / "contrasts.csv"), "period", "task", "fallback", "a", "b")
    methods = indexed(read(a.results / "services.csv"), "period", "task", "fallback", "method")
    for period, years in spans.items():
        names = CONTROLS if years[0] < 1980 else METHODS
        cache = {}
        for t, b in sorted({(c, d) for y, c, d in direct}):
            chunks = [direct[y, t, b] for y in years]
            sizes = tuple(len(f["n"]) for f in chunks)
            if sizes not in cache:
                cache[sizes] = temporal(sizes)
            draws, year_draws = cache[sizes]
            blocks = np.array([[v for f in chunks for v in f[k]] for k in ("n", *names)])
            annual = np.array([[sum(f[k]) for f in chunks] for k in ("n", *names)])
            agg = lambda arr: arr[1:] / arr[0] if t == "entry" else np.sqrt(arr[1:] / arr[0])
            overall = agg(annual.sum(1))
            block_score = agg(blocks @ draws.T)
            if year_draws is not None:
                year_score = agg(annual @ year_draws.T)
                deletion = agg(annual.sum(1)[:, None] - annual)
            meta = {
                key: sum(count[(y, t, b), key] for y in years)
                for key in ("n", "failed", "use48", "use72")
            }
            meta.update(blocks=sum(sizes), years=len(years))
            for j, m in enumerate(names):
                check(
                    methods.pop((period, t, b, m)),
                    **meta,
                    metric="brier" if t == "entry" else "rmse",
                    score=overall[j],
                )
                STATS["services"] += 1
            for u, v in CONTRASTS:
                if u not in names or v not in names:
                    continue
                i, j = names.index(u), names.index(v)
                r = pairs.pop((period, t, b, u, v))
                active = lambda x: np.count_nonzero(
                    abs(x[1 + i] - x[1 + j]) > 1e-13 * (1 + abs(x[1 + j]))
                )
                nb, ny = active(blocks), active(annual)
                check(r, **meta, delta=overall[i] - overall[j], active_blocks=nb, active_years=ny)
                deltas(r, "low", "high", block_score[i] - block_score[j] if nb >= 2 else None)
                deltas(
                    r, "year_low", "year_high", year_score[i] - year_score[j] if ny >= 2 else None
                )
                if year_draws is not None:
                    d = deletion[i] - deletion[j]
                    check(r, delete_min=d.min(), delete_max=d.max())
                else:
                    need(not r["delete_min"] and not r["delete_max"], "Single-year deletion")
                STATS["paired"] += 1
    need(not pairs and not methods, "Unused policies")


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    for key in ("basis", "raw", "results", "out"):
        p.add_argument(key, type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        validate(a)
    report = dict(
        status="passed",
        raw=load(a.raw / "check.json"),
        outcomes=dict(STATS),
        files={f.name: sha256(f.read_bytes()).hexdigest() for f in sorted(a.results.glob("*.csv"))},
    )
    with a.out.open("x", encoding="utf8", newline="\n") as f:
        f.write(json.dumps(report, indent=2) + "\n")
    print(report)
