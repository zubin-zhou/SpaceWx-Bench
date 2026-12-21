"""Re-evaluate quarterly Dst choices with persistence, Ridge, native and selected backups."""

import argparse
from dataclasses import dataclass
import json
import math
from pathlib import Path
import sys
import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from prepare import (  # noqa: E402
    BENCH,
    archive,
    design,
    digest,
    features,
    hash_array,
    hour,
    manifest,
    periods,
    predictions,
    quarterly,
    records,
    require,
    save,
    stamp,
    table,
)
from choose import EPS, panel_inputs  # noqa: E402

PLAN = "0e52966e6f573ef01332b9bce08999bae3337573f0a0f85e45562dc779f85176"
BACKUPS = ("R", "N", "P")
PLANS = ("P", "R", "N", "V")
OLD = "decision"


def read(p):
    return json.loads(p.read_bytes())


def prior(a):
    """Check reference bindings before using aggregate comparisons or model rows."""
    require(digest(HERE / "design.md") == PLAN, "Changed study design")
    manifest()
    p = read(a.run / "paper-verification.json")
    require(p["status"] == "passed" and p["tables"] == 75, "Complete the paper replay first")
    for k in ("verification.json", "paper-comparison.json"):
        require(digest(a.run / k) == p["proofs"][k], "Run receipt " + k)
    baseline = read(a.run / "verification.json")
    for k in ("verification.json", "forecast-seal.json", "choice-seal.json"):
        require(digest(a.out / k) == baseline["proofs"][OLD + "/" + k], "Original seal " + k)
    files = read(a.run / "paper-comparison.json")["files"]
    for name in ("early-models", "choices", "summary"):
        k = OLD + "/" + name + ".csv"
        require(digest(a.run / k) == files[k]["sha256"], "Changed input " + k)
    return digest(a.run / "paper-verification.json")


def early_tree(a):
    """Reconstruct the complete-history fits, now retaining predictions at incomplete issues."""
    first, v = archive("early", a)
    seal = read(a.out / "forecast-seal.json")["training"]
    rows = predictions("early", a)
    t = periods("early")
    native = np.full(len(t), np.nan)
    for year in range(1975, 1985):
        meta = seal[str(year)]
        cutoff = hour(year - 1, 12, 5)
        k = np.arange(hour(year - 11), cutoff - 26)
        fit = v[: cutoff - first]
        x = features(first, fit, k)
        y = fit[k - first + 24, 0]
        keep = np.isfinite(x).all(1) & np.isfinite(y)
        x, y, k = x[keep], y[keep], k[keep]
        require(
            len(y) == meta["fit_n"]
            and k[-1] + 26 < cutoff
            and stamp(k[-1] + 26) == meta["last_ready_utc"]
            and stamp(cutoff) == meta["cutoff_utc"]
            and hash_array(k, "<i8") == meta["train_sha256"]
            and hash_array(x) == meta["x_sha256"]
            and hash_array(y) == meta["y_sha256"],
            "Training drift " + str(year),
        )
        tree = HistGradientBoostingRegressor(**design()["tree"]).fit(x, y)
        test = (t >= hour(year)) & (t < hour(year + 1))
        tx = features(first, v, t[test])
        require(
            hash_array(tx) == meta["test_x_sha256"] and len(tx) == meta["scheduled"],
            "Test input drift",
        )
        require(
            np.array_equal(
                np.isnan(tx).sum(1), [int(rows[i]["missing_cells"]) for i in np.flatnonzero(test)]
            ),
            "Mask",
        )
        ok = np.isfinite(tx).all(1)
        require(int(ok.sum()) == meta["strict"], "Strict count")
        native[test] = tree.predict(tx)
        if ok.any():
            require(np.array_equal(native[test][ok], tree.predict(tx[ok])), "Batch dependence")
    require(np.isfinite(native).all(), "Missing prediction")
    return native


