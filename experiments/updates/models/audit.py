"""Second replay. Draw block indices directly, derive contrasts from their row keys."""

import numpy as np
import csv, hashlib, json
from pathlib import Path
from threadpoolctl import threadpool_limits

ROOT = Path(__file__).resolve().parent


def need(ok):
    if not ok:
        raise ValueError("validation failed")


def rows(folder, k):
    with (ROOT / folder / (k + ".csv")).open() as f:
        return list(csv.DictReader(f))


def close(a, b):
    np.testing.assert_allclose(
        np.array(a, float), np.array(b, float), atol=8e-10, rtol=1e-11
    )


def audit():
    tasks = ["Dst", "Kp", "entry", "presence"]
    methods = ["grud", "carry", "tcn", "itrans", "linear", "tree", "attention"]
    trigger = ["Dst", "Bz"]
    metrics = rows("results", "scores")
    pairs = rows("results", "pairs")
    prices = rows("results", "delay")
    bands = rows("results", "bands")
    need([len(t) for t in [metrics, pairs, prices, bands]] == [920, 336, 280, 1144])
    a = rows("data", "scores")
    b = rows("data", "delay")
    index = {
        (r["year"], r["service"], r["view"], r["member"], int(r["block"])): [
            float(r[k]) for k in ["n", "violations", *tasks]
        ]
        for r in a
    }
    d = {
        (r["year"], r["service"], int(r["block"])): [
            float(r[k])
            for k in (
                "days",
                "gaps",
                "dst",
                "bz",
                "allE",
                "allP",
                "dstE",
                "dstP",
                "bzE",
                "bzP",
            )
        ]
        for r in b
    }
    need(len(index) == len(a) == 10304 and len(d) == len(b) == 784)
    modelkeys = [
        (m, v, k)
        for m in methods
        for v in ("ODWBG" if m in methods[:4] else "ODWB")
        for k in (["service", "11", "37", "71"] if m in methods[:4] else ["service"])
    ]
    for first in [1993, 2022]:
        years = [str(y) for y in range(first, first + 4)]
        label = years[0] + "-" + years[-1]
        annual = {}
        for y in years:
            for m, v, k in modelkeys:
                raw = np.array([index[y, m, v, k, j] for j in range(14)])
                annual[y, m, v, k] = raw
        for r in metrics:
            if r["period"] not in years + [label]:
                continue
            allrows = [
                annual[y, r["service"], r["view"], r["member"]]
                for y in years
                if r["period"] in (y, label)
            ]
            n, h, *ss = np.vstack(allrows).sum(0)
            close(
                [r[k] for k in ("n", "violations", *tasks)],
                [n, h, *np.sqrt(np.array(ss[:2]) / n), *(np.array(ss[2:]) * 1000 / n)],
            )
        daily = {}
        for m in methods:
            for y in years:
                z = np.array([d[y, m, j] for j in range(14)])
                rate = z[:, 2:4].sum(0) / z[:, 0].sum()
                target = z[:, 6:].reshape(14, 2, 2)
                uniform = rate[None, :, None] * z[:, None, 4:6]
                daily[y, m] = (z[:, :4], target, uniform)
        for r in prices:
            if r["period"] not in years + [label]:
                continue
            i = trigger.index(r["rule"])
            j = tasks.index(r["outcome"]) - 2
            raw, tar, uni = [
                np.vstack(x)
                for x in zip(
                    *(
                        daily[y, r["service"]]
                        for y in years
                        if r["period"] in (y, label)
                    )
                )
            ]
            days, gaps, *late = raw.sum(0)
            t, u = [z.sum(0)[i, j] * 1000 / days for z in (tar, uni)]
            close(
                [
                    r[k]
                    for k in ("days", "gaps", "late", "targeted", "uniform", "excess")
                ],
                [days, gaps, late[i], t, u, t - u],
            )
        subset = [r for r in bands if r["period"] == label]
        idx = {
            (r["family"], r["contrast"], r["first"], r["second"], r["outcome"]): r
            for r in subset
        }
        need(len(idx) == len(subset) == 572)
        for r in pairs:
            if r["period"] != label:
                continue
            q = [
                idx[
                    (
                        "ranks" if r["view"] == "W" else "both",
                        key,
                        r["first"],
                        r["second"],
                        r["outcome"],
                    )
                ]
                for key in ["score", "gain"]
            ]
            ok = int(
                all(
                    float(z["lo" + p]) * float(z["hi" + p]) > 0
                    for z in q
                    for p in ["28", "56"]
                )
            )
            opp = int(float(q[0]["point"]) * float(q[1]["point"]) < 0)
            stable = int(
                all(
                    float(z["delete_min"]) * float(z["point"]) > 0
                    and float(z["delete_max"]) * float(z["point"]) > 0
                    for z in q
                )
            )
            close(
                [
                    r[k]
                    for k in [
                        "score_adv",
                        "gain_adv",
                        "opposite",
                        "both_separated",
                        "robust_opposite",
                        "delete_stable",
                        "common_anchor_opposite",
                    ]
                ],
                [q[0]["point"], q[1]["point"], opp, ok, ok * opp, stable, 0],
            )
        for length in [28, 56]:
            span = length // 28
            n = 14 // span
            draws = np.random.default_rng(19932025 + length).integers(
                n, size=(10000, 4, n)
            )
            take = (draws + np.arange(4)[None, :, None] * n).reshape(10000, -1)

            def sums(x):
                a = x.reshape(4 * n, span, -1).sum(1)
                full = a.sum(0)
                return np.vstack(
                    [full, full - a.reshape(4, n, -1).sum(1), a[take].sum(1)]
                )

            val = {}
            delay = {}
            for m in methods:
                for v in "ODWBG" if m in methods[:4] else "ODWB":
                    z = sums(np.vstack([annual[y, m, v, "service"] for y in years]))
                    for t, measure in enumerate(tasks):
                        avg = z[:, 2 + t] / z[:, 0]
                        val[m, v, measure] = np.sqrt(avg) if t < 2 else 1000 * avg
                z = sums(np.vstack([daily[y, m][0] for y in years]))
                inc = sums(np.vstack([daily[y, m][1] for y in years])) - sums(
                    np.vstack([daily[y, m][2] for y in years])
                )
                for i, key in enumerate(trigger):
                    for j, t in enumerate(tasks[2:]):
                        delay[m, key, t] = 1000 * inc[:, 2 * i + j] / z[:, 0]
            for fam in sorted({r["family"] for r in subset}):
                cols = []
                check = []
                for (g, key, m, k, t), r in idx.items():
                    if fam != g:
                        continue

                    def diff(model, v):
                        return (
                            val[model, v[0], t] - val[model, v[-1], t]
                            if "-" in v
                            else val[model, v, t]
                        )

                    if key == "excess":
                        x = delay[m, k, t]
                    elif key in ("score", "gain"):
                        v = "W" if fam == "ranks" else "B"
                        x = (
                            diff(k, v) - diff(m, v)
                            if key == "score"
                            else diff(m, "O-" + v) - diff(k, "O-" + v)
                        )
                    else:
                        x = diff(m, key) - (diff(k, key) if k else 0)
                    cols.append(x)
                    check.append(
                        [
                            r[j]
                            for j in (
                                "point",
                                "lo" + str(length),
                                "hi" + str(length),
                                "delete_min",
                                "delete_max",
                            )
                        ]
                    )
                z = np.array(cols)
                sd = np.std(z[:, 5:], axis=1)
                critical = np.percentile(
                    (np.abs(z[:, 5:] - z[:, :1]) / sd[:, None]).max(0), 95
                )
                close(
                    check,
                    np.array(
                        [
                            z[:, 0],
                            z[:, 0] - sd * critical,
                            z[:, 0] + sd * critical,
                            z[:, 1:5].min(1),
                            z[:, 1:5].max(1),
                        ]
                    ).T,
                )
    print(
        "Independent verification passed: 920 scores, 280 delay comparisons, 336 pairs and 1,144 contrasts under both block lengths."
    )


if __name__ == "__main__":
    with threadpool_limits(limits=1):
        audit()
