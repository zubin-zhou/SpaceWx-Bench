"""Post-hoc conditional false-alert budgets on a validation calendar, followed by dated transfer."""

import argparse
from collections import Counter
from pathlib import Path

from bounds import problem
from common import HERE, PRIMARY, VALID, load, need, np, save, sha, write
from compile_scores import compiled
from dp_adapter import Problem, bounds, negative
from metrics import alert_fields, cutoff, outcomes, panel, position, scores
from seventh import add

RATES = (1, 5, 10)


def maximum(d, p):
    value, mask = bounds(
        negative(p), [d.cap], limits=[2], cuts=list(map(int, np.flatnonzero(d.cuts)))
    )[d.cap, 2]
    return -value, mask


def worst_negative(d, h, m, level):
    # Only changes in the Boolean status along a fallback chain affect this bound.
    ids = np.flatnonzero((d.y == 0) & (d.lead == h))
    flags = d.p[ids, :, m] > level
    gains = Counter()
    for r, j in zip(*np.nonzero(flags[:, 1:] != flags[:, :-1])):
        chain = tuple(map(int, d.ids[ids[r], : j + 1][::-1]))
        need(chain[0] >= 0, "forecast transition after fallback")
        gains[chain] += 1 if flags[r, j] else -1
    problem0 = Problem(tuple(map(str, d.files)), int(flags[:, 0].sum()), dict(gains))
    value, mask = maximum(d, problem0)
    index = position(d, mask)
    need(int(flags[np.arange(len(ids)), index[ids]].sum()) == value, "negative cap replay")
    return value, mask


def robust(d, h, m, rate, ordinary):
    need(d.name in VALID.values(), "validation only")
    rows = d.p[(d.lead == h) & (d.y == 0), :, m]
    grid = np.unique(np.r_[0.0, rows.ravel(), 1.0])
    allowed = len(rows) * rate // 100
    lo, hi = int(np.searchsorted(grid, ordinary)) - 1, len(grid) - 1
    cache = {}

    def value(i):
        if i not in cache:
            cache[i] = worst_negative(d, h, m, grid[i])
        return cache[i]

    while hi - lo > 1:
        mid = (lo + hi) // 2
        if value(mid)[0] <= allowed:
            hi = mid
        else:
            lo = mid
    need(
        value(hi)[0] <= allowed and (hi == 0 or value(hi - 1)[0] > allowed),
        "smallest feasible cutoff",
    )
    return grid[hi]


def indices(mask):
    return " ".join(map(str, mask))


