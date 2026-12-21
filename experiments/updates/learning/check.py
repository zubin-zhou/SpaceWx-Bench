"""Independent check of the dated examples, numerical models, scores and intervals.

No imports from feature creation, training or scoring. Read-only verification.
The auxiliary D4 forecasts are a second implementation of the latest-only fit.
"""

import argparse
from collections import defaultdict
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from hashlib import sha256
import json
from math import exp, fsum, isclose
from pathlib import Path
import numpy as np

BASE = Path(__file__).resolve().parents[1]
CUT = "2025-02-01T00:00:00Z"
KEY = "task period clock cycle scheduled_utc decision_utc target_utc".split()
NAMES = "constant raw latest timing history tree_timing tree_history".split()
STAMPS = ["ready_" + str(i) + "_utc" for i in range(4)]
VAL = ["value_" + str(i) for i in range(4)]
WINDOW = {"train": ("20230101", 731), "2025": ("20250203", 332), "2026": ("20260101", 273)}


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def read(p):
    with p.open(encoding="utf8", newline="") as f:
        yield from csv.DictReader(f, strict=True)


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def hour(t):
    return t.isoformat(timespec="seconds") + "Z"


def day(t):
    return t.strftime("%Y%m%d")


def get_controls():
    # The separate flare audit checks the XRA day convention against the event list.
    info = json.loads((BASE / "flare/sources.json").read_bytes())
    edited = {}
    observed = {}
    for r in read(BASE / "flare/data/days.csv"):
        t = r["target_utc"]
        observed["D5", "science", t] = int(r["flux"])
        observed["D5", "edited", t] = int(r["edited"]) if r["edited"] else np.nan
        if t < "2025":
            d = datetime.fromisoformat(t[:-1])
            files = [day(d - timedelta(days=i)) + "events.txt" for i in (0, 1)]
            stamp = max(info[k]["modified"] for k in files)
            edited["D5", t] = r["edited"], stamp
    meta = json.loads((BASE / "kp/sources.json").read_bytes())["modified"]
    for folder in ("data", "data-2026"):
        for r in read(BASE / "kp" / folder / "observations.csv"):
            t = r["target_utc"]
            value = int(int(r["kp_thirds"]) >= 15)
            observed["D4", "gfz", t] = value
            if t < "2025":
                dt = parsedate_to_datetime(meta["Kp_def" + t[:4] + ".wdc"])
                edited["D4", t] = str(value), hour(dt.astimezone(timezone.utc).replace(tzinfo=None))
    for r in read(BASE / "kp/estimated.csv"):
        observed["D4", "dgd", r["target_utc"]] = int(int(r["estimated_thirds"]) >= 15)
    require(len(edited) == 6579 and max(z[1] for z in edited.values()) < CUT, "Label chronology")
    return edited, observed


def extract():
    # Group by target and cycle. Check nominal time separately on the target calendar.
    src = {}
    for folder in ("data", "data-2026"):
        for r in read(BASE / "kp" / folder / "updates.csv"):
            t = r["target_utc"]
            k = "D4", t, int(r["cycle"])
            require(k not in src, "Kp key collision")
            v = r["kp_thirds"]
            src[k] = (
                r["scheduled_utc"],
                r["issued_utc"],
                r["modified_utc"],
                int(v) / 3 if v else None,
            )
    for r in read(BASE / "flare/forecasts.csv"):
        if r["archive"] != "ncei":
            continue
        k = "D5", r["target_utc"], int(r["cycle"])
        require(k not in src, "R3 key collision")
        v = r["r3_pct"]
        src[k] = (
            r["scheduled_utc"],
            r["issued_utc"],
            r["archive_utc"],
            int(v) / 100 if v else None,
        )
    require(len(src) == 1369 * 9 * 4, "Bulletin roster")
    return src


def expect(src, task, period, clock, t, d, j):
    nominal = d + timedelta(days=-2, hours=12 * j, minutes=30)
    deadline = hour(nominal + timedelta(minutes=5 if clock == "modified_5" else 0))
    key = [task, period, clock, str(j), hour(nominal), deadline, t]
    values, times = [], []
    for k in range(4):
        scheduled, issued, modified, v = src[task, t, k]
        require(scheduled == hour(nominal + timedelta(hours=12 * (k - j))), "Nominal slot")
        stamp = max(issued, modified) if clock == "modified_5" else issued
        before = period != "train" or modified < CUT
        if v is not None and k <= j and scheduled <= deadline and stamp <= deadline and before:
            require(issued and modified, "Missing evidence")
            values.append(v)
            times.append(stamp)
        else:
            values.append(None)
            times.append("")
    require((period == "train") == (deadline < CUT) and deadline < t, "Chronology")
    return key, values, times


