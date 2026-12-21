"""Future-calendar costs of the sealed choices. A positive cost favors the comparator."""

import json
from itertools import product

import numpy as np
from bands import simultaneous, weights
from choose import (
    ARMS,
    MENUS,
    NAMES,
    PAIRS,
    PCT,
    TASKS,
    YEAR,
    d2,
    issued,
    load_years,
    risks,
)
from common import SETS, SPAN, digest, money, need, read, write
from fit import BASE, LEVEL, labels


def choices(folder, key):
    need(
        json.loads((folder / "frozen.json").read_bytes())[key] == digest(folder / (key + ".csv")),
        "Selection changed",
    )
    return read(folder / (key + ".csv"))


def score(q, j):
    return np.sqrt(q) if j < 2 else q


def loss(data, folder, out):
    # All rows outside the 2026 suffix contribute to the main paired family.
    state = load_years(data)
    methods = {
        (
            int(r["old"]),
            int(r["new"]),
            int(r["year"]),
            r["target"],
            r["menu"],
            r["selector"],
        ): NAMES.index(r["selected"])
        for r in choices(folder, "d2")
    }
    n = state[1][6:, :].sum(1)
    cal = np.array(YEAR)
    k = np.arange(len(cal))
    yearly = []
    periods = []
    frames = [("1981-2025", k[:-1]), ("1981-96", k[:16]), ("1997-2025", k[16:-1]), ("2026", k[-1:])]
    table = []
    for (old, new), j, menu in product(PAIRS, range(4), MENUS):
        tag = dict(old=old, new=new, target=TASKS[j], menu=menu)
        fixed = d2(state, (old, new))["scheduled"][1][6:, :, j]
        ix = {a: np.array([methods[old, new, y, TASKS[j], menu, a] for y in YEAR]) for a in ARMS}
        q = {a: fixed[k, pick] for a, pick in ix.items()}
        options = {NAMES[i]: fixed[:, i] for i in MENUS[menu]}
        for i, y in enumerate(YEAR):
            yearly.append(
                dict(
                    **tag,
                    year=y,
                    keys=n[i],
                    **{"pick_" + a: NAMES[v[i]] for a, v in ix.items()},
                    **{a: money(score(v[i] / n[i], j)) for a, v in {**q, **options}.items()},
                )
            )
        for title, s in frames:
            total = n[s].sum()
            a = {d: score(v[s].sum() / total, j) for d, v in {**q, **options}.items()}
            best = min(options, key=a.get)
            periods.append(
                dict(
                    **tag,
                    period=title,
                    keys=total,
                    years=len(s),
                    changes=int((ix["scheduled"][s] != ix["complete"][s]).sum()),
                    older_changes=int((ix["older"][s] != ix["complete"][s]).sum()),
                    scheduled=money(a["scheduled"]),
                    complete=money(a["complete"]),
                    older=money(a["older"]),
                    cost=money(a["scheduled"] - a["complete"]),
                    older_cost=money(a["older"] - a["complete"]),
                    best_fixed=best,
                    best=money(a[best]),
                    versus_best=money(a["scheduled"] - a[best]),
                    **{m: money(a[m]) if m in options else "" for m in NAMES},
                )
            )
        table.append((tag, j, q, options))
    write(out / "d2-periods.csv", periods)
    # Same columns for restricted and full menus.
    for row in yearly:
        for a in NAMES:
            row.setdefault(a, "")
    write(out / "d2-years.csv", ({**{a: x[a] for a in yearly[0]}} for x in yearly))
    for width in (1, 2):
        idx = np.arange(0, len(cal) - 1, width)
        w = weights(len(idx), 54200 + width)

        def agg(x):
            return w @ np.add.reduceat(x[:-1], idx)

        den = agg(n)
        for kind in ("gate", "fixed"):
            tags, ptr, draws = [], [], []
            for tag, j, q, options in table:
                if kind == "gate":
                    pairs = [("scheduled", "complete"), ("older", "complete")]
                elif tag["menu"] == "all":
                    pairs = [("scheduled", t) for t in options]
                else:
                    continue
                scores = {**q, **options}
                for a, b in pairs:
                    tags.append(dict(**tag, left=a, right=b))
                    v = scores[a]
                    z = scores[b]
                    ptr.append(
                        score(v[:-1].sum() / n[:-1].sum(), j)
                        - score(z[:-1].sum() / n[:-1].sum(), j)
                    )
                    draws.append(score(agg(v) / den, j) - score(agg(z) / den, j))
            need(len(tags) == (96 if kind == "gate" else 72), "D2 family")
            simultaneous(out, "d2-" + kind, width, tags, ptr, draws)


def service(data, forecasts, folder, out):
    truth = labels(data)
    tab = issued(forecasts)
    selected = {}
    for r in choices(folder, "d6"):
        key = r["clock"], r["feedback"], int(r["pct"]), r["criterion"]
        selected.setdefault(key, {})[int(r["year"])] = BASE.index(r["selected"])
    rows = []
    for kind in SETS:
        _, y0, end = SPAN[kind]
        years = list(range(y0, int(end[:4]) + 1))
        groups = tab[kind]
        for period in ["all", "after_first"] + years:
            include = (
                years if period == "all" else years[1:] if period == "after_first" else [period]
            )
            pack = {
                d: {h: r for h, r in doc.items() if int(r["target"][:4]) in include}
                for d, doc in groups.items()
            }
            pack = {d: doc for d, doc in pack.items() if doc}
            # Policies with identical forecast paths are evaluated just once.
            keys = [k for k in selected if k[0] == kind]
            used = {}
            for k in keys:
                path = tuple(selected[k][y] for y in include)
                used[path] = dict(zip(include, path))
            n, count, actual, err = risks(pack, truth, used)
            offset = {path: i + len(BASE) for i, path in enumerate(used)}

            def result(source, p, method, i, path):
                return dict(
                    clock=kind,
                    period=period,
                    feedback=source,
                    pct=p,
                    k=count * p // 100,
                    files=count,
                    scheduled=n,
                    method=method,
                    path=path,
                    mae=money(actual[i], n * LEVEL),
                    ordinary=money(err["ordinary"][p][i], n * LEVEL),
                    file=money(err["file"][p][i], n * LEVEL),
                    per_lead=money(err["per_lead"][p][i], n * LEVEL),
                )

            for k in keys:
                _, source, p, method = k
                path = tuple(selected[k][y] for y in include)
                rows.append(
                    result(source, p, method, offset[path], "/".join(BASE[i] for i in path))
                )
            for p in PCT:
                for i, name in enumerate(BASE):
                    rows.append(result("fixed", p, "fixed", i, name))
    write(out / "d6-policies.csv", rows)
