"""Replay the post-score tests of event definitions and earlier coverage patterns."""

import argparse
from pathlib import Path
import os

for k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[k] = "1"

import numpy as np
from threadpoolctl import threadpool_limits

from windows import HERE, PAIR, NAMES, GROUPS, array_id, sha, check, save, read
from aggregate import MODELS
from diagnose import PLAN, EVENTS, COVERAGE
from inference import periods, scales, dump, ranges, generate


def alterations(v):
    x, y, z, w, a, b, afterE, afterO = np.moveaxis(v, -1, 0)
    label = (a + b) / 2
    fit = ((z - x) + (w - y)) / 2
    check(
        np.allclose(y - x, a, atol=1e-12)
        and np.allclose(w - z, b, atol=1e-12)
        and np.allclose(w - x, fit + label, atol=1e-12),
        "Endpoint attribution",
    )
    return dict(
        E_E=x,
        E_O=y,
        O_E=z,
        O_O=w,
        label=label,
        fit=fit,
        total=w - x,
        ordered_E=afterE,
        ordered_O=afterO,
    )


def probabilities(data, out, start, stop, name):
    sel = slice(start - 1975, stop - 1974)
    order = data["order"][sel].sum(0)
    sizes = data["samples"][sel]
    values = data["sums"][sel]
    n = int(sizes[:, :, 0, 0, :, 0].sum())
    for idx, model in enumerate(MODELS):
        for j, view in enumerate(NAMES):
            count, first, second = order[idx, j]
            out["projection"].append(
                dict(
                    period=name,
                    learner=model,
                    view=view,
                    n=n,
                    violations=int(count),
                    fraction=count / n,
                    entry=first / n,
                    occupancy=second / n,
                    combined=(first + second) / n,
                )
            )
    for h, sample in enumerate(("all", "midnight")):
        lengths = sizes[:, :, h, 0, :, 0].sum(-1)
        check(np.all(lengths[:, :, None] == sizes[:, :, h, :, :, 0].sum(-1)), "Event calendars")
        total = int(lengths.sum())
        counts = sizes[:, :, h].sum((0, 1))
        conditions = values[:, :, h].sum((0, 1))
        components = [alterations(x) for x in generate(lengths, values[:, :, h].sum(3))]
        for j, (o, m) in enumerate(PAIR):
            for s in range(2):
                n, entry, disturbed, surplus = counts[j, s]
                check(surplus == disturbed - entry and n >= disturbed, "Nesting counts")
                for k, learner in enumerate(MODELS):
                    info = conditions[j, s, k]
                    row = dict(
                        period=name,
                        sample=sample,
                        old=o,
                        new=m,
                        recent=s,
                        n=n,
                        entry=entry,
                        occupancy=disturbed,
                        surplus=surplus,
                        learner=learner,
                        entry_gap=info[0] / n if n else "",
                        occupancy_gap=info[3] / n if n else "",
                        label_share=(info[4] + info[5]) / (2 * total),
                    )
                    out["recent"].append(row)
        for key, v in components[0].items():
            conf = ranges(v, components[1][key], components[2][key])
            for j, (o, m) in enumerate(PAIR):
                for k, learner in enumerate(MODELS):
                    out["nesting"].append(
                        dict(
                            period=name,
                            sample=sample,
                            old=o,
                            new=m,
                            learner=learner,
                            n=total,
                            comparison=key,
                            **conf[j * len(MODELS) + k],
                        )
                    )


def masked(data, out, first, last, name):
    sel = slice(first - 1997, last - 1996)
    inputs = data["hidden"][sel]
    d = data["D"][sel]
    w = data["loss"][sel]
    lengths = inputs[:, :, 0, 0]
    check(np.all(lengths[:, :, None] == inputs[:, :, :, 0]), "Reused dates")
    total = int(lengths.sum())
    # Index 0 is unaltered. The last index is an average of losses, not forecasts.
    update = np.concatenate((w, w[:, :, 1:].mean(2, keepdims=True)), axis=2)
    before = update[:, :, 0]
    enough = inputs.sum((0, 1))
    summary = np.vstack((enough, enough[1:].mean(0)))
    for j, donor in enumerate(["actual", *range(1975, 1997), "average"]):
        row = summary[j]
        record = dict(
            period=name,
            donor=donor,
            n=total,
            already_missing=row[1],
            further_hidden=row[2],
            issues_changed=row[3],
            empty_windows=row[4],
        )
        out["interventions"].append(record)
    d4 = np.broadcast_to(d[:, :, None, None, :], (*d.shape[:2], 1, 1, 4))
    x = np.concatenate((d4, update.reshape(*update.shape[:2], 48, 1, 4)), axis=2).squeeze(3)
    draws, blocks, annual = generate(lengths, x)
    fit = scales(draws)
    for index, donor in enumerate(["actual", *range(1975, 1997), "average"]):
        for which, tag in enumerate(("direct", "old_if_empty")):
            j = 1 + 2 * index + which
            control = 1 + which
            for ref, base, top in (("D_minus_W", j, 0), ("W_change", control, j)):
                values = ranges(
                    fit[:, top] - fit[:, base],
                    blocks[:, top] - blocks[:, base],
                    annual[:, top] - annual[:, base],
                )
                for t, task in enumerate(GROUPS):
                    out["masked"].append(
                        dict(
                            period=name,
                            donor=donor,
                            rule=tag,
                            task=task,
                            comparison=ref,
                            n=total,
                            D=fit[0, 0, t],
                            W=fit[0, j, t],
                            original=fit[0, control, t],
                            **values[t],
                        )
                    )
    check(np.array_equal(before, w[:, :, 0]), "Negative control")


def run(folder, out):
    spec = read(folder / "diagnostics.json")
    check(
        spec["design"] == PLAN == sha(HERE / "diagnostics.md")
        and spec["events"] == list(EVENTS)
        and spec["coverage"] == list(COVERAGE),
        "Wrong experiment",
    )
    with np.load(folder / "diagnostics.npz", allow_pickle=False) as f:
        data = {k: f[k] for k in f.files}
    check(
        {k: array_id(v, v.dtype.str) for k, v in data.items()} == spec["arrays"], "Wrong summaries"
    )
    tables = {k: [] for k in ("nesting", "recent", "projection", "masked", "interventions")}
    out.mkdir(exist_ok=False, parents=True)
    for name, first, last in periods(1975, spec["last"]):
        probabilities(data, tables, first, last, name)
        if first >= 1997:
            masked(data, tables, first, last, name)
    masked(data, tables, 1997, 2025, "1997-2025")
    for k, v in tables.items():
        dump(out, k, v)
    size = {k: len(v) for k, v in tables.items()}
    save(out / "report.json", dict(inputs=sha(folder / "diagnostics.json"), rows=size))
    print(size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    with threadpool_limits(limits=1):
        run(a.input, a.out)