def check_features(a, era, t):
    """Separate direct indexing of each (time, variable, lag) on the original clock."""
    first, v = archive(era, a)
    ix = t[:, None] - first - np.arange(2, 26)
    require(
        np.min(ix) >= 0 and np.all(ix[:, 0] + first == t - 2) and np.all(ix[:, -1] + first == t - 25),
        "Input clock",
    )
    manual = v[ix].transpose(0, 2, 1).reshape(len(t), 120)
    require(np.array_equal(manual, features(first, v, t), equal_nan=True), "Feature order")
    mask = np.isnan(manual).sum(axis=1)
    require(
        np.array_equal(mask, [int(r["missing_cells"]) for r in predictions(era, a)]), "Input mask"
    )
    return int(manual.size)


def prepare(a):
    seal = prior(a)
    dest = a.dest
    dest.mkdir(parents=True, exist_ok=False)
    with threadpool_limits(limits=1):
        early = early_tree(a)
    checks = {}
    for era in BENCH:
        t, strict, _, _, _ = panel_inputs(era, a)
        old = predictions(era, a)
        if era == "early":
            native = early
            table(
                dest / "early-native.csv",
                [
                    dict(issue_utc=r["issue_utc"], target_utc=r["target_utc"], prediction=float(v))
                    for r, v in zip(old, early, strict=True)
                ],
            )
        else:
            native = np.asarray([float(r["native"]) for r in old])
        active = np.isfinite(strict)
        require(
            np.isfinite(native).all() and np.array_equal(strict[active], native[active]),
            "Direct drift " + era,
        )
        checks[era] = dict(
            issued=int(active.sum()),
            missing=int((~active).sum()),
            inputs=check_features(a, era, t),
            native_sha256=hash_array(native),
        )
    save(
        dest / "forecasts.json",
        dict(
            design=PLAN,
            paper=seal,
            early_fits=10,
            early=digest(dest / "early-native.csv"),
            checked=checks,
        ),
    )
    print("Verified ten early refits and the three native forecast panels.", flush=True)


@dataclass
class Panel:
    t: np.ndarray
    active: np.ndarray
    y: np.ndarray
    backups: dict
    primary: np.ndarray


def panel(a, era):
    f = read(a.dest / "forecasts.json")
    require(f["design"] == PLAN and f["paper"] == prior(a), "Missing forecast provenance")
    t, x, r, first, v = panel_inputs(era, a)
    if era == "early":
        path = a.dest / "early-native.csv"
        require(f["early"] == digest(path), "Native forecasts changed")
        rows = records(path)
        require(
            all(
                stamp(i) == row["issue_utc"] and stamp(i + 24) == row["target_utc"]
                for i, row in zip(t, rows, strict=True)
            ),
            "Times",
        )
        n = np.array([float(row["prediction"]) for row in rows])
    else:
        n = np.array([float(row["native"]) for row in predictions(era, a)])
    require(hash_array(n) == f["checked"][era]["native_sha256"], "Unbound native forecasts")
    active = np.isfinite(x)
    require(np.array_equal(n[active], x[active]), "Incomplete native reconstruction")
    return Panel(t, active, v[t - first + 24], dict(R=r, N=n, P=v[t - first - 2]), x)


def select(d):
    """Only past 337-day windows enter. R, N, P is the tie order among backups."""
    ok = d.active
    require(len(d.t) == 2696 and ok.any(), "Missing validation overlap")
    err = {k: (b - d.y) ** 2 for k, b in d.backups.items()}
    direct = (d.primary[ok] - d.y[ok]) ** 2
    require(np.isfinite(direct).all() and np.isfinite(list(err.values())).all(), "Not finite")
    common = float(np.mean(direct - err["R"][ok]))
    rk = "T" if common < -EPS else "R"
    miss = int((~ok).sum())
    loss = {k: float(v[~ok].mean()) if miss else 0.0 for k, v in err.items()}
    best = next(k for k in BACKUPS if loss[k] <= min(loss.values()) + EPS)
    gaps = {
        k: float((direct.sum() + v[~ok].sum() - err["R"].sum()) / len(ok)) for k, v in err.items()
    }
    require(abs(gaps["R"] - common * ok.mean()) < 1.0e-8, "Ridge identity")
    rows = []
    for k in PLANS:
        code = best if k == "V" else k
        service = "T" if gaps[code] < -EPS else "R"
        if k == "R":
            require(service == rk, "Ridge control")
        if k == "V":
            selected = gaps[code] if service == "T" else 0.0
            require(selected <= min(0.0, *gaps.values()) + 2 * EPS, "Menu validation")
        rows.append(
            dict(
                plan=k,
                backup=code,
                overlap=int(ok.sum()),
                missed=miss,
                common=rk,
                service=service,
                common_mse_gap=common,
                service_mse_gap=gaps[code],
            )
        )
    return rows


