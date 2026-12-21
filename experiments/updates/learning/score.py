"""Paired evaluation of chronological, sealed D4/D5 forecasts.

The target labels live here, outside both feature creation and fitting.
Use --submission to score a standalone probability column on the same grid.
"""

import argparse
import csv
import sys
from pathlib import Path
import json
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits
from predict import LOCK, METHODS, read
from snapshots import HERE, KP, FLARE, KEY, PROTOCOL, VALUES, digest, need, write_json

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "reproduce"))
from value_rules import decimal_value

LABELS = {
    KP
    / "data/observations.csv": "7b6fb3e76570a0b3fdf39c7d58a430f2b0d9b90849c511622c8c9bfb95073c8d",
    KP
    / "data-2026/observations.csv": "b013ac067e6c6f30f8597d05fcf3bc60eebf04676e1aca54a4b4eb42043c34cf",
    KP / "estimated.csv": "c80f05186d78076920d44267cf20237d8a48c9ce39bb29402abd11ca7945d0ee",
    FLARE / "data/days.csv": "1564140e678fccc09e3d3b0745525ac9525179cb1b3853c85d9602405f1c6478",
}
PAIRS = [
    ("history", "timing"),
    ("tree_history", "tree_timing"),
    ("history", "latest"),
    ("timing", "latest"),
    ("history", "constant"),
    ("tree_history", "constant"),
    ("history", "raw"),
    ("tree_history", "raw"),
]
EDGES = [(1, 0), (2, 1), (3, 2), (3, 0)]
BINS = [0.0, 0.01, 0.025, 0.05, 0.10, 0.20, 0.40, 0.60, 0.80, 1.0]
RULES = [0.05, 0.10, 0.20, 0.50]
PANEL = ["task", "period", "clock"]


def labels():
    for path, expected in LABELS.items():
        need(digest(path) == expected, "Label hash " + path.name)
    a, b, c, d = [read(path).set_index("target_utc", verify_integrity=True) for path in LABELS]
    y = pd.concat([a, b], verify_integrity=True)
    need(y.index.equals(c.index) and len(y) == 10952 and len(d) == 1369, "Label schedule")
    return {
        "D4": {
            "gfz": (y.kp_thirds >= 15).astype(float),
            "dgd": (c.estimated_thirds >= 15).astype(float),
        },
        "D5": {"science": d.flux.astype(float), "edited": d.edited},
    }


def panel(source, models):
    need(
        digest(HERE / "protocol.md") == PROTOCOL and digest(source / "snapshots.json") == LOCK,
        "Design",
    )
    h = json.loads((source / "snapshots.json").read_bytes())["files"]["test.csv"]
    need(digest(source / "test.csv") == h, "Test roster")
    rows = read(source / "test.csv")
    seal = json.loads((models / "seal.json").read_bytes())
    need(
        seal["features"] == LOCK and seal["protocol"] == PROTOCOL and seal["rows"] == len(rows),
        "Forecast design",
    )
    for name in ["probabilities.csv", "models.json"]:
        need(digest(models / name) == seal["files"][name], "Forecast seal")
    forecasts = read(models / "probabilities.csv")
    need(
        list(forecasts) == KEY + ["available", "revised"] + METHODS
        and forecasts[KEY].equals(rows[KEY]),
        "Forecast roster",
    )
    need(forecasts[METHODS].ge(0).all().all() and forecasts[METHODS].le(1).all().all(), "Range")
    need(
        np.array_equal(forecasts.available, rows[VALUES].count(axis=1))
        and np.array_equal(forecasts.revised, rows[VALUES].nunique(axis=1) > 1),
        "Availability",
    )
    return forecasts


def submission(f, path):
    """Require one complete, canonically keyed submission. Test outcomes are public."""
    need(path.is_file() and path.stat().st_size <= 16 * 1024 * 1024, "Invalid file or size")
    with path.open("r", encoding="utf-8-sig", newline="") as stream:
        it = csv.reader(stream, strict=True)
        need(next(it, []) == KEY + ["probability"], "Submission schema")
        values = []
        for i, k in enumerate(f[KEY].itertuples(index=False, name=None), 2):
            fields = next(it, [])
            need(fields[:-1] == list(map(str, k)), f"Expected canonical key at line {i}")
            s = fields[-1]
            values.append(decimal_value(s, 1, f"Probability at {i}"))
        need(next(it, None) is None, "Extra submission record")
    f["participant"] = values


def weights(target):
    # Build all calendar blocks before masking any missing edited labels.
    dates = pd.to_datetime(target, utc=True)
    days = (dates.dt.dayofyear.to_numpy() - 1) // 28
    ids, inverse = np.unique(days, return_inverse=True)
    k = len(ids)
    w = np.random.default_rng(142625).multinomial(k, np.full(k, 1 / k), size=10000)
    return inverse, w.astype(float)


def summary(y, p, readable):
    r = np.clip(p, 1.0e-6, 1 - 1.0e-6)
    return dict(
        total=len(y),
        scored=int(readable.sum()),
        lost=int((~readable).sum()),
        positives=int(y[readable].sum()),
        rate=y[readable].mean(),
        mean=p[readable].mean(),
        brier=np.square(p - y)[readable].mean(),
        log_loss=-(y * np.log(r) + (1 - y) * np.log1p(-r))[readable].mean(),
        average_precision=average_precision_score(y[readable], p[readable])
        if y[readable].sum()
        else np.nan,
    )


def alerts(y, p, ok):
    for threshold in RULES:
        hit = p >= threshold
        yield dict(
            threshold=threshold,
            tp=int((ok & hit & (y == 1)).sum()),
            fp=int((ok & hit & (y == 0)).sum()),
            fn=int((ok & ~hit & (y == 1)).sum()),
            tn=int((ok & ~hit & (y == 0)).sum()),
        )


