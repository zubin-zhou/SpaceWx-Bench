"""Compute the locked model comparison from additive summaries only."""

from itertools import combinations
from pathlib import Path
import argparse, csv, hashlib, json, os
import numpy as np

HERE = Path(__file__).resolve().parent
SERVICES = "tree linear attention grud carry tcn itrans".split()
YEARS = (1993, 1994, 1995, 1996, 2022, 2023, 2024, 2025)
TASKS = ["Dst", "Kp", "entry", "presence"]
VIEWS = "ODWBG"
P = 7
R = 10000
DRAWS = 19932025


def need(ok, why):
    if not ok:
        raise ValueError(why)


def read(p):
    return json.loads(p.read_bytes())


def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def data(folder):
    n = np.zeros((8, 14))
    # All methods are represented at prediction level as well as by seed
    # where applicable. G exists for the four newly fitted ones only.
    a = np.full((8, 14, 19, 5, 4), np.nan)
    bad = np.zeros(a.shape[:-1], int)
    costs = np.full((8, 14, 7, 10), np.nan)
    with (folder / "scores.csv").open() as f:
        for y, b, m, k, v, c, h, *ss in list(csv.reader(f))[1:]:
            i, j, l, r = YEARS.index(int(y)), int(b), SERVICES.index(m), VIEWS.index(v)
            if k != "service":
                need(l >= 3, "seed")
                l = 7 + (l - 3) * 3 + ["11", "37", "71"].index(k)
            need(
                0 <= j < 14
                and np.isnan(a[i, j, l, r]).all()
                and n[i, j] in (0, int(c))
                and 0 <= int(h) <= int(c)
                and len(ss) == 4,
                "score keys",
            )
            a[i, j, l, r] = np.asarray(ss, float)
            bad[i, j, l, r] = int(h)
            n[i, j] = int(c)
    need(np.isnan(a[:, :, :3, 4]).all(), "unexpected intervention")
    a[:, :, :3, 4] = 0
    need(
        np.isfinite(a).all()
        and (a >= 0).all()
        and (a[..., 2:] <= n[:, :, None, None, None]).all(),
        "scores",
    )
    with (folder / "delay.csv").open() as f:
        for y, b, m, *ss in list(csv.reader(f))[1:]:
            i, j, l = YEARS.index(int(y)), int(b), SERVICES.index(m)
            need(
                0 <= j < 14 and np.isnan(costs[i, j, l]).all() and len(ss) == 10,
                "delay keys",
            )
            costs[i, j, l] = np.asarray(ss, float)
    need(
        np.isfinite(costs).all()
        and (costs[..., :4] == costs[:, :, :1, :4]).all()
        and (costs[:, :, 0, 0] * 8 == n).all(),
        "matched daily support",
    )
    need(
        (costs[..., 1:4] >= 0).all() and (costs[..., 1:4] <= costs[..., :1]).all(),
        "flag frequency",
    )
    for i, y in enumerate(YEARS):
        need(
            list(n[i]) == [200] + [224] * 12 + [8 * (1 + (y % 4 == 0))],
            "partial blocks",
        )
    return n, a, bad, costs