def quota(d, q, rate, kind):
    z = alert_fields(d, d.p[:, 0], q, combined=True)
    c = compiled(d, q, combined=True)
    need(np.array_equal(c.base[1], z.miss[0]), "nominal misses")
    n = int((d.y[: d.t] == 0).sum())
    rows = []
    for j, m in enumerate(d.models):
        a, mask = maximum(d, problem(d, c, "miss", j, None))
        b, hmask = maximum(d, problem(d, c, "hours", j, None))

        def check(lost):
            return alert_fields(d, scores(d, lost)[-1], q, combined=True)

        need(check(mask).miss[0, j] == a and check(hmask).hours[0, j] == b, "count bound")
        v = dict(
            panel=d.name,
            threshold=kind,
            rate=rate,
            model=m,
            negative_bins=n,
            allowance=n * rate // 100,
            q24=q[0, j],
            q48=q[1, j],
            events=z.n,
            timely=int(z.hit[0, :, j].sum()),
            minimum=z.n - a,
            merged_hours=int(z.hours[0, j]),
            max_hours=b,
            miss_ids=indices(mask),
            hour_ids=indices(hmask),
        )
        for h in (24, 48):
            count, lost = worst_negative(d, h, j, q[h // 24 - 1, j])
            nominal = int(z.z[h // 24 - 1, :, j][d.y[: d.t] == 0].sum())
            need(count >= nominal, "nominal false positives")
            v["nominal" + str(h)] = nominal
            v["upper" + str(h)] = count
            v["witness" + str(h)] = indices(lost)
        v["nominal_pass"] = int(max(v["nominal24"], v["nominal48"]) <= v["allowance"])
        v["stress_pass"] = int(max(v["upper24"], v["upper48"]) <= v["allowance"])
        if d.name in VALID.values():
            need(v["nominal_pass"] and (kind != "stress" or v["stress_pass"]), "validation rate")
        rows.append(v)
    return rows


def pick(rows, kind):
    if kind == "stress":
        return min(rows, key=lambda r: (-r["minimum"], r["max_hours"]))["model"]
    return min(rows, key=lambda r: (-r["timely"], r["merged_hours"]))["model"]


def train(bank, prior):
    freeze = {}
    records = []
    for fam, k in VALID.items():
        d = outcomes(add(panel(bank, k)))
        settings = {}
        for rate in RATES:
            q = cutoff(d, rate)
            need(
                np.array_equal(q[:, :6], prior[fam]["thresholds"][str(rate)]),
                "validation cutoffs changed",
            )
            stress = np.array(
                [[robust(d, h, m, rate, q[h // 24 - 1, m]) for m in range(d.m)] for h in (24, 48)]
            )
            need(np.all(stress >= q), "stress thresholds")
            for name, values in [("ordinary", q), ("stress", stress)]:
                items = quota(d, values, rate, name)
                settings[name + str(rate)] = dict(
                    thresholds=values.tolist(), six=pick(items[:6], name), seven=pick(items, name)
                )
                records.extend(items)
        freeze[fam] = dict(validation=k, settings=settings)
        print("Validation", k, settings["ordinary5"]["six"], settings["stress5"]["six"], flush=True)
    return freeze, records


def floors(d, seal):
    q = np.asarray(seal["settings"]["ordinary5"]["thresholds"])
    v = d.p[:, 0]
    for tag, levels in [("never", np.ones_like(q)), ("always", -np.ones_like(q)), ("ordinary", q)]:
        z = alert_fields(d, v, levels)
        for j, m in enumerate(d.models if tag == "ordinary" else [tag]):
            miss = int(z.miss[:, j].sum())
            runs = int(z.alarms[:, j].sum())
            yield dict(
                panel=d.name,
                model=m,
                events=z.n,
                timely=int(z.hit[:, :, j].any(0).sum()),
                miss=miss,
                false=runs,
                false_h=int(z.hours[:, j].sum()),
                cost1=miss + runs,
                cost3=3 * miss + runs,
                cost10=10 * miss + runs,
            )


def main(a):
    a.out.mkdir(parents=True, exist_ok=False)
    prior = load(a.seal)
    need(prior["pins"] == sha(a.bank / "pins.json"), "seal")
    f, records = train(a.bank, prior)
    seal = a.out / "alarm_selection.json"
    save(
        seal,
        dict(
            policy=f,
            pins=prior["pins"],
            forecast=sha(HERE / "data/histogram.npz"),
            protocol=sha(HERE / "EXTENSIONS.md"),
        ),
    )
    frozen = load(seal)["policy"]
    floors0 = []
    transfer = []
    for name in [*VALID.values(), *PRIMARY]:
        d = outcomes(add(panel(a.bank, name)))
        fam = name.split("-")[0]
        settings = frozen[fam]["settings"]
        floors0.extend(floors(d, frozen[fam]))
        for rate in RATES:
            for kind in ["ordinary", "stress"]:
                q = np.array(settings[kind + str(rate)]["thresholds"])
                if name in VALID.values():
                    rows = [
                        r
                        for r in records
                        if (r["panel"], r["threshold"], r["rate"]) == (name, kind, rate)
                    ]
                else:
                    rows = quota(d, q, rate, kind)
                    records.extend(rows)
                for roster in ["six", "seven"]:
                    for rule in ["ordinary", "stress", "brier"]:
                        m = (
                            prior[fam]["choice"]["nominal"]
                            if rule == "brier"
                            else settings[rule + str(rate)][roster]
                        )
                        if rule == "brier" and roster == "seven":
                            continue  # keep the original six-service probability choice unambiguous
                        row = next(r for r in rows if r["model"] == m)
                        transfer.append(
                            dict(validation=VALID[fam], roster=roster, rule=rule, **row)
                        )
        print(name, "complete", flush=True)
    write(a.out / "alarm_budget.csv", records)
    write(a.out / "alarm_transfer.csv", transfer)
    write(a.out / "constant_actions.csv", floors0)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bank", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--seal", type=Path, default=HERE / "results/seal.json")
    main(p.parse_args())
