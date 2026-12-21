"""Score the sealed rules and cross-check all possible measured reveals."""

from collections import defaultdict
import numpy as np
from cases import DESIGN, panels, check, read, sha
from audit_files import save, write, now
from choose import arguments, load
from decision_intervals import certified, ranges

METHODS = ("length", "empirical", "width", "first", "second")


def direct(x):
    """Direct arithmetic at the two endpoints, independently of the cuts."""
    _, ids, sizes = np.unique(x.g, return_inverse=True, return_counts=True)
    weights = (1.0 / len(sizes)) / sizes[ids]

    def difference(y):
        loss = (x.p - np.asarray(y).reshape((-1, 1, 1))) ** 2
        return weights[:, None, None, None] * (loss[:, :, None, :] - loss[:, :, :, None])

    real = difference(x.y)
    conservative = np.minimum(*(difference(k) for k in x.limits))
    return real, conservative


def gain_table(x, days, plan):
    n = len(x.t)
    stop = np.searchsorted(x.t, x.t + days * 24)
    check(
        np.array_equal(plan[:, 0], x.t) and np.array_equal(plan[:, 1], stop - np.arange(n)),
        "Outage clock",
    )
    real, low = direct(x)
    _, b, spread = x.inputs()
    total = real.sum(axis=0)
    full = certified(total)
    check((full >= 0).all(), "Full measured winner ties")
    deficit = low - real
    seq = np.empty((n + 1, 2, 3, 3))
    seq[0] = 0.0
    np.cumsum(deficit, axis=0, out=seq[1:])
    prior = total + seq[stop] - seq[:-1]
    initial = certified(prior)
    check(np.all((initial == full) | (initial < 0)), "Wrong initial guarantee")
    resolved = (initial >= 0).all(axis=1)
    check(np.array_equal(resolved, plan[:, 2]), "Initial certificate changed")
    gained = np.zeros((n, len(METHODS)), int)
    hindsight = np.zeros(n, int)
    expected = np.zeros(n)
    count = int(plan[:, 1].sum())
    for start in range(0, n, 120):
        stoprow = min(n, start + 120)
        ids = np.arange(start, stoprow)
        widths = plan[ids, 1]
        rows = np.repeat(ids, widths)
        offset = np.cumsum(widths) - widths
        key = rows + np.arange(len(rows)) - np.repeat(offset, widths)
        after = prior[rows] - deficit[key]
        winners = certified(after)
        joint = np.all(winners >= 0, axis=1)
        check(
            np.all((winners == full) | (winners < 0)) and np.all(joint | ~resolved[rows]),
            "Incorrect guarantee",
        )
        cuts = ranges(prior[rows], b[key], x.limits)
        truth = x.y[key, None, None]
        feasible = (cuts[0] < truth) & (truth < cuts[1])
        check(
            np.array_equal(feasible.sum(axis=(1, 2)), joint.astype(int))
            and np.array_equal(feasible[:, full[0], full[1]], joint),
            "Intervals disagree with direct MSE",
        )
        possible = (np.minimum(cuts[1], x.limits[1]) > np.maximum(cuts[0], x.limits[0])).any(
            axis=(1, 2)
        )
        any_feasible = np.logical_or.reduceat(possible, offset)
        check(np.array_equal(any_feasible, plan[ids, 3]), "Changed structural status")
        success = joint & ~resolved[rows]
        hindsight[ids] = np.logical_or.reduceat(success, offset)
        check(np.all(success <= possible), "Success outside union")
        for i in range(len(METHODS)):
            pick = plan[ids, 5 + i]
            check(np.all((pick >= 0) & (pick < widths)), "Off-window review choice")
            gained[ids, i] = success[offset + pick]
        inform = spread[key].sum(axis=1) > 0
        informative = inform | np.repeat(~np.logical_or.reduceat(inform, offset), widths)
        expected[ids] = np.add.reduceat(
            (success & informative).astype(int), offset
        ) / np.add.reduceat(informative.astype(int), offset)
    check(
        np.all(hindsight <= plan[:, 3]) and np.all(gained <= hindsight[:, None]),
        "Invalid upper bounds",
    )
    result = []
    for sample, take in (("all", np.ones(n, bool)), ("disjoint", plan[:, 4] == 1)):
        a = gained[take, :]
        data_row = dict(
            panel=x.panel,
            phase=x.phase,
            spec=x.spec,
            days=days,
            sample=sample,
            windows=int(take.sum()),
            candidates=int(plan[take, 1].sum()),
            unresolved=int((~resolved[take]).sum()),
            impossible=int((plan[take, 3] == 0).sum()),
            hindsight=int(hindsight[take].sum()),
            expected=float(expected[take].sum()),
        )
        for j, name in enumerate(METHODS):
            data_row[name] = int(a[:, j].sum())
        for j in (0, 1):
            for k in (2, 3, 4):
                for diff, label in ((1, "gain"), (-1, "loss")):
                    data_row[f"{METHODS[j]}_vs_{METHODS[k]}_{label}"] = int(
                        (a[:, j] - a[:, k] == diff).sum()
                    )
        result.append(data_row)
    return result, count


