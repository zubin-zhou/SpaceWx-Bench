"""Independent decisions from annual validation cells, block totals and dated files."""

import json
from collections import defaultdict
from math import fsum, sqrt

import numpy as np
from verify_fit import require, rows, tables, versions


def close(a, b):
    return abs(float(a) - float(b)) < 6e-10


def geomagnetic(data, folder, out):
    ax = json.loads((data / "axes.json").read_bytes())["axes"]
    with np.load(data / "losses.npz", allow_pickle=False) as a:
        n = a["n"].sum(1)
        prior = a["subset_n"]
        vals = a["subset_sq"]
        # A second, disjoint partition for deployment losses.
        truth = a["squares"].sum(1)
        require(np.allclose(truth, vals[:, :8].sum(1), rtol=1e-12, atol=1e-10), "loss sums")
    history = {}
    for r in rows(folder / "d2.csv"):
        year = int(r["year"])
        y = year - 1975
        old, new = int(r["old"]), int(r["new"])
        op = r["selector"]
        t = ax["target"].index(r["target"])
        use = [] if op == "scheduled" else [old] if op == "older" else [old, new]
        flags = [
            j
            for j, mask in enumerate(ax["subset"][:8])
            if all(mask[[72, 48, 24].index(i)] == "1" for i in use)
        ]
        idx = [(i - 1975, k) for i in range(year - 6, year - 1) for k in flags]
        require(
            sum(prior[i][k] for i, k in idx) == int(r["validation_keys"])
            and int(r["first"]) == year - 6
            and int(r["last"]) == year - 2,
            "history",
        )
        choices = {}
        for i, alg in enumerate(ax["estimator"][:3]):
            if r["menu"] not in ("all", alg):
                continue
            for stream in ["D", "W"]:
                v = ax["view"].index("h%d_%d%s" % (old, new, stream))
                cost = fsum(vals[l, m, i, v, t] for l, m in idx)
                choices[alg + "_" + stream] = (cost, truth[y, i, v, t])
        best = min(choices, key=lambda j: choices[j][0])
        require(
            best == r["selected"] and abs(float(r["best_sum"]) - choices[best][0]) < 1e-6,
            "D2 choice",
        )
        key = r["old"], r["new"], r["target"], r["menu"], year
        v = history.setdefault(key, {k: (k, x[1]) for k, x in choices.items()})
        require(op not in v, "D2 repeated arm")
        v[op] = best, choices[best][1]
    blocks = list(rows(out / "d2-periods.csv"))
    periods = {
        "1981-2025": range(1981, 2026),
        "1981-96": range(1981, 1997),
        "1997-2025": range(1997, 2026),
        "2026": [2026],
    }
    for r in blocks:
        items = periods[r["period"]]
        group = [history[r["old"], r["new"], r["target"], r["menu"], year] for year in items]
        total = sum(n[y - 1975] for y in items)
        require(
            int(r["keys"]) == total
            and int(r["changes"]) == sum(g["scheduled"][0] != g["complete"][0] for g in group),
            "D2 changes",
        )
        scores = {}
        for key in group[0]:
            cost = fsum(g[key][1] for g in group) / total
            score = cost if r["target"] in ("entry", "occupancy") else sqrt(cost)
            require(close(r[key], score), "D2 future cost")
            scores[key] = score
        require(
            close(r["cost"], scores["scheduled"] - scores["complete"])
            and close(r["older_cost"], scores["older"] - scores["complete"]),
            "D2 differences",
        )
    require(len(history) == 2208 and len(blocks) == 192, "D2 coverage")
    return dict(annual_decisions=len(history) * 3, comparisons=len(blocks))


MENU = "x f half trend direction H H_plus G G_plus".split()
MODES = ("ordinary", "file", "per_lead")