def view(p, ids):
    return Panel(
        p.t[ids], p.active[ids], p.y[ids], {k: x[ids] for k, x in p.backups.items()}, p.primary[ids]
    )


def alternative(d):
    """Scalar calculation with separately accumulated losses, without the vectorized selector."""
    common = []
    losses = {k: [] for k in BACKUPS}
    validation = {k: [] for k in BACKUPS}
    for i, y in enumerate(d.y):
        r = (float(d.backups["R"][i]) - float(y)) ** 2
        direct = math.isfinite(d.primary[i])
        if direct:
            delta = (float(d.primary[i]) - float(y)) ** 2 - r
            common.append(delta)
        for k in BACKUPS:
            if direct:
                validation[k].append(delta)
            else:
                x = (float(d.backups[k][i]) - float(y)) ** 2
                validation[k].append(x - r)
                losses[k].append(x)
    means = [math.fsum(losses[k]) / len(losses[k]) if losses[k] else 0.0 for k in BACKUPS]
    minimum = min(means)
    chosen = BACKUPS[next(i for i, x in enumerate(means) if x - minimum <= EPS)]
    return dict(
        common="T" if math.fsum(common) < -len(common) * EPS else "R",
        selected=chosen,
        **{k: "T" if math.fsum(test) < -len(test) * EPS else "R" for k, test in validation.items()},
    )


def window(p, q):
    first = np.searchsorted(p.t, q - 365 * 24)
    end = np.searchsorted(p.t, q - 28 * 24)
    d = view(p, slice(first, end))
    require(
        d.t[0] == q - 365 * 24
        and d.t[-1] == q - 28 * 24 - 3
        and d.t[-1] + 26 < q - 27 * 24
        and np.all(np.diff(d.t) == 3),
        "Validation clock",
    )
    return d


def choose(a):
    decisions = []
    count = 0
    for era in BENCH:
        p = panel(a, era)
        old = [r for r in records(a.out / "choices.csv") if r["era"] == era]
        for r, (year, qtr, q, end) in zip(old, quarterly(era), strict=True):
            d = window(p, q)
            require(
                r["valid_first"] == stamp(d.t[0])
                and r["valid_last"] == stamp(d.t[-1])
                and r["test_first"] == stamp(q)
                and r["test_last"] == stamp(end - 3),
                "Calendar mismatch",
            )
            want = alternative(d)
            result = select(d)
            # Destroy all values after the cutoff in a separate copy.
            z = view(p, slice(None))
            later = z.t >= q - 28 * 24
            poison = Panel(
                z.t,
                z.active,
                np.where(later, np.nan, z.y),
                {k: np.where(later, np.nan, v) for k, v in z.backups.items()},
                np.where(later, np.inf, z.primary),
            )
            require(select(window(poison, q)) == result, "Future dependence")
            for v in result:
                require(
                    v["common"] == want["common"] == r["common"]
                    and v["service"] == want[v["backup"]],
                    "Scalar choice check",
                )
                require(v["overlap"] == int(r["common_n"]), "Overlap")
                if v["plan"] == "V":
                    require(v["backup"] == want["selected"], "Backup")
                if v["plan"] == "P":
                    require(
                        v["service"] == r["service"]
                        and abs(
                            v["service_mse_gap"]
                            - (float(r["service_t_mse"]) - float(r["service_r_mse"]))
                        )
                        < 1.0e-8,
                        "Persistence",
                    )
                decisions.append(
                    dict(era=era, year=year, quarter=qtr, first=stamp(q), last=stamp(end - 3), **v)
                )
            count += 1
    require(count == 92 and len(decisions) == 368, "Decision count")
    table(a.dest / "choices.csv", decisions)
    save(
        a.dest / "sealed.json",
        dict(
            forecasts=digest(a.dest / "forecasts.json"),
            choices=digest(a.dest / "choices.csv"),
            plans=len(PLANS),
            quarters=count,
            scalar_checks=len(decisions),
            perturbed_windows=count,
        ),
    )
    print("Sealed 368 choices per selection rule. All scalar and clock checks passed.", flush=True)


