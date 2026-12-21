"""Independent resampling implementation, also keeping block counts fixed by year."""

from collections import defaultdict
from datetime import date
from itertools import groupby
from math import ceil

import numpy as np
from verify_fit import require, rows
from verify_selection import close

B = 10000
S = 10**10


def random_counts(n, seed):
    return np.random.default_rng(seed).multinomial(n, np.full(n, 1.0 / n), B)


def summarize(point, matrix):
    std = np.std(matrix, axis=0, ddof=1)
    good = np.max(matrix, axis=0) - np.min(matrix, axis=0) > 1e-13
    stat = np.abs(matrix[:, good] - point[None, good]) / std[None, good]
    rank = ceil(0.95 * (len(matrix) - 1))
    critical = sorted(np.max(stat, axis=1))[rank]
    return std, good, critical


def compare(ref, point, matrix):
    std, good, q = summarize(point, matrix)
    for j, t in enumerate(ref):
        require(
            close(t["estimate"], point[j])
            and close(t["critical"], q)
            and int(t["active"]) == sum(good)
            and int(t["tests"]) == len(ref),
            "band center",
        )
        if good[j]:
            require(
                close(t["lower"], point[j] - q * std[j])
                and close(t["upper"], point[j] + q * std[j])
                and close(std[j], t["sd"]),
                "studentization",
            )
        else:
            require(t["lower"] == t["upper"] == t["sd"] == "", "inactive band")


def geomag(data, out):
    import json

    axes = json.loads((data / "axes.json").read_bytes())["axes"]
    with np.load(data / "losses.npz", allow_pickle=False) as losses:
        n = losses["n"][6:-1].sum(1)
        a = losses["squares"][6:-1].sum(1)
    picks = {
        (t["year"], t["old"], t["new"], t["target"], t["menu"]): t
        for t in rows(out / "d2-years.csv")
    }
    total = 0
    for width in (1, 2):
        count = ceil(45 / width)
        w = random_counts(count, 54200 + width)[:, np.arange(45) // width]
        draws = np.vstack([np.ones(45, dtype=int), w])
        den = draws @ n
        for name in ("gate", "fixed"):
            targets = list(rows(out / f"d2-{name}{width}.csv"))
            simulation = []
            for r in targets:
                j = axes["target"].index(r["target"])

                def estimate(s):
                    x = []
                    for i in range(45):
                        f = picks[(str(i + 1981), r["old"], r["new"], r["target"], r["menu"])]
                        m, p = f.get("pick_" + s, s).split("_")
                        v = axes["view"].index("h" + r["old"] + "_" + r["new"] + p)
                        x.append(a[i, axes["estimator"].index(m), v, j])
                    score = (draws @ np.array(x)) / den
                    return np.sqrt(score) if j <= 1 else score

                simulation.append(estimate(r["left"]) - estimate(r["right"]))
            sim = np.column_stack(simulation)
            compare(targets, sim[0], sim[1:])
            total += len(targets)
    return total


def arrays(items, width):
    groups = defaultdict(list)
    by = defaultdict(list)
    for v in items:
        by[v["decision"]].append(v)
    labels = [
        "H-to-H_plus",
        "G-to-G_plus",
        "x-to-f",
        "x-to-half",
        "x-to-H_plus",
        "x-to-G_plus",
        "x-to-direction",
    ]
    for day, g in sorted(by.items()):
        yy = day[:4]
        ix = (date.fromisoformat(day) - date(int(yy), 1, 1)).days // width
        row = [len(g)]
        for h, label in enumerate(labels):
            m, n = label.split("-to-")
            terms = [r["loss"][m] - r["loss"][n] for r in g]
            half = (sum(map(abs, terms)) - abs(sum(terms))) // 2
            row.extend((sum(terms), half))
        for pct in (1, 5, 10, 25, 100):
            for t in (0, 1, 2, 5, 10, 20, 40):
                row.append(min(row[1], S * t) - (S // 100) * pct * t * int(bool(g[0]["doc"])))
        groups[yy, ix].append(row)
    indices = list(groups)
    return indices, np.array([np.asarray(block, np.int64).sum(0) for block in groups.values()])


def radio(inputs, out, save_rows):
    total = 0
    for w in (28, 56):
        raw = {k: arrays(v, w) for k, v in inputs.items()}
        for fixed in (False, True):
            values = defaultdict(list)
            for k in ("recent", "printed", "earlier"):
                ix, blocks = raw[k]
                seed = 72100 + w + 100 * int(k == "earlier")
                if fixed:
                    counts = [len(list(run)) for y, run in groupby(ix, lambda a: a[0])]
                    weights = np.column_stack(
                        [random_counts(n, seed + 2000 + 100 * i) for i, n in enumerate(counts)]
                    )
                else:
                    weights = random_counts(len(ix), seed)
                draws = np.vstack([np.ones(len(ix), dtype=int), weights]).astype(float)
                totals = draws @ blocks.astype(float)
                sim = totals[:, 1:] / (totals[:, :1] * S)
                values["gains"].append(sim[:, :14])
                values["certificate"].append(sim[:, 14:])
            for label in ("gains", "certificate"):
                ref = list(rows(out / f"{label}-{w}.csv"))
                x = np.column_stack(values[label])
                if not fixed:
                    compare(ref, x[0], x[1:])
                    total += len(ref)
                    continue
                sd, active, q = summarize(x[0], x[1:])
                for i, t in enumerate(ref):
                    require(close(t["estimate"], x[0, i]), "unchanged estimand")

                    def pretty(y):
                        return f"{y:.9f}"

                    t.update(
                        sd=pretty(sd[i]) if active[i] else "",
                        active=int(sum(active)),
                        critical=pretty(q),
                        lower=pretty(x[0, i] - q * sd[i]) if active[i] else "",
                        upper=pretty(x[0, i] + q * sd[i]) if active[i] else "",
                    )
                save_rows(out / f"within-{label}-{w}.csv", ref)
    return total


def anonymous(db, out):
    # Dynamic program allocates k across months. The local curve for exactly
    # j selected files is the sum of j largest signed values in every column.
    month = {}
    for v in rows(out / "month.csv"):
        month.setdefault((v["clock"], v["change"]), []).append(v)
    for (clock, change), table in month.items():
        docs = defaultdict(list)
        for row in db[clock]:
            if row["doc"]:
                docs[row["decision"]].append(row)
        a, b = change.split("-to-")
        period = defaultdict(list)
        for d, g in docs.items():
            if len(g) == 3:
                period[d[:7]].append(
                    [x["loss"][a] - x["loss"][b] for x in sorted(g, key=lambda row: row["ix"])]
                )
        n = sum(map(len, period.values()))
        best = np.array([0], np.int64)
        total = 0
        for decisions in period.values():
            lines = np.sort(np.asarray(decisions), axis=0)[::-1, :]
            gains = np.r_[0, lines.sum(1).cumsum()]
            total += int(gains[-1])
            next = np.full(len(best) + len(decisions), -(2**62), np.int64)
            for j, v in enumerate(gains):
                next[j : j + len(best)] = np.maximum(next[j : j + len(best)], best + v)
            best = next
        worst = total - np.maximum.accumulate(best)
        require(
            len(worst) == len(table) == n + 1
            and all(close(v["anonymous"], x / (3 * n * S)) for x, v in zip(worst, table)),
            "monthly coupling",
        )
    return sum(map(len, month.values()))