def vector(task, values):
    usable = [v for v in values if v is not None]
    if not usable:
        return None, None

    def x(v):
        if task == "D4":
            return v
        p = min(0.995, max(0.005, v))
        return np.log(p / (1 - p))

    last = usable[-1]
    step = [0 if v is None else x(v) - x(last) for v in values]
    if task == "D4":
        step = [round(v * 3) / 3 for v in step]
    return [x(last), *[int(v is not None) for v in values], *step], float(
        last >= 5
    ) if task == "D4" else last


def proba(x, params, m):
    s = params["bias"]
    if m.endswith("timing"):
        x = x[:5] + [0] * 4
    if "trees" in params:
        for nodes in params["trees"]:
            node = nodes[0]
            steps = 0
            while len(node) == 4:
                f, b, left, right = node
                require(
                    0 <= f < 9 and steps < 7 and 0 <= left < len(nodes) and 0 <= right < len(nodes),
                    "Invalid tree",
                )
                node = nodes[left if x[f] <= b else right]
                steps += 1
            require(len(node) == 1, "Tree terminal")
            s += node[0]
    else:
        s += fsum(u * v for u, v in zip(x, params["coefficients"]))
    return 1 / (1 + exp(-s))


def model_checks(meta, train):
    worst = 0.0
    for k, records in train.items():
        d = meta[k]
        viable = [(x, y) for x, y, _, _ in records if x is not None and y != ""]
        labels = [int(t[1]) for t in records if t[1] != ""]
        ok = (
            d["fit"] == len(viable)
            and d["positive"] == sum(int(y) for _, y in viable)
            and d["total"] == len(records)
            and d["labeled"] == len(labels)
            and d["rate"] == sum(labels) / len(labels)
            and d["available"] == sum(x is not None for x, *_ in records)
            and d["max_label_copy"] == max(t[2] for t in records)
            and d["last_decision"] == max(t[3] for t in records)
        )
        require(ok, "Training set counts or vintages")
        require(set(d["models"]) == set(NAMES[2:]), "Model list")
        for m, param in d["models"].items():
            if "trees" in param:
                require(
                    m.startswith("tree_")
                    and len(param["trees"]) == 60
                    and all(len(tree) <= 13 for tree in param["trees"]),
                    "Tree limits",
                )
                rate = d["positive"] / d["fit"]
                require(abs(param["bias"] - np.log(rate / (1 - rate))) < 1e-12, "Tree prevalence")
                continue
            x = np.array([z for z, _ in viable])
            y = np.array([int(z) for _, z in viable])
            if m == "latest":
                x = x[:, :1]
            if m == "timing":
                x[:, 5:] = 0
            coef = np.array(param["coefficients"])
            pred = 1 / (1 + np.exp(-x @ coef - param["bias"]))
            grad = np.r_[((pred - y) @ x + coef), sum(pred - y)] / len(y)
            worst = max(worst, float(np.abs(grad).max()))
    require(worst < 1.0e-6, "Logistic stationarity")
    return worst