def evaluate(p, era, plan, choices):
    keys = ("common", "service", "tree", "ridge")
    sq = {k: np.full(len(p.t), np.nan) for k in keys}
    years = np.zeros_like(p.t)
    quarters = []
    for (year, qtr, q, end), r in zip(quarterly(era), choices, strict=True):
        ix = (p.t >= q) & (p.t < end)
        require(
            ix.sum() == (end - q) // 3
            and not years[ix].any()
            and r["first"] == stamp(q)
            and r["last"] == stamp(end - 3),
            "Test coverage",
        )
        years[ix] = year
        d = view(p, ix)
        t = np.where(d.active, d.primary, d.backups[r["backup"]])
        serving = {"T": (t - d.y) ** 2, "R": (d.backups["R"] - d.y) ** 2}
        require(np.isfinite(list(serving.values())).all(), "Invalid test forecast")
        for k, action in {
            "tree": "T",
            "ridge": "R",
            "common": r["common"],
            "service": r["service"],
        }.items():
            sq[k][ix] = serving[action]
        delta = np.mean(sq["service"][ix] - sq["common"][ix])
        quarters.append(
            dict(
                era=era,
                plan=plan,
                year=year,
                quarter=qtr,
                n=int(ix.sum()),
                backup=r["backup"],
                common=r["common"],
                service=r["service"],
                delta_mse=float(delta),
                **{k + "_sse": float(sq[k][ix].sum()) for k in keys},
            )
        )
    use = years > 0
    start = hour(BENCH[era][0] + 1)
    require(np.array_equal(use, p.t >= start), "Test schedule changed")
    n = int(use.sum())
    delta = sq["service"] - sq["common"]
    gaps = [float(delta[use & mask].sum() / n) for mask in (p.active, ~p.active)]
    rmse = {k: float(np.sqrt(sq[k][use].mean())) for k in keys}
    for k in keys:
        other = math.sqrt(math.fsum(row[k + "_sse"] for row in quarters) / n)
        require(abs(other - rmse[k]) < 1.0e-10, "Quarter totals")
    require(abs(sum(gaps) - (rmse["service"] ** 2 - rmse["common"] ** 2)) < 1.0e-8, "MSE attribution")
    summary = dict(
        era=era,
        plan=plan,
        n=n,
        incomplete=int((use & ~p.active).sum()),
        quarters=len(quarters),
        disagreements=sum(r["common"] != r["service"] for r in choices),
        service_wins=sum(r["delta_mse"] < -EPS for r in quarters),
        common_wins=sum(r["delta_mse"] > EPS for r in quarters),
        **{k + "_choices": sum(r[k] == "T" for r in choices) for k in ("common", "service")},
        **{"backup_" + k: sum(r["backup"] == k for r in choices) for k in BACKUPS},
        **rmse,
        gap=rmse["service"] - rmse["common"],
        complete_mass=gaps[0],
        incomplete_mass=gaps[1],
    )
    annual = np.array(
        [
            [sq["service"][years == y].sum(), sq["common"][years == y].sum(), (years == y).sum()]
            for y in np.unique(years[use])
        ]
    )
    return summary, quarters, annual


