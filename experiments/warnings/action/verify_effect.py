"""Re-evaluate the stress curves from flat predictions, using threshold duality.
All references to the retained archive are through its plain, numeric fields.
"""

import json
from collections import defaultdict
from fractions import Fraction
from math import ceil

import numpy as np
from verify_fit import require, rows, tables
from verify_selection import close

R = ("file", "same_roster", "per_lead")
S = 10**10


def bucket(vals, n):
    # kth descending positive value lambda. Ties need no tie-break:
    # k*lambda + sum max(0, x_i-lambda) = sum k largest positive x_i.
    if not n:
        return np.zeros(1, dtype=np.int64)
    data = np.maximum(0, np.asarray(vals, np.int64))
    x, count = np.unique(data, return_counts=True)
    count = np.r_[count, np.zeros(1, np.int64)]
    start = count.cumsum()[:-1]
    below = (count[:-1] * x).cumsum()
    above = below[-1] - below
    j = np.searchsorted(start, np.arange(n, 0, -1))
    k = np.arange(1, n + 1)
    return np.r_[0, above[j] + (k - (n - start[j])) * x[j]]


def test_curve(v):
    if len(v) == 0:
        return {s: np.zeros(1, np.int64) for s in R}
    gains = np.asarray(v, np.int64)
    n = len(gains)
    pos = np.maximum(gains, 0)
    main = bucket(gains.sum(1), n)
    byuse = bucket(pos.sum(1), n)
    other = sum(bucket(t, n) for t in gains.T)
    return dict(zip(R, (gains.sum() - r for r in (main, byuse, other))))


def ready(data, forecasts):
    observed = tables(data)[0]
    by = defaultdict(list)
    for row in rows(forecasts / "issued.csv"):
        y = observed[row["target"]][0] * S
        row["loss"] = {
            a: abs(int(row[a]) - y)
            for a in "H H_plus P P_plus G G_plus Q Q_plus x f half direction".split()
        }
        row["ix"] = {"21": 0, "45": 1, "69": 2}[row["lead"]]
        by[row["clock"]].append(row)
    return by


def check_curves(inputs, out):
    cache = {}
    records = {}
    for r in rows(out / "gains.csv"):
        key = (r["clock"], r["axis"], r["value"])
        k, a, s = key
        if key not in records:
            d = inputs[k]
            if a in ("year", "omit_year"):
                d = [v for v in d if v["target"].startswith(s) == (a == "year")]
            if a == "flux":

                def level(q):
                    return (
                        "missing"
                        if q["pair"] == "0"
                        else "below100"
                        if int(q["x"]) < 100 * S
                        else "100-149"
                        if int(q["x"]) < 150 * S
                        else "150+"
                    )

                d = [v for v in d if level(v) == s]
            if a == "omit_high":
                pts = {q["doc"]: int(q["x"]) for q in d if q["doc"]}
                require(
                    sorted(pts.values())[-ceil(len(pts) * 0.01)] == int(s) * S, "top percentile"
                )
                d = [v for v in d if not v["doc"] or int(v["x"]) < int(s) * S]
            groups = defaultdict(list)
            for v in d:
                groups[v["decision"]].append(v)
            if a == "remove":
                groups = {k: g for k, g in groups.items() if len(g) == 3 and g[0]["doc"]}
            records[key] = groups
        grouped = records[key]
        n = sum(len(g) for g in grouped.values())
        left, right = r["change"].split("-to-")
        file = []
        for g in grouped.values():
            if g[0]["pair"] == "0":
                require(all(x["loss"][left] == x["loss"][right] for x in g), "backup loss")
                continue
            z = [0] * 3
            for x in g:
                z[x["ix"]] = x["loss"][left] - x["loss"][right]
            file.append(z)
        result = test_curve(file)
        den = S * n
        require(
            len(file) == int(r["files"]) and n == int(r["keys"]) and len(grouped) == int(r["days"]),
            "curve denominator",
        )
        require(int(r["mixed"]) == sum(min(g) < 0 < max(g) for g in file), "mixed")
        v = result["file"]
        require(
            close(v[0] / den, r["nominal"])
            and close((v[-1] - result["per_lead"][-1]) / den, r["gap"]),
            "nominal or gap",
        )
        for rule, seq in result.items():
            require(
                close(seq[-1] / den, r[rule + "_worst"])
                and (str(int((seq > 0).sum())) if min(seq) <= 0 else "") == r[rule + "_erase"]
                and (str(int((seq >= 0).sum())) if min(seq) < 0 else "") == r[rule + "_reverse"],
                ("sign boundary", key, rule, r["change"]),
            )
        cache[key + (r["change"],)] = (den, result)
    count = 0
    for r in rows(out / "curves.csv"):
        den, table = cache[r["clock"], r["axis"], r["value"], r["change"]]
        require(all(close(r[k], table[k][int(r["k"])] / den) for k in table), "curve")
        count += 1
    for r in rows(out / "leave-block.csv"):
        take = [
            v for v in inputs[r["clock"]] if not r["drop_first"] <= v["decision"] <= r["drop_last"]
        ]
        file = defaultdict(lambda: [0] * 3)
        for v in take:
            if v["doc"]:
                file[v["doc"]][v["ix"]] = v["loss"]["H"] - v["loss"]["H_plus"]
        c = test_curve(list(file.values()))
        require(
            len(take) == int(r["keys"])
            and all(int(r[rule + "_erase"]) == int((c[rule] > 0).sum()) for rule in R),
            "block deletion",
        )
    return dict(
        aggregates=len(cache),
        frontier_positions=count,
        omissions=sum(1 for _ in rows(out / "leave-block.csv")),
    )