def natural(x, row):
    real, low = direct(x)
    _, b, _ = x.inputs()
    mask = np.isnan(x.y)
    prior = real[~mask].sum(axis=0) + low[mask].sum(axis=0)
    guaranteed = certified(prior)
    both = (guaranteed >= 0).all()
    edge1, edge2 = ranges(prior, b[mask], x.limits)
    span = np.maximum(0.0, np.minimum(edge2, x.limits[1]) - np.maximum(edge1, x.limits[0]))
    mass = span.sum(axis=(1, 2)) / (x.limits[1] - x.limits[0])
    check(tuple(row[:4]) == (x.t[0], mask.sum(), both, mass.max() > 0), "Wrong genuine-gap count")
    return dict(
        panel=x.panel,
        phase=x.phase,
        spec=x.spec,
        scheduled=len(x.t),
        unknown=int(mask.sum()),
        both_before=int(both),
        can_gain_for_some_reading=int(not both and mass.max() > 0),
        possible_targets=int((mass > 0).sum()) if not both else 0,
        max_length_fraction=None if both else float(mass.max()),
    )


def aggregate(rows):
    groups = defaultdict(list)
    for r in rows:
        phase = r["phase"] if r["phase"] in ("grid", "00") else "others"
        for days in (r["days"], 0):
            for panel in (r["panel"], "D3") if phase != "grid" else (r["panel"],):
                groups[panel, phase, r["spec"], days, r["sample"]].append(r)
    return [
        dict(
            panel=p,
            phase=f,
            spec=scope,
            days=d,
            sample=s,
            **{k: sum(r[k] for r in cases) for k in list(cases[0])[5:]},
        )
        for (p, f, scope, d, s), cases in sorted(groups.items())
    ]


def main(a):
    plans = load(a)
    known = {
        (r["panel"], r["phase"], int(r["days"]), r["method"]): r
        for r in read(a.run / "review/by-phase.csv")
        if r["loss"] == "mse"
    }
    rows, actual = [], []
    seen = compared = 0
    for x in panels(a):
        if np.isnan(x.y).any():
            actual.append(natural(x, plans.pop(x.key(0))[0]))
        if x.phase == "pooled":
            continue
        y = x.measure()
        for days in (7, 27):
            result, count = gain_table(y, days, plans.pop(y.key(days)))
            seen += count
            r = result[0]
            if x.phase != "grid":
                for metric, field in [
                    ("width", "width"),
                    ("first", "constant"),
                    ("second", "last"),
                    ("expected", "informative"),
                ]:
                    k = (x.panel, x.phase, days, field)
                    old = known[k]
                    check(
                        int(old["windows"]) == r["windows"]
                        and int(old["concealed"]) == r["candidates"]
                        and int(old["both_before"]) + r["unresolved"] == r["windows"]
                        and int(old["can_gain"]) == r["hindsight"]
                        and abs(float(old["gained"]) - r[metric]) < 1e-8,
                        "Old study mismatch " + str(k),
                    )
                    compared += 1
            rows.extend(result)
    check(
        not plans and len(rows) == 400 and len(actual) == 102 and compared == 768,
        "Incomplete coverage",
    )
    tables = {"by-phase.csv": rows, "summary.csv": aggregate(rows), "natural.csv": actual}
    for k, v in tables.items():
        write(a.out / k, v)
    save(
        a.out / "score.json",
        dict(
            plan=DESIGN,
            seal=sha(a.out / "sealed.json"),
            finished=now(),
            candidate_reveals=seen,
            prior_rows=compared,
            outputs={k: sha(a.out / k) for k in tables},
        ),
    )
    print(
        "Directly verified", seen, "reveals. Run the structural test before interpreting the results."
    )


if __name__ == "__main__":
    main(arguments(__doc__))