def check_predictions(folder, models, cal, transfer):
    spec = json.loads((folder / "snapshots.json").read_bytes())
    require(
        sha(folder / "snapshots.json")
        == "81d0bec7b4760dc68ed6983c7062272c42bf098c06af5829e9352edeb7d7c494"
        and all(sha(folder / p) == h for p, h in spec["files"].items()),
        "Feature identity",
    )
    seal = json.loads((models / "seal.json").read_bytes())
    require(
        all(sha(models / k) == seal["files"][k] for k in ["models.json", "probabilities.csv"]),
        "Sealed predictions",
    )
    aux = {}
    for folder2 in (cal, transfer):
        for r in read(folder2 / "forecasts.csv"):
            k = (
                r["target_utc"],
                r["scheduled_utc"],
                "modified_5" if r["clock"] == "stamp5" else r["clock"],
            )
            require(k not in aux, "Duplicated second-implementation forecast")
            aux[k] = float(r["prob"])
    obj = json.loads((models / "models.json").read_bytes())
    meta = {(r["task"], r["clock"], r["cycle"]): r for r in obj["groups"]}
    require(obj["clock"] == CUT and len(meta) == len(obj["groups"]) == 16, "Parameter groups")
    src = extract()
    prior, verified = get_controls()
    train = defaultdict(list)
    result = defaultdict(list)
    preds = read(models / "probabilities.csv")
    worst = independent = 0.0
    rows = unchanged = reconstructed = 0
    for name, periods in [("train", ["train"]), ("test", ["2025", "2026"])]:
        samples = read(folder / (name + ".csv"))
        for task in ("D4", "D5"):
            for period in periods:
                start, n = WINDOW[period]
                base = datetime.strptime(start, "%Y%m%d")
                for clock in ("modified_5", "header"):
                    for j in range(4):
                        group = task, clock, j
                        d = meta[group]
                        for offset in range(n):
                            mid = base + timedelta(days=offset)
                            for h in range(0, 24, 3 if task == "D4" else 24):
                                t = hour(mid + timedelta(hours=h))
                                key, values, times = expect(src, task, period, clock, t, mid, j)
                                sample = next(samples)
                                require(
                                    [sample[k] for k in KEY] == key
                                    and [sample[k] for k in STAMPS] == times,
                                    "Evidence clock",
                                )
                                require(
                                    [float(sample[k]) if sample[k] else None for k in VAL]
                                    == values,
                                    "As-of values",
                                )
                                x, raw = vector(task, values)
                                if period == "train":
                                    valid, stamp = prior[task, t]
                                    require(
                                        (sample["event"], sample["label_copy_utc"])
                                        == (valid, stamp),
                                        "Training label",
                                    )
                                    train[group].append((x, valid, stamp, key[5]))
                                    continue
                                require(list(sample) == KEY + VAL + STAMPS, "Test label field")
                                pred = next(preds)
                                require([pred[k] for k in KEY] == key, "Prediction keys")
                                use = [v for v in values if v is not None]
                                require(
                                    int(pred["available"]) == len(use)
                                    and int(pred["revised"]) == int(len(set(use)) > 1),
                                    "Access flags",
                                )
                                if j == 0:
                                    require(
                                        pred["timing"] == pred["history"]
                                        and pred["tree_timing"] == pred["tree_history"],
                                        "Negative control",
                                    )
                                    unchanged += 1
                                if task == "D4":
                                    independent = max(
                                        independent,
                                        abs(float(pred["latest"]) - aux.pop((t, key[4], clock))),
                                    )
                                for m in NAMES:
                                    v = d["rate"]
                                    if x is not None and m != "constant":
                                        v = raw if m == "raw" else proba(x, d["models"][m], m)
                                    worst = max(worst, abs(v - float(pred[m])))
                                    reconstructed += 1
                                rows += 1
                                result[task, period, clock, j].append(pred)
        require(next(samples, None) is None, "Extra examples")
    require(next(preds, None) is None and not aux and rows == 43560, "Coverage")
    require(worst < 2.0e-12 and independent < 2.0e-10, "Model replay")
    receipt = dict(
        train=sum(map(len, train.values())),
        test=rows,
        logistic=48,
        trees=32,
        gradient=model_checks(meta, train),
        control_rows=unchanged,
        predictions=reconstructed,
        max_abs_probability=worst,
        latest_checks=38720,
        max_abs_latest=independent,
    )
    return result, verified, receipt


def matches(r, **values):
    for k, v in values.items():
        if isinstance(v, (int, np.integer)):
            require(str(v) == r[k], "Count mismatch " + k)
        elif np.isnan(v):
            require(not r[k], "Unidentified quantity " + k)
        else:
            require(
                isclose(float(r[k]), float(v), rel_tol=1.0e-11, abs_tol=1.0e-12), "Mismatch " + k
            )


def precision(y, p):
    # AP as precision at the end of each tied group, weighted by new positives.
    order = np.argsort(-p)
    t = y[order].cumsum()
    unique = np.r_[np.diff(p[order]) != 0, True]
    tp = t[unique]
    n = np.nonzero(unique)[0] + 1
    return np.dot(np.diff(np.r_[0, tp]), tp / n) / t[-1] if t[-1] else np.nan


def grouping(records):
    day = np.array(
        [datetime.fromisoformat(r["target_utc"][:-1]).timetuple().tm_yday for r in records]
    )
    group = (day - 1) // 28
    g = group - group.min()
    n = int(g.max() + 1)
    weights = np.random.Generator(np.random.PCG64(142625)).multinomial(n, [1 / n] * n, size=10000)
    return g, weights


def paired(r, a, b, y, multi, revised, design):
    group, w = design
    k = w.shape[1]
    drop = ~np.isfinite(y)
    same = a == b
    # Difference of squared errors by the factorization, summed by calendar groups.
    gap = np.where(drop, 0, (a - b) * (a + b - 2 * y))
    changed = ~(drop | same)
    n = np.array([((group == j) & ~drop).sum() for j in range(k)])
    errors = np.array([fsum(gap[group == j]) for j in range(k)])
    active = len(set(group[changed]))
    den = (w * n).sum(axis=1)
    valid = den > 0
    ci = (np.nan, np.nan)
    if active > 1 and valid.sum() >= 9500:
        values = (w[valid] * errors).sum(axis=1) / den[valid]
        ci = np.percentile(values, [2.5, 97.5])
    deletion = [fsum(gap[group != j]) / (n.sum() - n[j]) for j in range(k) if n.sum() > n[j]]
    matches(
        r,
        total=len(a),
        scored=n.sum(),
        lost=drop.sum(),
        positives=int(np.nansum(y)),
        multiple=(multi & ~drop).sum(),
        revised=(revised & ~drop).sum(),
        changed=changed.sum(),
        changed_revised=(changed & revised).sum(),
        blocks=k,
        active_blocks=active,
        nonempty_draws=valid.sum(),
        brier_difference=fsum(gap) / n.sum(),
        lower=ci[0],
        upper=ci[1],
        delete_min=min(deletion),
        delete_max=max(deletion),
        sum_revised=fsum(gap[revised]),
        sum_other=fsum(gap[~revised]),
    )