def check_ten(data, inputs, out):
    proofs = json.loads((data / "duration.json").read_bytes())
    order = "H21 H45 H69 P21 P45 G21 G45 G69 Q21 Q45".split()
    for r in rows(out / "all-ten.csv"):
        k = r["clock"]
        y = r["year"]
        cert = proofs.pop(k + "_" + y + "_" + r["scale"])
        by = defaultdict(lambda: [0] * 10)
        n = 0
        for item in inputs[k]:
            if y != "all" and not item["target"].startswith(y):
                continue
            n += 1
            if item["pair"] == "0":
                continue
            f = item["decision"].replace("-", "") + "RSGA-" + item["doc"][:16]
            for j, name in enumerate(order):
                if name[1:] == item["lead"]:
                    v = name[0]
                    by[f][j] = item["loss"][v + "_plus"] - item["loss"][v]
        for_late = cert["files"]
        require(len(set(for_late)) == len(for_late) and set(for_late) <= set(by), "witness")
        price = cert["weights"]
        scale = (
            [-sum(c) for c in zip(*by.values())]
            if r["scale"] == "relative"
            else [S * (n // 3)] * 10
        )
        require(min(price) >= 0 and min(scale) > 0 and len(price) == 10, "positive scale")
        a = np.array(list(by.values()), dtype=object)
        upper = Fraction(
            np.maximum(a @ np.asarray(price, dtype=object), 0).sum(),
            sum(x * b for x, b in zip(price, scale)),
        )
        top = min(Fraction(num, den) for num, den in zip(np.maximum(a, 0).sum(0), scale))
        for f in for_late:
            del by[f]
        lower = min(Fraction(sum(col), den) for col, den in zip(zip(*by.values()), scale))
        require(
            lower <= min(upper, top)
            and close(r["separate"], top)
            and close(r["attained"], lower)
            and close(r["ceiling"], min(upper, top)),
            "ten bounds",
        )
    require(not proofs, "proof roster")
    return 34


def confirmations(data, inputs, out):
    digests = list(rows(data / "digests.csv"))
    direct = [r for r in rows(data / "captures.csv") if r["near"] == "1"]
    by = set()
    for r in direct:
        candidates = [v for v in digests if v["cdx_digest"] == r["digest"]]
        require(
            len(candidates) == 1 and r["direct_sha256"] == candidates[0]["endpoint_sha256"],
            "raw crosswalk",
        )
        if r["product"] == "sgarf":
            require(
                r["stamp"][:10].replace("-", "") == candidates[0]["member"][:8]
                and r["stamp"][11:13] == "22",
                "near day",
            )
            by.add(candidates[0]["original_sha256"])
    for r in rows(out / "confirmation.csv"):
        a, b = r["change"].split("-to-")
        weights = defaultdict(int)
        for v in inputs[r["clock"]]:
            if v["doc"]:
                weights[v["doc"]] += v["loss"][a] - v["loss"][b]
        # Alternative expression: start at the nominal gain and subtract
        # every positive unconfirmed contribution.
        known = set(weights) & by
        rest = sorted((p for k, p in weights.items() if p > 0 and k not in known), reverse=True)
        allgain = sum(weights.values())
        v = allgain - sum(rest)
        require(
            close(r["lowest_assuming"], v / (S * int(r["keys"])))
            and len(known) == int(r["by_cut"]),
            "pinned dates",
        )
        for key, f in [
            ("min_confirmations", sorted((z for z in weights.values() if z > 0), reverse=True)),
            ("additional_needed", rest),
        ]:
            if r[key] == "":
                require(allgain <= 0, "unattainable")
                continue
            q = int(r[key])
            require(
                allgain > sum(f[q:]) and (q == 0 or allgain <= sum(f[q - 1 :])),
                "minimal confirmation",
            )
    return len(direct)
