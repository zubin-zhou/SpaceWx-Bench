"""Run the predeclared Kp evaluations, without reading test labels to train or choose."""

import argparse
from collections import defaultdict
from pathlib import Path
from robust import forecasts, export, DESIGNS, save, write, HERE, np, need
from response import (
    Events,
    Study,
    indices,
    curve,
    total,
    contrast,
    model_rows,
    paired_rows,
    severity,
)
from comparison import fit, outcomes
from common import read, sha

PAIRS = [
    ("linear", "fallback"),
    ("residual", "linear"),
    ("burst", "linear"),
    ("isolated", "linear"),
    ("mild", "linear"),
]


def omit(ev):
    # Re-score continuous events. Never remove files, examples or decisions.
    groups = defaultdict(list)
    prev = -100
    for j, g in enumerate(ev.groups):
        if g[0] - prev > 8:
            start = ev.names[j]
        groups[start].append(j)
        prev = g[-1]
    for t, ix in groups.items():
        skip = {ev.names[j] for j in ix}
        obj = {}
        floors = {}

        def hits(n, ids):
            return len(ev.replay(tuple(ids))[n]["leads"].keys() - skip)

        for n in ["fallback", "linear", "burst"]:
            obj[n] = contrast(ev.obj[n]["all"], total(ev.cal, [ev.terms[j][n] for j in ix]))
            v, ids = ev.cal.optimum(obj[n])
            need(hits(n, ids) == v, "omitted group")
            floors[n] = v
        for n in ["fallback", "burst"]:
            row = dict(
                panel=ev.st.d.name,
                group=t,
                removed=len(ix),
                first=n,
                second="linear",
                a=floors[n],
                b=floors["linear"],
                delta=floors[n] - floors["linear"],
            )
            for high in [False, True]:
                v, ids = ev.cal.optimum(contrast(obj[n], obj["linear"]), high)
                need(hits(n, ids) - hits("linear", ids) == v, "omit pair")
                row["max" if high else "min"] = v
            yield row


def two_runs(cal, k, j, a, b):
    """a and b count surviving files preceding each run. Adjacent runs require a gap."""
    if a == b and a + j not in cal.cuts:
        return None
    first = tuple(range(a, a + j))
    second = tuple(range(b + j, b + k))
    if any(i in cal.cuts for i in first[1:] + second[1:]):
        return None
    return first + second


def calendar_sample(ev, k, count=2000):
    # Choose unordered pairs with repetition by shifting the second index by one.
    # Every legal list has one ordered split and one admissible pair of gap counts.
    c = ev.cal
    rng = np.random.Generator(np.random.PCG64(1701 + k))
    rows = []
    while len(rows) < count:
        j = int(rng.integers(1, k))
        a, b = sorted(map(int, rng.choice(c.n - k + 2, 2, replace=False)))
        ids = two_runs(c, k, j, a, b - 1)
        if ids is not None:
            need(
                len(ids) == k
                and ids[-1] < c.n
                and sum(i - 1 not in ids or i in c.cuts for i in ids) == 2,
                "runs",
            )
            rows.append(ids)
    for m in ["linear", "burst", "residual"]:
        for metric in ["all", "strong", "false"]:
            p = ev.obj[m][metric]
            vals = np.array([p.value(ids) for ids in rows])
            need(
                all(ev.replay(r)[m][metric] == v for r, v in zip(rows[:4], vals)), "random replay"
            )
            q = np.quantile(vals, [0.05, 0.50, 0.95], method="inverted_cdf")
            yield dict(
                panel=ev.st.d.name,
                model=m,
                k=k,
                runs=2,
                n=count,
                metric=metric,
                intact=p.gain,
                mean=round(float(vals.mean()), 5),
                q05=int(q[0]),
                q50=int(q[1]),
                q95=int(q[2]),
                min=int(vals.min()),
                max=int(vals.max()),
                lower=int((vals < p.gain).sum()),
                higher=int((vals > p.gain).sum()),
            )


def main(out):
    costs, fits, selection = [], [], []
    folds = {}
    calendars = {}
    for family in ["fixed", "rolling"]:
        data = forecasts(family, costs, fits)
        export(out, family, data)
        val = outcomes(data.pop(next(iter(data))))
        cut = {}
        for rate in [5, 1, 10]:
            q = fit(val, rate, False)
            cut[rate] = q
            valid = Study(val, q)
            rows = {r["model"]: r for r in valid.summaries()}
            chosen = min(DESIGNS, key=lambda n: (-rows[n]["minimum"], rows[n]["max_h"]))
            for n in DESIGNS:
                r = rows[n]
                selection.append(
                    dict(
                        family=family,
                        rate=rate,
                        model=n,
                        chosen=int(n == chosen),
                        q24=round(r["q24"], 12),
                        q48=round(r["q48"], 12),
                        intact=r["intact"],
                        minimum=r["minimum"],
                        max_h=r["max_h"],
                    )
                )
        folds[family] = data, cut
    write(out / "timing.csv", costs)
    write(out / "training.csv", fits)
    write(out / "selection.csv", selection)
    # This is the first join to test outcomes.
    from tradeoff import diagnose, compare_updates

    later = []
    for family, (models, cut) in folds.items():
        for key, d in models.items():
            print(d.name, flush=True)
            data = defaultdict(list)
            outcomes(d)
            for rate in [5, 1, 10]:
                st = Study(d, cut[rate])
                c = st.calendar
                small = [0, c.cap]
                if rate == 5:
                    calendars[d.name] = dict(
                        files=list(zip(c.slots, c.files)),
                        **{k: v for k, v in c.info().items() if k != "files"}
                    )
                for join, first in (
                    [(0, False), (7, False), (0, True), (7, True)] if rate == 5 else [(0, False)]
                ):
                    ev = Events(st, join, first)
                    main_case = rate == 5 and not join and not first
                    for m in d.models:
                        for runs in [2, 1, 3] if main_case else [2]:
                            caps = None if main_case and runs == 2 else small
                            data["curves"].extend(model_rows(ev, m, rate, runs, caps))
                    if rate != 5:
                        continue
                    for a, b in PAIRS:
                        data["pairs"].extend(
                            paired_rows(ev, a, b, 2, None if main_case else small)
                        )
                    severity(ev, d.models, data["severity"], data["crossplay"])
                    if main_case:
                        diagnose(ev, data)
                        if key == "later":
                            later.append(ev)
                        data["groups"].extend(omit(ev))
                        for j, g in enumerate(ev.groups):
                            data["events"].append(
                                dict(panel=d.name, event=ev.names[j], peak_thirds=int(ev.peak[j]))
                            )
                        for k in sorted(
                            {
                                2,
                                c.cap,
                                next(
                                    r["first_cap"]
                                    for r in data["severity"]
                                    if r["source"] == "linear" and r["objective"] == "strong"
                                ),
                            }
                        ):
                            if k >= 2:
                                data["sample"].extend(calendar_sample(ev, k))
            sub = out / d.name
            sub.mkdir()
            for name, rows in data.items():
                write(sub / (name + ".csv"), rows)
    need(calendars["fixed-later"] == calendars["rolling-later"], "same comparison clock")
    compare_updates(*later, out)
    save(out / "calendars.json", calendars)
    for name in data:
        write(
            out / (name + ".csv"),
            (r for panel in calendars for r in read(out / panel / (name + ".csv"))),
        )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True)
    main(args.out)
