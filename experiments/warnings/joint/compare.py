"""Scoring for the separate, past-feedback experiment. Never drives any forecasts."""

from datetime import date
from math import sqrt

from archive import HOURS, SCALE, N, dates, decimal, dsd, need, read, write
from decisions import POLICIES, check_lock
from menus import actions, reports, sealed

PAIRS = (
    *(("D", k) for k in ("C", "A", "x", "f", "half", "trend", "G_plus")),
    *(("C", k) for k in ("half", "A", "B", "G_plus")),
    ("B", "Bm"),
    ("Bm", "Am"),
    ("Am", "A"),
    ("A", "half"),
)
MODELS = ("x", "f", "half", "trend", "G_plus", *POLICIES)
CONTRASTS = [(h, a, b) for h in HOURS for a, b in PAIRS]
YEARS = ("all", "2024", "2025", "2026")


def tag(h, a, b):
    return str(h) + "_" + a + "-" + b


def load(source, folder):
    check_lock(folder)
    views = actions(reports(source))
    forecasts = sealed(source, views)
    index = {}
    for r in read(folder / "decisions.csv"):
        t, h = date.fromisoformat(r["target"]), int(r["lead"])
        key = t, h
        a = views[key]
        need(
            key not in index
            and r["decision"] == a.clock
            and a.current == r["current"]
            and bool(a.current) == bool(int(r["pair"]))
            and int(r["state"]) == a.state,
            key,
        )
        need(
            (int(r["x"]), int(r["f"]), int(r["trend2"])) == (a.x, a.f, 2 * a.x + a.change),
            "Decision origins",
        )
        row = forecasts[key]
        for policy in POLICIES:
            q = int(r[policy + "_quarters"])
            v = int(r[policy + "_value4"])
            need(q in range(5) and v == 4 * a.x + q * (a.f - a.x), "Quarter grid")
            row[policy] = v * (SCALE // 4)
        if not a.current:
            need(len(set(row.values())) == 1, "Fallback mismatch")
        index[key] = r
    need(set(index) == set(forecasts) and len(index) == 3 * N, "Incomplete predictions")
    return forecasts, index


def grade(source, folder, out):
    forecasts, index = load(source, folder)
    truth = dsd(source)
    keys = list(dates())
    losses = {
        k: {m: abs(truth[k[0]][1] * SCALE - f[m]) for m in MODELS} for k, f in forecasts.items()
    }
    totals, weights, diffs = [], [], []
    for h in HOURS:
        for year in YEARS:
            mask = [(t, h) for t in keys if year == "all" or str(t.year) == year]
            paired = [k for k in mask if index[k]["current"]]
            for m in MODELS:
                ls = [losses[k][m] for k in mask]
                totals.append(
                    dict(
                        lead=h,
                        period=year,
                        model=m,
                        n=len(mask),
                        issued=len(paired),
                        mae=decimal(sum(ls), SCALE * len(ls)),
                        mae_issued=decimal(sum(losses[k][m] for k in paired), SCALE * len(paired)),
                        rmse=f"{sqrt(sum(z * z for z in ls) / len(ls)) / SCALE:.10f}",
                    )
                )
            for a, b in PAIRS:
                gap = [losses[k][a] - losses[k][b] for k in mask]
                moved = [k for k in mask if forecasts[k][a] != forecasts[k][b]]
                diffs.append(
                    dict(
                        lead=h,
                        period=year,
                        contrast=tag(h, a, b),
                        n=len(mask),
                        issued=len(paired),
                        different=len(moved),
                        wins=sum(z < 0 for z in gap),
                        ties=gap.count(0),
                        losses=sum(z > 0 for z in gap),
                        change=decimal(sum(gap), SCALE * len(mask)),
                        issued_change=decimal(sum(gap), SCALE * len(paired)),
                    )
                )
            for policy in POLICIES:
                for state in ("all", "1", "-1", "0"):
                    pool = [index[k] for k in paired if state in ("all", index[k]["state"])]
                    freq = [sum(int(r[policy + "_quarters"]) == i for r in pool) for i in range(5)]
                    weights.append(
                        dict(
                            lead=h,
                            period=year,
                            policy=policy,
                            state=state,
                            pairs=len(pool),
                            conditional=sum(int(r["conditional"]) for r in pool)
                            if policy == "D"
                            else "",
                            **{f"q{i}": n for i, n in enumerate(freq)},
                        )
                    )
    write(out / "performance.csv", totals)
    write(out / "policies.csv", diffs)
    write(out / "weights.csv", weights)
    panel = [
        dict(
            target=str(t),
            **{tag(h, a, b): losses[t, h][a] - losses[t, h][b] for h, a, b in CONTRASTS},
        )
        for t in keys
    ]
    need(len(panel[0]) == 46, "Family")
    write(out / "daily_gaps.csv", panel)
    return forecasts, truth, panel


def bands(panel, out, family=CONTRASTS, file="bands.csv"):
    """Block bootstrap on the realized paths. One joint family per clock and width."""
    import numpy as np

    ids = [tag(*item) for item in family]
    results = []
    for align in ("target", "decision"):
        for width in (28, 56):

            def cluster(t, h):
                z = t if align == "target" else t.fromordinal(t.toordinal() - (h + 3) // 24)
                return (z.year, (z - date(z.year, 1, 1)).days // width)

            labels = sorted({cluster(t, h) for t in dates() for h in HOURS})
            serial = {v: i for i, v in enumerate(labels)}
            count = np.zeros((len(labels), len(ids)), dtype=np.int64)
            sums = np.zeros_like(count)
            for t, row in zip(dates(), panel, strict=True):
                need(str(t) == row["target"], "Order")
                for j, (h, _, _) in enumerate(family):
                    k = serial[cluster(t, h)]
                    count[k, j] += 1
                    sums[k, j] += row[ids[j]]
            need((count.sum(axis=0) == N).all(), "Missing keys")
            # Keep the 2023 stub fixed. All columns see the same block multiplicities.
            rng = np.random.default_rng(151201)
            freq = [sum(y == year for y, _ in labels) for year in sorted({r[0] for r in labels})]
            draws = np.column_stack([rng.multinomial(n, [1 / n] * n, size=10000) for n in freq])
            denom = draws @ count
            need(
                denom.min() > 0 and int(np.abs(sums).max()) * len(labels) < 2**63, "Bootstrap units"
            )
            reps = (draws @ sums) / denom / SCALE
            est = sums.sum(0) / N / SCALE
            deleted = (sums.sum(0) - sums) / (N - count) / SCALE
            sd = reps.std(axis=0, ddof=1)
            vary = sd > 1e-12
            z = np.abs(reps[:, vary] - est[vary]) / sd[vary]
            critical = np.quantile(z.max(1), 0.95) if vary.any() else 0
            for j, col in enumerate(ids):
                live = np.flatnonzero(count[:, j])
                row = dict(
                    clock=align,
                    width=width,
                    contrast=col,
                    n=N,
                    family=len(ids),
                    blocks=len(live),
                    varying=int(vary.sum()),
                    draws=len(reps),
                )

                def fmt(v):
                    return f"{v:.9f}"

                row.update(
                    estimate=fmt(est[j]),
                    sd=fmt(sd[j]),
                    critical=fmt(critical),
                    low=fmt(est[j] - critical * sd[j]) if vary[j] else "",
                    high=fmt(est[j] + critical * sd[j]) if vary[j] else "",
                    delete_min=fmt(deleted[live, j].min()),
                    delete_max=fmt(deleted[live, j].max()),
                )
                results.append(row)
    write(out / file, results)
    return len(results)
