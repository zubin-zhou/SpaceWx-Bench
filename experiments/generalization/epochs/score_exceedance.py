"""Score the sealed Kp >= 5 probability service with time-block and cost diagnostics."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from threadpoolctl import threadpool_limits

from evaluate import BINS, read, metrics
from exceedance import KP, PROTOCOL, HERE, CUT, ERAS, require, digest, K

METHODS = (
    "native",
    "inclusive",
    "linear",
    "climate",
    "zero",
    "cal_native",
    "cal_mean",
    "matched",
    "bulletin_only",
    "joint",
    "binary",
)
PAIRS = (
    ("joint", "matched"),
    ("joint", "bulletin_only"),
    ("joint", "cal_native"),
    ("bulletin_only", "matched"),
    ("joint", "climate"),
    ("cal_native", "native"),
    ("native", "climate"),
    ("native", "linear"),
    ("inclusive", "native"),
    ("cal_mean", "cal_native"),
    ("binary", "bulletin_only"),
)


def paired_gap(issue, y, p, mask):
    blocks = (issue.dayofyear.to_numpy() - 1) // 28
    groups, inverse = np.unique(blocks, return_inverse=True)
    loss = (p - y[:, None]) ** 2
    totals = np.zeros((len(groups), p.shape[1] + 1))
    np.add.at(totals, inverse, np.column_stack([loss, mask]) * mask[:, None])
    rng = np.random.default_rng(140727)
    draws = rng.multinomial(len(groups), np.ones(len(groups)) / len(groups), 10000)
    stats = draws @ totals
    other = totals.sum(0) - totals
    for a, b in PAIRS:
        i, j = METHODS.index(a), METHODS.index(b)
        z = dict(
            a=a,
            b=b,
            n=int(mask.sum()),
            changed=int(np.sum(mask & (p[:, i] != p[:, j]))),
            active_blocks=int(np.sum(totals[:, i] != totals[:, j])),
        )
        if mask.any():
            z["delta"] = (loss[mask, i] - loss[mask, j]).mean()
        if z["active_blocks"] >= 2:
            valid = stats[:, -1] > 0
            require(valid.mean() >= 0.95, "Too few nonempty draws")
            gap = lambda v: (v[:, i] - v[:, j]) / v[:, -1]
            z["low"], z["high"] = np.quantile(gap(stats[valid]), [0.025, 0.975])
            z["delete_min"], z["delete_max"] = np.quantile(gap(other), [0.0, 1.0])
        yield z


def main(a):
    meta = json.loads((a.run / "seal.json").read_bytes())
    require(
        digest(HERE / "exceedance.md") == meta["protocol"] == PROTOCOL and meta["cutoff"] == CUT,
        "Design or cutoff",
    )
    for file, h in meta["files"].items():
        require(digest(a.run / file) == h, "Changed predictions")
    f = read(a.run / "forecast.csv")
    annual = read(a.run / "annual.csv")
    require(
        not f.duplicated(["clock", "lead", "issue_utc"]).any()
        and not annual.duplicated(["lead", "issue_utc"]).any()
        and f.issue_utc.min() == CUT,
        "Duplicate or time domain",
    )
    obs = a.data / "observations.csv"
    require(
        digest(obs) == json.loads((KP / "panel.json").read_bytes())[obs.name], "Observation hash"
    )
    t = read(obs).set_index("target_utc", verify_integrity=True)["kp_thirds"]
    require(
        f.target_utc.isin(t.index).all() and annual.target_utc.isin(t.index).all(), "Verifying grid"
    )
    y = lambda v: (t.reindex(v.target_utc).to_numpy() >= 15).astype(float)
    scores, calibration, gaps, costs, summary, cover = [], [], [], [], [], []
    for k in K:
        yearly = annual[annual.lead == k]
        for year in ["2023", "2024", "2025", "all"]:
            g = yearly if year == "all" else yearly[yearly.issue_utc.str[:4] == year]
            correct = y(g)
            for method in ["strict", "native", "inclusive", "linear", "climate"]:
                p = g[method].to_numpy()
                summary.append(
                    dict(
                        lead=k,
                        issue_year=year,
                        method=method,
                        scheduled=len(g),
                        **metrics(correct, p, True),
                    )
                )
        for clock in ERAS:
            v = f[(f.clock == clock) & (f.lead == k)]
            tm = pd.DatetimeIndex(pd.to_datetime(v.issue_utc, utc=True))
            require(
                v.issue_utc.tolist() == yearly[yearly.issue_utc >= CUT].issue_utc.tolist(),
                "Omitted prediction",
            )
            all_y = y(v)
            all_p = v[list(METHODS)].to_numpy()
            require(
                np.isfinite(all_p).all() and all_p.min() >= 0 and all_p.max() <= 1, "Probability"
            )
            use = v.source_utc.notna().to_numpy()
            prefix = dict(clock=clock, lead=k)
            record = [r for r in meta["parameters"] if r["lead"] == k and r["clock"] == clock][0]
            cover.append(
                dict(
                    **prefix,
                    training=record["calibration"],
                    fit_common=record["paired"],
                    fit_positive=record["paired_positive"],
                    n=len(v),
                    not_scheduled=int(v.structural.sum()),
                    unavailable=int(len(v) - v.structural.sum() - use.sum()),
                    matched=int(use.sum()),
                    positive=int(all_y.sum()),
                    matched_positive=int(all_y[use].sum()),
                )
            )
            for scope, mask in [("complete", np.ones(len(v), bool)), ("paired", use)]:
                key = dict(**prefix, scope=scope)
                truth = all_y[mask]
                for m in METHODS:
                    q = v[m].to_numpy()[mask]
                    score = metrics(truth, q, True)
                    tag = dict(**key, method=m)
                    scores.append(dict(**tag, **score))
                    for lo, hi in zip(BINS[:-1], BINS[1:]):
                        sel = (q >= lo) & (q < hi)
                        calibration.append(
                            dict(
                                **tag,
                                low=lo,
                                high=min(hi, 1.0),
                                n=int(sel.sum()),
                                mean=q[sel].mean() if sel.any() else None,
                                frequency=truth[sel].mean() if sel.any() else None,
                            )
                        )
                    for cost in [1, 5, 10, 20]:
                        call = q >= 1 / (1 + cost)
                        hits = int(truth[call].sum())
                        fp = int(call.sum() - hits)
                        miss = int(truth.sum() - hits)
                        costs.append(
                            dict(
                                **tag,
                                miss_cost=cost,
                                n=len(q),
                                hits=hits,
                                misses=miss,
                                false_alarms=fp,
                                correct_negatives=len(q) - fp - miss - hits,
                                cost_per_bin=(fp + miss * cost) / len(q) if len(q) else None,
                            )
                        )
                for gap in paired_gap(tm, all_y, all_p, mask):
                    gaps.append(dict(**key, **gap))
    a.out.mkdir(parents=True, exist_ok=False)
    for name, rows in [
        ("coverage", cover),
        ("annual", summary),
        ("scores", scores),
        ("costs", costs),
        ("calibration", calibration),
        ("gaps", gaps),
    ]:
        pd.DataFrame(rows).to_csv(
            a.out / (name + ".csv"),
            index=False,
            mode="x",
            lineterminator="\n",
            float_format="%.12g",
        )
    print("Kp", len(annual), "annual and", len(f), "test rows.", len(scores), "probability panels")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for key in ["data", "run", "out"]:
        p.add_argument("--" + key, type=Path, required=True)
    with threadpool_limits(limits=1):
        main(p.parse_args())
