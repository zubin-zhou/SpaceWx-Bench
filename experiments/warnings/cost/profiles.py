"""Compute complete public response curves on built-in or submitted forecasts."""

import argparse
from pathlib import Path
import json
from robust import BANK, panel, append, save, write, need, np, HERE
from comparison import fit, outcomes, Study
from response import Events, model_rows, paired_rows, severity
from tradeoff import decision
from other_tasks import days
from entrant import issue, schedule
from common import read, sha


def kp(out, policy, files, rate):
    panels = [panel(BANK, k) for k in schedule(policy)]
    for name, path in zip(["entry", "other"], files):
        raw, digest = issue(path, policy)
        for d, v in zip(panels, raw, strict=True):
            need(d.name == v.name and np.array_equal(d.ids, v.ids), "calendar mismatch")
            append(d, name, v.p[:, :, -1])
    q = fit(outcomes(panels[0]), rate, False)
    a = "entry" if files else "residual"
    b = "other" if len(files) == 2 else "linear"
    data, pairs, severe, plays, cost = [], [], [], [], []
    for d in panels[1:]:
        st = Study(outcomes(d), q)
        ev = Events(st)
        save(
            out / (d.name + ".json"),
            dict(
                **ev.cal.rules,
                models=d.models,
                q=q.tolist(),
                calendar=ev.cal.key,
                events=ev.names,
                peak_thirds=ev.peak.tolist(),
            ),
        )
        for m in d.models:
            data.extend(model_rows(ev, m, rate, 2, None))
        pairs.extend(paired_rows(ev, a, b, 2, None))
        severity(ev, d.models, severe, plays)
        cost.extend(decision(ev, a, ev, b))
    for name, rows in [
        ("curves", data),
        ("pairs", pairs),
        ("severity", severe),
        ("crossplay", plays),
        ("cost", cost),
    ]:
        write(out / (name + ".csv"), rows)


def html(folder, task):
    daily = task == "D5"
    data = {}
    for r in read(folder / ("days.csv" if daily else "curves.csv")):
        group = r["year" if daily else "panel"]
        data.setdefault(group, {}).setdefault(r["model"], []).append(
            [
                int(r["hits"]),
                int(r["false_at_min" if daily else "false_h"]),
                int(r["max_false" if daily else "max_false_h"]),
                r["ids"],
            ]
        )
    pairs = {}
    for r in read(folder / ("days_pairs.csv" if daily else "pairs.csv")):
        if r["metric" if daily else "objective"] not in ("all", "hits"):
            continue
        pairs.setdefault(r["year" if daily else "panel"], {}).setdefault(r["cap"], {})[
            r["side"]
        ] = int(r["value" if daily else "delta"])
    label = r["first"] + " − " + r["second"]
    payload = dict(task=task, values=data, pairs=pairs, label=label)
    template = (HERE / "report.html").read_text(encoding="utf8")
    links = (
        ["days", "days_pairs", "first"]
        if daily
        else ["curves", "pairs", "severity", "crossplay", "cost"]
    )
    page = template.replace("/*payload*/", json.dumps(payload, ensure_ascii=False)).replace(
        "<!--links-->", " · ".join(f'<a href="{s}.csv">{s}.csv</a>' for s in links)
    )
    (folder / "index.html").write_text(page, encoding="utf8")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("task", choices=["KP", "D5"])
    p.add_argument("--policy", choices=["fixed", "rolling"], default="fixed")
    p.add_argument("--rate", type=int, choices=[1, 5, 10], default=5)
    p.add_argument("--predictions", type=Path)
    p.add_argument("--against", type=Path)
    p.add_argument("--out", type=Path, required=True)
    a = p.parse_args()
    if a.against and not a.predictions:
        p.error("--against requires --predictions")
    if a.task == "D5" and a.policy != "fixed":
        p.error("D5 uses fixed validation")
    files = [f for f in [a.predictions, a.against] if f]
    hashes = [sha(f) for f in files]
    a.out.mkdir(parents=True)
    if a.task == "D5":
        days(a.out, files, a.rate)
    else:
        kp(a.out, a.policy, files, a.rate)
    save(a.out / "settings.json", dict(task=a.task, policy=a.policy, rate=a.rate, inputs=hashes))
    html(a.out, a.task)
    print("Open", a.out / "index.html")