def brute(mat, eligible):
    # Keys grouped by actual document date. At each pair use prefix sums
    # from sorted forgone advantages. The deployed rule can switch by year.
    n = int(eligible.sum())
    budgets = {p: n * p // 100 for p in [0, 1, 5, 10, 25, 100]}
    plain = mat.sum((1, 2))
    values = {}
    for j in range(len(mat)):
        diff = mat[:9] - mat[j]
        select = diff[:, eligible, :]
        for shape, t in [("file", select.sum(2)[:, :, None]), ("per_lead", select)]:
            c = np.maximum(t, 0)
            c.sort(axis=1)
            c = np.concatenate([np.zeros((9, 1), np.int64), c[:, ::-1].sum(2).cumsum(1)], axis=1)
            for p, b in budgets.items():
                values[j, p, shape] = int((plain[j] - plain[:9] + c[:, b]).max())
                values[j, p, "ordinary"] = int(plain[j] - min(plain[:9]))
    return plain, budgets, values


def grid(groups, truth, policies=()):
    n_all = 0
    loss = np.zeros((9 + len(policies), len(groups), 3), np.int64)
    eligible = np.zeros(len(groups), bool)
    for i, group in enumerate(groups):
        for f in group:
            target = f["target"]
            obs = truth[target][0] * 10**10
            j = (int(f["lead"]) - 21) // 24
            loss[:9, i, j] = [abs(obs - int(f[a])) for a in MENU]
            eligible[i] |= f["pair"] == "1"
            for u, path in enumerate(policies):
                loss[9 + u, i, j] = abs(obs - int(f[path[target[:4]]]))
            n_all += 1
    return n_all, int(eligible.sum()), brute(loss, eligible)


def decision(data, forecasts, folder, out):
    information = tables(data)
    truths = information[0]
    db = defaultdict(lambda: defaultdict(list))
    for record in rows(forecasts / "issued.csv"):
        db[record["clock"]][record["decision"]].append(record)
    validation = defaultdict(list)
    for v in rows(folder / "d6.csv"):
        validation[v["clock"], v["feedback"], v["year"]].append(v)
    chosen = defaultdict(dict)
    for (k, source, y), cases in validation.items():
        stamp = f"{int(y) - 1}-12-05T00:00:00Z"
        if source == "DSD":
            keys = truths
        else:
            from datetime import date

            keys = {
                str(date.fromordinal(i)): (v[1], v[0])
                for i, v in versions(data, information, k).items()
            }
        known = {t: v for t, v in keys.items() if v[1] < stamp}
        prior = [g for g in db[k].values() if len(g) == 3 and all(r["target"] in known for r in g)]
        last = max((known[r["target"]][1] for g in prior for r in g), default="")
        n, f, (plain, limits, v) = grid(prior, known)
        for r in cases:
            p = int(r["pct"])
            require(
                last == r["last"] < stamp == r["cut"]
                and int(r["groups"]) == len(prior)
                and f == int(r["files"])
                and limits[p] == int(r["k"]),
                "validation gates",
            )
            costs = [v[i, p, r["criterion"]] for i in range(9)]
            name = MENU[costs.index(min(costs))]
            require(r["selected"] == name, "earlier decision")
            require(
                all(close(r[m], c / (1e10 * n)) if n else r[m] == "" for m, c in zip(MENU, costs)),
                "regret matrix",
            )
            chosen[k, source, p, r["criterion"]][y] = name
    policy = defaultdict(list)
    for row in rows(out / "d6-policies.csv"):
        policy[row["clock"], row["period"]].append(row)
    for (k, period), table in policy.items():
        years = sorted({r["target"][:4] for doc in db[k].values() for r in doc})
        years = years if period == "all" else years[1:] if period == "after_first" else [period]
        crop = [[r for r in g if r["target"][:4] in years] for g in db[k].values()]
        paths = {}
        for r in table:
            if r["method"] != "fixed":
                route = chosen[k, r["feedback"], int(r["pct"]), r["method"]]
                require("/".join(route[y] for y in years) == r["path"], "deployment path")
                paths[r["path"]] = route
        n, f, (plain, limits, v) = grid([g for g in crop if g], truths, list(paths.values()))
        for r in table:
            p = int(r["pct"])
            i = (
                MENU.index(r["path"])
                if r["method"] == "fixed"
                else 9 + list(paths).index(r["path"])
            )
            require(
                n == int(r["scheduled"])
                and f == int(r["files"])
                and limits[p] == int(r["k"])
                and close(plain[i] / n / 1e10, r["mae"])
                and all(close(r[m], v[i, p, m] / n / 1e10) for m in MODES),
                "test policy",
            )
    require(
        sum(map(len, validation.values())) == 504 and sum(map(len, policy.values())) == 1800,
        "Policies",
    )
    return dict(policy_count=504, held_out=1800)
