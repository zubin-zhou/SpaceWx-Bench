"""Exploratory resolution of issue vintages and minimum useful improvements."""

from collections import defaultdict
from fractions import Fraction
from itertools import product
from zipfile import ZipFile

from forecast import at, by_origin, inputs, make, pool, schedule
from quick import RATES
from wxio import (
    CREDIT,
    HERE,
    PAIRS,
    PANELS,
    archive,
    check,
    data_rows,
    dump,
    put,
    ratio,
    sha,
)


def alternatives(root):
    """Issue all eligible split-product versions on the sealed prior history, without targets."""
    check(
        sha((HERE / "RESOLUTION.md").read_bytes())
        == "9132a94958106bd4232f4bec454ccfc8ac21ae4ace5df59dbb1472ea78b3f452",
        "diagnostic scope",
    )
    groups = by_origin(inputs())
    use = defaultdict(list)
    ledger, _ = pool(groups, "N24", "base")
    for row in schedule("N24", "base", ledger):
        use[row["day"]].append(row)
    check(len(use) == 1006, "daily schedule")

    def editions(group, d):
        for r in groups[group].get(d, []):
            upper = max(r["stamp"], r["second"])
            check(
                r["stamp"][:10] == r["second"][:10] == str(d)
                and r["status"] == "ready"
                and upper <= at("N24", "base", d),
                "admission",
            )
            yield r

    candidates = []
    from datetime import date

    for d, rows in sorted(use.items()):
        day = date.fromisoformat(d)
        for obs, forecasts in product(editions("3HRCON", day), editions("DAYPRE", day)):
            x = int(obs["x"])
            future = [int(forecasts[f"f{i}"]) for i in (1, 2, 3)]
            lowest = min([x] + future)
            for r in rows:
                predictions = make(x, future[r["step"] - 1], r["prior"] or None, r["backup"])
                candidates.append(
                    dict(
                        day=d,
                        target=r["target"],
                        step=r["step"],
                        obs=obs["key"],
                        pred=forecasts["key"],
                        minimum=lowest,
                        **predictions,
                    )
                )
    from wxio import table

    result = archive(
        root / "editions.zip",
        {"choices.csv": table(candidates), "CREDIT.txt": (CREDIT + "\n").encode()},
    )
    dump(root / "editions.json", result)
    return result


def bounds(folder, candidates, payload, y):
    from forecast import read_panel

    cases = defaultdict(lambda: defaultdict(list))
    for r in candidates:
        cases[r["day"]][r["obs"], r["pred"]].append(r)
    results, audit = [], []
    base = list(read_panel(payload["N24-base.csv"]))
    source = {r["day"] for r in base if r["active"]}
    check(len(base) == 3012, "expected calendar")
    for screen, minimum in (("last", 0), ("nonzero", 1), ("floor40", 40)):
        opts = {
            d: {k: v for k, v in items.items() if int(v[0]["minimum"]) >= minimum}
            for d, items in cases.items()
        }
        opts = {d: v for d, v in opts.items() if v}
        for pair, (a, b) in PAIRS.items():

            def value(r):
                obs = y[r["target"]]
                return abs(obs - int(r[a])) - abs(obs - int(r[b]))

            daily = {}
            for d, items in sorted(opts.items()):
                v = {k: tuple(value(r) for r in rows) for k, rows in items.items()}
                joint = {k: sum(scores) for k, scores in v.items()}
                u = min(joint, key=joint.get)
                w = max(joint, key=joint.get)
                relaxed = list(zip(*v.values(), strict=True))
                scores = (joint[u], joint[w], sum(map(min, relaxed)), sum(map(max, relaxed)))
                daily[d] = scores
                if len(items) > 1:
                    audit.append(
                        dict(
                            screen=screen,
                            pair=pair,
                            day=d,
                            common=int(d in source),
                            pairs=len(items),
                            low_obs=u[0],
                            low_vector=u[1],
                            high_obs=w[0],
                            high_vector=w[1],
                            min2=scores[0],
                            max2=scores[1],
                        )
                    )
            for label, selected in [
                ("calendar", base),
                ("common", [r for r in base if r["active"] and r["day"] in opts]),
            ]:
                days = {r["day"] for r in selected}
                data = [daily.get(k, (0, 0, 0, 0)) for k in days]
                low, high, relaxed_low, relaxed_high = [sum(x) for x in zip(*data, strict=True)]
                baseline = sum(map(value, selected))
                check(relaxed_low <= low <= high <= relaxed_high, "nested versions")
                n = 2 * len(selected)
                results.append(
                    dict(
                        screen=screen,
                        pair=pair,
                        scope=label,
                        uses=len(selected),
                        days=len(days),
                        available=len(days & opts.keys()),
                        multiple=sum(len(opts.get(d, {})) > 1 for d in days),
                        different=sum(v[0] != v[1] for v in data),
                        rsga2=baseline,
                        lowest2=low,
                        highest2=high,
                        relaxed_lo2=relaxed_low,
                        relaxed_hi2=relaxed_high,
                        rsga=ratio(baseline, n),
                        lowest=ratio(low, n),
                        highest=ratio(high, n),
                        width=ratio(high - low, n),
                        change_lo=ratio(low - baseline, n),
                        change_hi=ratio(high - baseline, n),
                    )
                )
    put(folder / "editions.csv", results)
    put(folder / "version_choices.csv", audit)


def resolution(folder):
    output, rates = [], []
    with ZipFile(folder / "curves.zip") as z:
        for pair in PAIRS:
            intervals = []
            for p in PANELS:
                data = data_rows(z.read(f"{p}/{pair}/complete.csv"))
                files = len(data) - 1

                def column(name):
                    return [int(r[name + "_gain2"]) for r in data]

                real, anon, extra = map(column, ["file", "month", "month_x"])
                diffs = [max(0, a) - max(0, b) for a, b in zip(real, anon, strict=True)]
                refined = [max(0, a) - max(0, b) for a, b in zip(real, extra, strict=True)]
                lo, hi = (next(j for j, v in enumerate(c) if v <= 0) for c in [anon, real])
                intervals.append((Fraction(lo, files), Fraction(hi, files), p))
                total = 6 * files
                best = max(diffs)
                k = diffs.index(best)
                record = dict(
                    panel=p,
                    pair=pair,
                    files=files,
                    first_k=k,
                    linked_at_k=ratio(real[k], total),
                    month_at_k=ratio(anon[k], total),
                    widest=ratio(best, total),
                    with_reading=ratio(max(refined), total),
                )
                for pct in RATES:
                    record["at_" + str(pct)] = ratio(diffs[files * pct // 100], total)
                output.append(record)
            # With floor(N * rate), the solution set is [month/N, file/N).
            points = sorted({Fraction(0), *(a for a, b, p in intervals)})
            sizes = {t: [p for a, b, p in intervals if a <= t < b] for t in points}
            best = max(points, key=lambda t: len(sizes[t]))
            rates.append(
                dict(
                    pair=pair,
                    panels=len(sizes[best]),
                    first_rate=str(best),
                    names=" ".join(sizes[best]),
                )
            )
    put(folder / "margins.csv", output)
    put(folder / "overlap.csv", rates)
