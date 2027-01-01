"""Roster-independent public scoring. The held-out rows cannot set thresholds."""

import tempfile
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent
sys.path.insert(0, str(BASE.parent / "choice/src"))
from common import MODELS, HERE, need, np, save, write, sha
from metrics import outcomes, panel, alert_fields, scores, cutoff, position, episodes
from compile_scores import compiled
from bounds import problem
from budgets import robust, worst_negative
from dp_adapter import Problem
from calendar_test import Calendar, bounds_pair

BANK = HERE / "bank"
BLENDS = (0.25, 0.50, 0.75)


def append(d, name, columns):
    d.p = np.concatenate([d.p, columns[:, :, None]], axis=2)
    d.models.append(name)
    d.m += 1


def expanded(name):
    d = outcomes(panel(BANK, name))
    for weight in BLENDS:
        p = d.p[:, :, 5] + weight * (d.p[:, :, 0] - d.p[:, :, 5])
        append(d, f"mix{int(weight*100)}", p)
    return d


def fit(d, rate, guard):
    q = cutoff(d, rate)
    if guard:
        q = np.array(
            [[robust(d, h, m, rate, q[i, m]) for m in range(d.m)] for i, h in enumerate((24, 48))]
        )
    return q


def inspect(d, q, lost):
    """Direct row replay at one shared outage."""
    b, den, v = scores(d, lost)
    a = alert_fields(d, v, q, combined=True, index=position(d, lost))
    out = {}
    for j, name in enumerate(d.models):
        hit = np.flatnonzero(a.hit[0, :, j])
        found = {str(d.target[a.events[i][0]]): int(a.first[0, i, j]) for i in hit}
        fp = a.z[:, :, j] & (d.y[: d.t] == 0)
        out[name] = dict(
            hits=len(hit),
            false=int(a.hours[0, j]),
            brier_x1000=float(b[j] / den),
            event_leads=found,
            fp24=int(fp[0].sum()),
            fp48=int(fp[1].sum()),
        )
    return out


def event_diff(row, intact):
    h = set(row["event_leads"])
    ref = set(intact["event_leads"])
    return dict(**row, lost=sorted(ref - h), gained=sorted(h - ref))


class Study:
    def __init__(self, d, q):
        self.d, self.q = d, q
        self.calendar = Calendar([(str(s), str(k)) for s, k in zip(d.slots, d.files)])
        need(tuple(map(str, d.files)) == self.calendar.files, "input order")
        self.cache = {}
        self.intact = self.read([])
        c = compiled(d, q, combined=True)
        self.obj = {}
        self.events = len(episodes(d.y[: d.t]))
        for j, name in enumerate(d.models):
            miss = problem(d, c, "miss", j, None)
            hits = Problem(
                miss.reports, self.events - miss.gain, {k: -a for k, a in miss.terms.items()}
            )
            self.obj[name] = dict(hits=hits, false=problem(d, c, "hours", j, None))
            for field, p in self.obj[name].items():
                need(p.gain == self.intact[name][field], "intact replay")

    def read(self, ids):
        key = tuple(ids)
        if key not in self.cache:
            self.cache[key] = inspect(self.d, self.q, ids)
        return self.cache[key]

    def detail(self, model, ids):
        return event_diff(self.read(ids)[model], self.intact[model])

    def pair(self, a, b):
        return bounds_pair(self.calendar, self.obj, a, b, self.detail)

    def summaries(self):
        d = self.d
        rows = []
        for j, name in enumerate(d.models):
            initial = self.intact[name]
            low, ids = self.calendar.optimum(self.obj[name]["hits"])
            high, fids = self.calendar.optimum(self.obj[name]["false"], True)
            case = self.detail(name, ids)
            need(case["hits"] == low and self.read(fids)[name]["false"] == high, "endpoint replay")
            rows.append(
                dict(
                    panel=d.name,
                    model=name,
                    **self.calendar.info(),
                    q24=float(self.q[0, j]),
                    q48=float(self.q[1, j]),
                    events=self.events,
                    negative=int((d.y[: d.t] == 0).sum()),
                    intact=initial["hits"],
                    minimum=low,
                    merged_h=initial["false"],
                    max_h=high,
                    h_at_min_hits=case["false"],
                    fp24=initial["fp24"],
                    fp48=initial["fp48"],
                    brier_x1000=initial["brier_x1000"],
                    min_ids=" ".join(map(str, ids)),
                    max_h_ids=" ".join(map(str, fids)),
                )
            )
        return rows


def public(a, issue, schedule):
    need(not a.out.exists(), "Choose a fresh output folder")
    names = schedule(a.policy)
    panels = [panel(BANK, k) for k in names]
    digest = {}
    for name, path in [("entry", a.predictions), ("other", a.against)]:
        if path is None:
            continue
        inputs, digest[name] = issue(path, a.policy)
        for d, v in zip(panels, inputs, strict=True):
            need(v.name == d.name and np.array_equal(d.ids, v.ids), "panel")
            append(d, name, v.p[:, :, -1])
    left = "entry" if a.predictions else a.service
    right = "other" if a.against else a.compare
    need(left != right, "Use two different services, or supply an entry")
    # The test labels enter only after the validation thresholds are fixed.
    q = fit(outcomes(panels[0]), a.rate, False)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.out.parent) as root:
        out = Path(root) / "public"
        out.mkdir()
        save(
            out / "validation.json",
            dict(
                negative_percent=a.rate,
                models=panels[0].models,
                thresholds=q.tolist(),
                validation=names[0],
                inputs=digest,
                first=left,
                second=right,
                bank=sha(BANK / "pins.json"),
            ),
        )
        summary = []
        pairs = []
        for test in panels[1:]:
            study = Study(outcomes(test), q)
            rows = study.summaries()
            summary.extend(rows)
            details = study.pair(left, right)
            cases = {}
            for row in rows:
                ids = list(map(int, row["min_ids"].split()))
                cases[row["model"]] = study.detail(row["model"], ids)
            save(
                out / (test.name + ".json"),
                dict(**study.calendar.rules, min_cases=cases, paired=details),
            )
            gap = {k: v["value"] for k, v in details.items()}
            pairs.append(dict(panel=test.name, first=left, second=right, **gap))
            print(
                test.name,
                study.calendar.size,
                "lists, hit difference",
                left,
                "minus",
                right,
                gap["hits_min"],
                gap["hits_max"],
            )
        write(out / "scores.csv", summary)
        write(out / "paired.csv", pairs)
        from report_fair import render

        render(out, summary, pairs)
        out.rename(a.out)