def weights(span):
    rng = np.random.default_rng(DRAWS + span)
    size = 28 * 14 // span
    ids = rng.integers(size, size=(R, 4, size))
    # index 0 = pooled, 1..4 = years, 5..8 = leave-one-year-out
    top = np.vstack([np.ones(4), np.eye(4), 1 - np.eye(4)])
    mult = (ids[..., None] == np.arange(size)).sum(2)
    return (
        np.vstack((np.repeat(top[:, :, None], 14, 2), np.repeat(mult, span // 28, 2)))
        .reshape(-1, 56)
        .astype("d")
    )


def aggregate(w, n, a):
    t = (w @ a.reshape(56, -1)).reshape((len(w),) + a.shape[2:])
    den = w @ n.reshape(56)
    need((den > 0).all(), "empty sample")
    return t / den.reshape((-1,) + (1,) * (t.ndim - 1))


def summarize(w, n, a, d):
    avg = aggregate(w, n, a)
    avg[..., :2] = np.sqrt(avg[..., :2])
    avg[..., 2:] *= 1000
    # Per-year uniform expectation, keeping observed annual fractions fixed.
    frac = d[:, :, 0, 2:4].sum(1) / d[:, :, 0, 0].sum(1)[:, None]
    select = d[..., 6:].reshape(4, 14, P, 2, 2)
    uniform = d[..., 4:6][:, :, :, None, :] * frac[:, None, None, :, None]
    costs = (
        aggregate(w, d[:, :, 0, 0], np.stack([select, uniform, select - uniform], -1))
        * 1000
    )
    return avg, costs


def comparisons(s, c):
    groups = {}

    def put(g, t, x, y, target, values):
        groups.setdefault(g, {})[(t, x, y, target)] = values

    for i, m in enumerate(SERVICES):
        for k, t in enumerate(TASKS):
            family = "preference" if k >= 2 else "continuous"
            put(family, "D-W", m, "", t, s[:, i, 1, k] - s[:, i, 2, k])
            for v, base in [(1, 0), (2, 0), (3, 0), (3, 1), (3, 2)]:
                put(
                    "updates",
                    VIEWS[base] + "-" + VIEWS[v],
                    m,
                    "",
                    t,
                    s[:, i, base, k] - s[:, i, v, k],
                )
            if k >= 2:
                for j, trig in enumerate(("Dst", "Bz")):
                    put("delay", "excess", m, trig, t, c[:, i, j, k - 2, 2])
            if i >= 3:
                harm = s[:, i, 4, k] - s[:, i, 2, k]
                put("loss", "G-W", m, "", t, harm)
                if i != 3:
                    family = "decay" if k >= 2 else "decay_continuous"
                    put(family, "G", "grud", m, t, s[:, 3, 4, k] - s[:, i, 4, k])
                    put(
                        family,
                        "G-W",
                        "grud",
                        m,
                        t,
                        s[:, 3, 4, k] - s[:, 3, 2, k] - harm,
                    )
    for i, j in combinations(range(P), 2):
        for k, t in enumerate(TASKS):
            for v, fam in [(2, "ranks"), (3, "both")]:
                accuracy = s[:, j, v, k] - s[:, i, v, k]
                gains = accuracy + (s[:, i, 0, k] - s[:, j, 0, k])
                common = (s[:, 0, 0, k] - s[:, i, v, k]) - (
                    s[:, 0, 0, k] - s[:, j, v, k]
                )
                need(np.allclose(common, accuracy, rtol=0, atol=1e-10), "anchor")
                for what, z in [("score", accuracy), ("gain", gains)]:
                    put(fam, what, SERVICES[i], SERVICES[j], t, z)
    need(
        {g: len(a) for g, a in groups.items()}
        == dict(
            preference=14,
            continuous=14,
            updates=140,
            delay=28,
            loss=16,
            decay=12,
            decay_continuous=12,
            ranks=168,
            both=168,
        ),
        "family size",
    )
    return groups


def limits(d):
    x = np.column_stack(list(d.values()))
    sd = x[9:].std(0, ddof=1)
    need((sd > 0).all(), "zero variability")
    critical = np.quantile(np.max(abs((x[9:] - x[0]) / sd), axis=1), 0.95)
    return {
        k: (v[0], v[0] - r, v[0] + r, v[5:9].min(), v[5:9].max(), critical)
        for k, v, r in zip(d, d.values(), sd * critical)
    }


def sep(bands):
    return int(
        all(lo > 0 for _, lo, hi, *_ in bands) or all(hi < 0 for _, lo, hi, *_ in bands)
    )


def analyze(folder):
    n, a, h, d = data(folder)
    out = {
        "scores": [["period", "service", "member", "view", "n", "violations", *TASKS]],
        "delay": [
            [
                "period",
                "service",
                "rule",
                "outcome",
                "days",
                "gaps",
                "late",
                "targeted",
                "uniform",
                "excess",
            ]
        ],
        "bands": [
            [
                "period",
                "family",
                "contrast",
                "first",
                "second",
                "outcome",
                "point",
                "lo28",
                "hi28",
                "lo56",
                "hi56",
                "delete_min",
                "delete_max",
            ]
        ],
        "pairs": [
            [
                "period",
                "view",
                "first",
                "second",
                "outcome",
                "score_adv",
                "gain_adv",
                "opposite",
                "both_separated",
                "robust_opposite",
                "delete_stable",
                "common_anchor_opposite",
            ]
        ],
    }
    for start in [0, 4]:
        sl = slice(start, start + 4)
        period = str(YEARS[start]) + "-" + str(YEARS[start + 3])
        bands = {}
        for span in [28, 56]:
            s, c = summarize(weights(span), n[sl], a[sl, :, :P], d[sl])
            for fam, group in comparisons(s, c).items():
                for key, b in limits(group).items():
                    bands.setdefault((fam, *key), []).append(b)
        for k, (l, r) in bands.items():
            need(
                abs(l[0] - r[0]) < 1e-9 and np.allclose(l[3:5], r[3:5], atol=1e-9),
                "same point",
            )
            out["bands"].append([period, *k, *l[:3], *r[1:3], *l[3:5]])
        for fam, view in [("ranks", "W"), ("both", "B")]:
            for m, p in combinations(SERVICES, 2):
                for t in TASKS:
                    x, y = [bands[fam, b, m, p, t] for b in ["score", "gain"]]
                    opposite = int(x[0][0] * y[0][0] < 0)
                    separated = sep(x) * sep(y)
                    stable = int(
                        all(
                            min(v[0][3] * v[0][0], v[0][4] * v[0][0]) > 0
                            for v in (x, y)
                        )
                    )
                    out["pairs"].append(
                        [
                            period,
                            view,
                            m,
                            p,
                            t,
                            x[0][0],
                            y[0][0],
                            opposite,
                            separated,
                            opposite * separated,
                            stable,
                            0,
                        ]
                    )
        for i, year in enumerate([period, *YEARS[sl]]):
            ix = sl if not i else slice(start + i - 1, start + i)
            q = a[ix].sum((0, 1)) / n[ix].sum()
            q[..., :2] = np.sqrt(q[..., :2])
            q[..., 2:] *= 1000
            counts = h[ix].sum((0, 1))
            for j in range(19):
                m, k = (
                    (SERVICES[j], "service")
                    if j < P
                    else (SERVICES[3 + (j - P) // 3], ["11", "37", "71"][(j - P) % 3])
                )
                for u, v in enumerate(VIEWS[: 4 + int(j >= 3)]):
                    out["scores"].append(
                        [year, m, k, v, int(n[ix].sum()), counts[j, u], *q[j, u]]
                    )
            days, gap, *late = d[ix].sum((0, 1))[0, :4].astype(int)
            for j, m in enumerate(SERVICES):
                for u, flag in enumerate(["Dst", "Bz"]):
                    for b, t in enumerate(TASKS[2:]):
                        out["delay"].append(
                            [year, m, flag, t, days, gap, late[u], *c[i, j, u, b]]
                        )
    return out


def contents(rows):
    def show(x):
        return format(x, ".9f") if isinstance(x, (float, np.floating)) else str(x)

    return "".join(",".join(map(show, r)) + "\n" for r in rows).encode("ascii")


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--data", type=Path, default=HERE / "data")
    p.add_argument(
        "--out",
        type=Path,
        help="fresh output directory, otherwise compare with the supplied results",
    )
    args = p.parse_args()
    if args.out:
        args.out.mkdir()
    for name, rows in analyze(args.data).items():
        body = contents(rows)
        if args.out:
            (args.out / (name + ".csv")).write_bytes(body)
        else:
            need(body == (HERE / "results" / (name + ".csv")).read_bytes(), name)
        print(name, len(rows) - 1, hashlib.sha256(body).hexdigest())


if __name__ == "__main__":
    from threadpoolctl import threadpool_limits

    with threadpool_limits(limits=1):
        main()