def reliability(y, p, ok):
    for a, b in zip(BINS, BINS[1:]):
        use = ok & (p >= a) & ((p < b) if b < 1 else (p <= b))
        yield dict(
            lower=a,
            upper=b,
            cases=int(use.sum()),
            positive=int(y[use].sum()),
            predicted=p[use].sum(),
            mean=p[use].mean() if use.any() else np.nan,
            observed=y[use].mean() if use.any() else np.nan,
        )


def contrast(y, first, second, design, multi, revised):
    code, w = design
    k = w.shape[1]
    ok = np.isfinite(y)
    changed = (first != second) & ok
    gap = np.where(ok, (first - y) ** 2 - (second - y) ** 2, 0.0)
    total = np.bincount(code, weights=gap, minlength=k)
    n = np.bincount(code, weights=ok.astype(float), minlength=k)
    den = w @ n
    nz = den > 0
    active = np.unique(code[changed]).size
    interval = [np.nan, np.nan]
    if active >= 2 and nz.mean() >= 0.95:
        interval = np.quantile((w @ total)[nz] / den[nz], [0.025, 0.975])
    leave = n.sum() - n
    delta = (total.sum() - total)[leave > 0] / leave[leave > 0]
    return dict(
        total=len(ok),
        scored=int(ok.sum()),
        lost=int((~ok).sum()),
        positives=int(y[ok].sum()),
        multiple=int((multi & ok).sum()),
        revised=int((revised & ok).sum()),
        changed=int(changed.sum()),
        changed_revised=int((revised & changed).sum()),
        blocks=k,
        active_blocks=active,
        nonempty_draws=int(nz.sum()),
        brier_difference=gap.sum() / n.sum(),
        lower=interval[0],
        upper=interval[1],
        delete_min=delta.min(),
        delete_max=delta.max(),
        sum_revised=gap[revised].sum(),
        sum_other=gap[~revised].sum(),
    )


def run(source, models, out, entry=None):
    forecasts = panel(source, models)
    methods = METHODS.copy()
    pairs = PAIRS.copy()
    if entry:
        submission(forecasts, entry)
        methods.append("participant")
        pairs.extend(("participant", m) for m in METHODS)
    # No test labels are opened until the submitted keys and probabilities pass.
    data = labels()
    scores = []
    bins = []
    counts = []
    deltas = []
    changes = []
    coverage = []
    for key, group in forecasts.groupby(PANEL, sort=False):
        scenario = dict(zip(PANEL, key))
        part = [group[group.cycle == j].reset_index(drop=True) for j in range(4)]
        times = part[0].target_utc
        need(all(times.equals(g.target_utc) for g in part) and times.is_unique, "Decision schedule")
        design = weights(times)
        for j, g in enumerate(part):
            coverage.append(
                dict(
                    **scenario,
                    cycle=j,
                    scheduled=len(g),
                    available=int((g.available > 0).sum()),
                    multiple=int((g.available >= 2).sum()),
                    revised=int(g.revised.sum()),
                )
            )
        for name, values in data[key[0]].items():
            point = dict(**scenario, labels=name)
            y = values.loc[times].to_numpy()
            ok = np.isfinite(y)
            need(
                ok.any() and (name == "edited" or ok.all()) and np.isin(y[ok], [0, 1]).all(),
                "Label coverage",
            )
            for j, g in enumerate(part):
                tag = dict(**point, cycle=j)
                multi = g.available.to_numpy() >= 2
                revised = g.revised.to_numpy() == 1
                for m in methods:
                    p = g[m].to_numpy()
                    who = dict(**tag, method=m)
                    scores.append(dict(**who, **summary(y, p, ok)))
                    bins.extend(dict(**who, **v) for v in reliability(y, p, ok))
                    counts.extend(dict(**who, **v) for v in alerts(y, p, ok))
                for a, b in pairs:
                    gap = contrast(y, g[a].to_numpy(), g[b].to_numpy(), design, multi, revised)
                    deltas.append(dict(**tag, first=a, second=b, **gap))
            for j, i in EDGES:
                g = part[j]
                for m in methods:
                    gap = contrast(
                        y,
                        g[m].to_numpy(),
                        part[i][m].to_numpy(),
                        design,
                        g.available.to_numpy() >= 2,
                        g.revised.to_numpy() == 1,
                    )
                    changes.append(dict(**point, later=j, earlier=i, method=m, **gap))
    out.mkdir(exist_ok=False, parents=True)
    tables = dict(
        scores=scores,
        reliability=bins,
        alerts=counts,
        comparisons=deltas,
        changes=changes,
        coverage=coverage,
    )
    for name, rows in tables.items():
        pd.DataFrame(rows).to_csv(
            out / (name + ".csv"),
            index=False,
            lineterminator="\n",
            mode="x",
            float_format="%.14g",
            na_rep="",
        )
    write_json(
        out / "run.json",
        dict(
            protocol=PROTOCOL,
            features=LOCK,
            seal=digest(models / "seal.json"),
            submission=digest(entry) if entry else None,
            tables={k: len(v) for k, v in tables.items()},
        ),
    )
    print(len(forecasts), "forecasts,", sum(map(len, tables.values())), "evaluation rows")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for k in ("rows", "models", "out"):
        parser.add_argument(k, type=Path)
    parser.add_argument(
        "--submission", type=Path, help="Test keys and a probability, in test order"
    )
    a = parser.parse_args()
    with threadpool_limits(limits=1):
        run(a.rows, a.models, a.out, a.submission)