def audit_scores(root, records, observed):
    counts = {}
    cache = {}
    for name, expected in dict(
        coverage=32, scores=448, reliability=4032, alerts=1792, comparisons=512, changes=448
    ).items():
        seen = set()
        for r in read(root / (name + ".csv")):
            k = r["task"], r["period"], r["clock"], int(r.get("cycle", r.get("later")))
            data = records[k]
            if k not in cache:
                p = {m: np.array([float(d[m]) for d in data]) for m in NAMES}
                count = np.array([int(d["available"]) for d in data])
                change = np.array([int(d["revised"]) for d in data]) != 0
                options = ("gfz", "dgd") if k[0] == "D4" else ("science", "edited")
                obs = {
                    source: np.array([observed[k[0], source, d["target_utc"]] for d in data])
                    for source in options
                }
                cache[k] = (p, count, change, obs, grouping(data))
            p, count, change, obs, design = cache[k]
            identity = (
                *k,
                *(
                    r.get(tag)
                    for tag in (
                        "method",
                        "first",
                        "second",
                        "labels",
                        "earlier",
                        "lower" if name == "reliability" else "threshold",
                    )
                ),
            )
            require(identity not in seen, "Duplicate result")
            seen.add(identity)
            if name == "coverage":
                matches(
                    r,
                    scheduled=len(data),
                    available=(count > 0).sum(),
                    multiple=(count > 1).sum(),
                    revised=change.sum(),
                )
                continue
            y = obs[r["labels"]]
            if name in {"comparisons", "changes"}:
                if name == "comparisons":
                    a, b = p[r["first"]], p[r["second"]]
                    require(
                        (r["first"], r["second"])
                        in {(s, "constant") for s in ("history", "tree_history")}
                        | {(s, "raw") for s in ("history", "tree_history")}
                        | {
                            ("timing", "latest"),
                            ("history", "latest"),
                            ("history", "timing"),
                            ("tree_history", "tree_timing"),
                        },
                        "Wrong contrast",
                    )
                else:
                    i = int(r["earlier"])
                    require((k[-1], i) in {(1, 0), (2, 1), (3, 2), (3, 0)}, "Wrong time comparison")
                    a, b = p[r["method"]], cache[(*k[:3], i)][0][r["method"]]
                paired(r, a, b, y, count > 1, change, design)
                continue
            keep = np.isfinite(y)
            z = y[keep]
            q = p[r["method"]][keep]
            if name == "scores":
                v = np.maximum(0.000001, np.minimum(0.999999, q))
                ll = np.where(z == 1, -np.log(v), -np.log(1 - v))
                matches(
                    r,
                    total=len(y),
                    scored=len(z),
                    lost=len(y) - len(z),
                    positives=int(z.sum()),
                    rate=z.mean(),
                    mean=q.mean(),
                    brier=np.dot(q - z, q - z) / len(z),
                    log_loss=ll.mean(),
                    average_precision=precision(z, q),
                )
            elif name == "reliability":
                lo, hi = float(r["lower"]), float(r["upper"])
                limits = [0, 0.01, 0.025, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1]
                require((lo, hi) in zip(limits, limits[1:]), "Wrong bin")
                take = (q >= lo) & ((q < hi) | (hi == 1))
                matches(
                    r,
                    cases=take.sum(),
                    positive=int(z[take].sum()),
                    predicted=fsum(q[take]),
                    mean=q[take].mean() if take.any() else np.nan,
                    observed=z[take].mean() if take.any() else np.nan,
                )
            else:
                rule = float(r["threshold"])
                require(rule in {0.05, 0.10, 0.20, 0.50}, "Wrong alert threshold")
                n = np.bincount((q >= rule).astype(int) + 2 * z.astype(int), minlength=4)
                matches(r, tn=n[0], fp=n[1], fn=n[2], tp=n[3])
        require(len(seen) == expected, "Table completeness " + name)
        counts[name] = len(seen)
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for arg in ("rows", "models", "calibration", "transfer", "tables"):
        p.add_argument(arg, type=Path)
    a = p.parse_args()
    rows, labels, report = check_predictions(a.rows, a.models, a.calibration, a.transfer)
    verified = audit_scores(a.tables, rows, labels)
    print(json.dumps(dict(status="passed", **report, results=verified), allow_nan=False))
