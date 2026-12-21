"""Reconstruct backup choices and test losses using fixed-width inputs and calendar slices."""

from datetime import datetime, timedelta
from math import fsum, sqrt
from pathlib import Path
import argparse
import json
import sys
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))
from verify import checked, clock, fmt, lag_table, number, read_omni, h  # noqa: E402
from prepare import BENCH, design, digest, records, require, save  # noqa: E402

TOL = 1.0e-9


def read(p):
    return json.loads(p.read_bytes())


def scalar_mean(v):
    return fsum(v) / len(v)


def rebuild(y0, y1, t, v, base, early, previous):
    for year in range(y0, y1 + 1):
        stop = clock(datetime(year - 1, 12, 5))
        tr = np.arange(clock(datetime(year - 11, 1, 1)), stop - 26)
        x = lag_table(v, tr - base)
        target = v[tr - base + 24, 0]
        use = np.isfinite(target) & np.isfinite(x).all(1)
        ref = previous[str(year)]
        require(
            h(x[use]) == ref["x_sha256"]
            and h(target[use]) == ref["y_sha256"]
            and h(tr[use], "<i8") == ref["train_sha256"],
            "Fixed-width fit",
        )
        tree = HistGradientBoostingRegressor(**design()["tree"]).fit(x[use], target[use])
        ids = (t >= clock(datetime(year, 1, 1))) & (t < clock(datetime(year + 1, 1, 1)))
        native = tree.predict(lag_table(v, t[ids] - base))
        require(np.array_equal(early[ids], native), "Native tree outputs")