def draw(years, length):
    n = len(years)
    if n < 5:
        return None
    starts = np.random.default_rng(314159).integers(n, size=(10_000, (n + length - 1) // length))
    ids = ((starts[:, :, None] + np.arange(length)) % n).reshape(len(starts), -1)[:, :n]
    a, b, w = years[ids].sum(1).T
    return np.sqrt(a / w) - np.sqrt(b / w)


def intervals(r, annual, original):
    for length in (1, 2):
        gaps = draw(annual, length)
        base = draw(original, length)
        for key in ("gap", "change"):
            limits = (
                [None, None]
                if gaps is None
                else np.quantile(gaps if key == "gap" else gaps - base, [0.025, 0.975]).tolist()
            )
            r[key + str(length) + "_lo"], r[key + str(length) + "_hi"] = limits


def score(a):
    f = read(a.dest / "sealed.json")
    require(
        digest(a.dest / "forecasts.json") == f["forecasts"]
        and digest(a.dest / "choices.csv") == f["choices"],
        "Invalid choices",
    )
    rows = records(a.dest / "choices.csv")
    old = records(a.out / "summary.csv")
    out = []
    quarterly_out = []
    for era in BENCH:
        p = panel(a, era)
        (target,) = [x for x in old if x["era"] == era]
        for k in PLANS:
            selected = [r for r in rows if (r["era"], r["plan"]) == (era, k)]
            r, quarters, annual = evaluate(p, era, k, selected)
            if k == "P":
                ref = annual
                base = r["gap"]
            r["change"] = r["gap"] - base
            intervals(r, annual, ref)
            if k == "P":
                for key in (
                    "disagreements",
                    "common_wins",
                    "service_wins",
                    "common",
                    "service",
                    "gap",
                    "n",
                    "incomplete",
                    "complete_mass",
                    "incomplete_mass",
                ):
                    require(abs(float(target[key]) - r[key]) < 1.0e-8, "Persistence result " + key)
                for field, name in zip(
                    ("gap1_lo", "gap1_hi", "gap2_lo", "gap2_hi"),
                    ("lower", "upper", "two_year_lower", "two_year_upper"),
                ):
                    require(
                        (r[field] is None and not target[name])
                        or (r[field] is not None and abs(r[field] - float(target[name])) < 1.0e-8),
                        "Resampling changed",
                    )
            if k == "R":
                require(r["gap"] == 0 and not r["disagreements"], "Ridge backup")
            out.append(r)
            quarterly_out.extend(quarters)
    require(len(out) == 12 and len(quarterly_out) == 368, "Coverage")
    table(a.dest / "summary.csv", out)
    table(a.dest / "quarterly.csv", quarterly_out)
    save(
        a.dest / "checks.json",
        dict(
            status="passed",
            plan=PLAN,
            sealed=digest(a.dest / "sealed.json"),
            summaries=len(out),
            quarter_plan_pairs=len(quarterly_out),
            persistence_replays=3,
            ridge_identity_checks=92,
            forecasts=read(a.dest / "forecasts.json")["checked"],
            files={
                n: digest(a.dest / n)
                for n in ("summary.csv", "quarterly.csv", "choices.csv", "early-native.csv")
            },
        ),
    )
    print("Matched the original decisions. Wrote 12 comparisons and 368 quarterly scores.")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=("predict", "choose", "score", "all"))
    p.add_argument("--run", type=Path, required=True, help="Finished paper replay")
    p.add_argument("--out", type=Path, required=True, dest="dest", help="Results directory")
    p.add_argument("--inputs", type=Path, help="Paper run input cache if separate")
    p.add_argument("--expected", type=Path, help="Reference tables if separate")
    a = p.parse_args()
    root = a.inputs or a.run / "inputs"
    a.cache = root / "decision"
    a.history = root / "early"
    a.recent = a.run / "calendar/dst-grid/source/omni"
    a.reference = (a.expected or root / "expected") / "dst-history"
    a.out = a.run / "decision"
    if a.stage in ("predict", "all"):
        prepare(a)
    if a.stage in ("choose", "all"):
        choose(a)
    if a.stage in ("score", "all"):
        score(a)


if __name__ == "__main__":
    main()