def audit(a, era, folder, choices, scores, totals):
    y0, y1 = BENCH[era]
    start = datetime(y0, 1, 1)
    stop = datetime(y1, 12, 31)
    t = np.arange(clock(start), clock(stop), 3)
    first, v = read_omni(era, folder)
    inputs = lag_table(v, t - first)
    path = (a.run / "decision" if era == "early" else a.ref) / (era + "-models.csv")
    registered = read(a.run / "decision/forecast-seal.json")
    require(digest(path) == registered["forecasts"][era], "Changed model rows")
    old = records(path)
    add = records(a.out / "early-native.csv") if era == "early" else old
    native = np.array([float(r["prediction" if era == "early" else "native"]) for r in add])
    if era == "early":
        rebuild(y0, y1, t, v, first, native, registered["training"])
    obs = v[t - first + 24, 0]
    p = v[t - first - 2, 0]
    errors = []
    for i, (r, w, x) in enumerate(zip(old, add, inputs, strict=True)):
        dt = start + timedelta(hours=i * 3)
        for b in (r, w):
            checked(b, issue_utc=fmt(dt), target_utc=fmt(dt + timedelta(days=1)))
        complete = bool(np.isfinite(x).all())
        require(complete == (r["strict"] != ""), "Coverage")
        if complete:
            require(native[i] == number(r["strict"]), "Direct forecast")
        y = float(obs[i])
        errors.append(
            dict(
                active=complete,
                N=(float(native[i]) - y) ** 2,
                R=(float(r["ridge"]) - y) ** 2,
                P=(float(p[i]) - y) ** 2,
            )
        )

    qdata = []
    for year in range(y0 + 1, y1 + 1):
        for season in (1, 2, 3, 4):
            ident = (era, str(year), str(season))
            dt = datetime(year, 3 * season - 2, 1)
            close = datetime(year, 3 * season + 1, 1) if season != 4 else datetime(year + 1, 1, 1)
            k = (dt - start).days * 8
            before = errors[k - 365 * 8 : k - 28 * 8]
            after = errors[k : (min(stop, close) - start).days * 8]
            require(len(before) == 2696 and len(after) > 0, "Bad interval")
            active = [r for r in before if r["active"]]
            missed = [r for r in before if not r["active"]]
            delta = scalar_mean([r["N"] - r["R"] for r in active])
            c = "T" if delta < -TOL else "R"
            risk = {
                k: scalar_mean([r[k] for r in missed]) if missed else 0.0 for k in ("R", "N", "P")
            }
            chosen = next(k for k in risk if risk[k] <= min(risk.values()) + TOL)
            for code in ("P", "N", "R", "V"):
                b = chosen if code == "V" else code
                loss = scalar_mean([r["N" if r["active"] else b] - r["R"] for r in before])
                s = "T" if loss < -TOL else "R"
                key = ident + (code,)
                checked(
                    choices[key],
                    common=c,
                    service=s,
                    backup=b,
                    overlap=len(active),
                    missed=len(missed),
                    common_mse_gap=delta,
                    service_mse_gap=loss,
                    first=fmt(dt),
                    last=fmt(min(stop, close) - timedelta(hours=3)),
                )
                ref = fsum(r["R"] for r in after)
                tree = fsum(r["N" if r["active"] else b] for r in after)
                x = ref if c == "R" else tree
                z = ref if s == "R" else tree
                w = scores[key]
                checked(
                    w, common=c, service=s, backup=b, n=len(after), delta_mse=(z - x) / len(after)
                )
                for value, name in zip(
                    (ref, tree, x, z), ("ridge", "tree", "common", "service"), strict=True
                ):
                    require(
                        abs(float(w[name + "_sse"]) / len(after) - value / len(after)) < 1.0e-8,
                        "Quarter MSE",
                    )
                qdata.append((year, code, len(after), x, z, tree, ref))

    def contrast(annual, ids):
        rows = [annual[j] for j in ids]
        n = sum(i[0] for i in rows)
        return sqrt(fsum(i[2] for i in rows) / n) - sqrt(fsum(i[1] for i in rows) / n)

    data = {}
    for code in ("P", "R", "N", "V"):
        years = []
        for yr in range(y0 + 1, y1 + 1):
            subset = [r[2:] for r in qdata if r[:2] == (yr, code)]
            require(len(subset) == 4, "Quarter count")
            years.append([fsum(vv) for vv in zip(*subset)])
        data[code] = years
        actual = [r for r in choices.values() if r["era"] == era and r["plan"] == code]
        tested = [r for r in scores.values() if r["era"] == era and r["plan"] == code]
        checked(
            totals[era, code],
            quarters=len(actual),
            disagreements=sum(r["common"] != r["service"] for r in actual),
            common_choices=sum(r["common"] == "T" for r in actual),
            service_choices=sum(r["service"] == "T" for r in actual),
            service_wins=sum(float(r["delta_mse"]) < -TOL for r in tested),
            common_wins=sum(float(r["delta_mse"]) > TOL for r in tested),
            **{"backup_" + k: sum(r["backup"] == k for r in actual) for k in ("R", "N", "P")},
        )
        count, c, s, tree_total, r = [fsum(c) for c in zip(*years)]
        checked(
            totals[(era, code)],
            n=int(count),
            common=sqrt(c / count),
            service=sqrt(s / count),
            tree=sqrt(tree_total / count),
            ridge=sqrt(r / count),
            gap=sqrt(s / count) - sqrt(c / count),
        )
    n = y1 - y0
    for block in (1, 2):
        rng = np.random.default_rng(314159)
        draws = {k: [] for k in data}
        if n >= 5:
            for starts in rng.integers(n, size=(10_000, (n + block - 1) // block)):
                seq = [(int(i) + j) % n for i in starts for j in range(block)][:n]
                for k in data:
                    draws[k].append(contrast(data[k], seq))
        for code, gaps in draws.items():
            for target, vec in [("gap", gaps), ("change", np.subtract(gaps, draws["P"]))]:
                lo, hi = np.percentile(vec, [2.5, 97.5]) if n >= 5 else (None, None)
                checked(
                    totals[era, code],
                    **{target + str(block) + "_lo": lo, target + str(block) + "_hi": hi},
                )
    return len(t)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    for name in ("run", "out", "inputs", "expected"):
        ap.add_argument("--" + name, required=name in ("run", "out"), type=Path)
    a = ap.parse_args()
    inputs = a.inputs or a.run / "inputs"
    a.ref = (a.expected or inputs / "expected") / "dst-history"
    check = read(a.out / "checks.json")
    require(
        check["plan"]
        == digest(ROOT / "design.md")
        == "0e52966e6f573ef01332b9bce08999bae3337573f0a0f85e45562dc779f85176",
        "Design",
    )
    for n, val in check["files"].items():
        require(digest(a.out / n) == val, "Changed " + n)
    require(check["sealed"] == digest(a.out / "sealed.json"), "Sealed decisions")
    require(
        read(a.out / "sealed.json")["forecasts"] == digest(a.out / "forecasts.json")
        and read(a.out / "forecasts.json")["paper"] == digest(a.run / "paper-verification.json"),
        "Receipts",
    )

    def index(name, columns, n):
        allrows = records(a.out / name)
        result = {tuple(r[k] for k in columns): r for r in allrows}
        require(len(result) == len(allrows) == n, "Row keys")
        return result

    keys = ("era", "year", "quarter", "plan")
    choices = index("choices.csv", keys, 368)
    scores = index("quarterly.csv", keys, 368)
    totals = index("summary.csv", ("era", "plan"), 12)
    folders = (inputs / "decision", inputs / "early", a.run / "calendar/dst-grid/source/omni")
    result = {}
    with threadpool_limits(limits=1):
        for era, folder in zip(BENCH, folders, strict=True):
            result[era] = audit(a, era, folder, choices, scores, totals)
    save(
        a.out / "audit.json",
        dict(
            status="passed",
            summary_rows=len(totals),
            choices=len(choices),
            quarter_scores=len(scores),
            issues_with_validation=result,
            refit_years=10,
            interval_resamples=10_000,
            reference=digest(a.out / "checks.json"),
        ),
    )
    print("Matched forecast reconstruction, decisions, quarterly scores and intervals.")


if __name__ == "__main__":
    main()
