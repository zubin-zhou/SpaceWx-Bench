"""Replay all information sets, calendar counts, paired contrasts and interactions."""

import argparse
from pathlib import Path
import os

for key in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS", "NUMEXPR_NUM_THREADS"):
    os.environ[key] = "1"

import numpy as np
from threadpoolctl import threadpool_limits

from windows import NAMES, LEADS, GROUPS, PLAN, HERE, PAIR, sha, array_id, read, check, save
from aggregate import MODELS, CUTS, CHOICE
from inference import dump, scales, periods, ranges, generate, family


def statistics(src):
    spec = read(src / "summary.json")
    check(
        spec["protocol"] == sha(HERE / "protocol.md") == PLAN
        and spec["choice"] == sha(HERE / "choice.md") == CHOICE,
        "Design",
    )
    with np.load(src / "losses.npz", allow_pickle=False) as f:
        data = {k: f[k] for k in f.files}
    check(
        {k: array_id(v, v.dtype.str) for k, v in data.items()} == spec["entries"], "Loss identity"
    )
    check(
        spec["names"] == list(NAMES)
        and spec["targets"] == list(GROUPS)
        and spec["models"] == list(MODELS),
        "Columns",
    )
    check(
        spec["start"] == 1975
        and spec["stop"] in (2025, 2026)
        and data["n"].sum() == spec["keys"]
        and len(data["n"]) == spec["stop"] - 1974,
        "Years",
    )
    for x, y in [
        ("n", "subset_n"),
        ("squares", "subset_sq"),
        ("events", "subset_events"),
        ("controls", "subset_controls"),
    ]:
        for cols in (slice(8), slice(9, 11)):
            check(
                np.allclose(data[x].sum(1), data[y][:, cols].sum(1), rtol=2e-12, atol=1e-12),
                "Subset partition",
            )
    return spec, data


def names(old, new):
    return [f"h{old}", f"h{new}", *[f"h{old}_{new}{k}" for k in "DWB"]]


def targets(n, events):
    for t, task in enumerate(GROUPS):
        yield (
            t,
            dict(
                task=task,
                n=n,
                positive=int(events[t - 2]) if t >= 2 else "",
                metric="RMSE" if t < 2 else "Brier",
            ),
        )


def scores(period, data):
    n = data["n"].sum()
    s = scales(data["squares"].sum((0, 1)) / n)
    base = data["controls"].sum((0, 1)) / n
    base[:2] = np.sqrt(base[:2])
    base[4:] = np.sqrt(base[4:])
    for t, meta in targets(n, data["events"].sum((0, 1))):
        yield dict(period=period, **meta, learner="constant", view="training_mean", score=base[t])
        if t == 0:
            for h, x in zip(LEADS, base[4:]):
                yield dict(period=period, **meta, learner="persistence", view=f"h{h}", score=x)
        for m, learner in enumerate(MODELS):
            for j, v in enumerate(NAMES):
                yield dict(period=period, **meta, learner=learner, view=v, score=s[m, j, t])


def strata(period, data):
    ns = data["subset_n"].sum(0)
    sums = data["subset_sq"].sum(0)
    amounts = data["subset_events"].sum(0)
    for old, new in PAIR:
        a, b = [2 - LEADS.index(i) for i in (old, new)]
        parts = {
            f"old{u}_new{v}": [k for k in range(8) if (k >> a) & 1 == u and (k >> b) & 1 == v]
            for u in (0, 1)
            for v in (0, 1)
        }
        parts.update({k: [i] for i, k in enumerate(CUTS, 8)})
        ids = [NAMES.index(k) for k in names(old, new)]
        for name, pick in parts.items():
            n = ns[pick].sum()
            event = amounts[pick].sum(0)
            rs = scales(sums[pick].sum(0)[:, ids] / max(1, n))
            for t, meta in targets(n, event):
                if name in CUTS and (t < 2 or (name != "midnight" and new != 24)):
                    continue
                for m, model in enumerate(MODELS):
                    vals = dict(
                        zip(("base", "latest", "D", "W", "B"), rs[m, :, t] if n else [""] * 5)
                    )
                    yield dict(
                        period=period, old=old, new=new, sample=name, **meta, learner=model, **vals
                    )


def allocate(loss, indices):
    prior, _, d, w, b = [loss[:, :, q, :] for q in indices]
    first = prior - d
    second = w - b
    third = prior - w
    fourth = d - b
    # Sum the two orders. The absolute measured gain can be negative.
    pieces = {
        "total": prior - b,
        "D": (first + second) / 2,
        "W": (third + fourth) / 2,
        "interaction": fourth - third,
        "D_first": first,
        "D_last": second,
        "W_first": third,
        "W_last": fourth,
        "D_minus_W": w - d,
    }
    check(np.allclose(pieces["D"] + pieces["W"], prior - b, atol=1e-11, rtol=1e-11), "Additivity")
    check(np.allclose(pieces["D"] - pieces["W"], w - d, atol=1e-11, rtol=1e-11), "Equality")
    return pieces


def pairs(period, d, span, outputs):
    simulation, blocks, annual = generate(d["n"], d["squares"], span)
    perf = scales(simulation)
    count = int(d["n"].sum())

    def compare(a, b):
        x, y = NAMES.index(a), NAMES.index(b)
        r = ranges(
            perf[:, :, x] - perf[:, :, y],
            blocks[:, :, x] - blocks[:, :, y],
            annual[:, :, x] - annual[:, :, y],
        )
        for m, learner in enumerate(MODELS):
            for t, target in enumerate(GROUPS):
                outputs["differences"].append(
                    dict(
                        period=period,
                        span=span,
                        learner=learner,
                        task=target,
                        first=a,
                        second=b,
                        n=count,
                        **r[m * 4 + t],
                    )
                )

    focal = []
    for old, new in PAIR:
        u, v, g, w, j = names(old, new)
        for f, s in [(g, w), (v, u), (g, u), (w, u), (j, u), (j, g), (j, w), (j, v)]:
            compare(f, s)
        cols = [NAMES.index(key) for key in (u, v, g, w, j)]
        focal.append(perf[:, 0, cols[2]] - perf[:, 0, cols[3]])
        measures = [allocate(loss, cols) for loss in (simulation, blocks, annual)]
        for measure, val in measures[0].items():
            rows = ranges(val, measures[1][measure], measures[2][measure])
            for m, model in enumerate(MODELS):
                for t, group in enumerate(GROUPS):
                    outputs["allocation"].append(
                        dict(
                            period=period,
                            span=span,
                            learner=model,
                            task=group,
                            old=old,
                            new=new,
                            n=count,
                            component=measure,
                            **rows[m * 4 + t],
                        )
                    )
    compare("all", "h72_24B")
    compare("all", "h48_24B")
    compare("all", "h24")
    if period == "1975-2025":
        contrasts = np.stack(focal, axis=1)
        c, sd, x, y = family(contrasts)
        for p, (a, b) in enumerate(PAIR):
            for j, name in enumerate(GROUPS):
                outputs["joint"].append(
                    dict(
                        period=period,
                        span=span,
                        learner="tree",
                        task=name,
                        old=a,
                        new=b,
                        family=12,
                        n=count,
                        delta=contrasts[0, p, j],
                        sd=sd[p, j],
                        critical=c,
                        low=x[p, j],
                        high=y[p, j],
                    )
                )


def run(src, out):
    meta, state = statistics(src)
    out.mkdir(parents=True, exist_ok=False)
    results = {
        k: []
        for k in ["scores", "strata", "differences", "allocation", "joint", "exclusion", "patterns"]
    }
    for period, start, last in periods(1975, meta["stop"]):
        part = {k: v[start - 1975 : last - 1974] for k, v in state.items()}
        results["scores"].extend(scores(period, part))
        results["strata"].extend(strata(period, part))
        for j, count in enumerate(part["excluded"].sum(0)):
            results["exclusion"].append(dict(period=period, excluded_hours=j, n=count))
        for tag, n in enumerate(part["subset_n"].sum(0)[:8]):
            results["patterns"].append(
                dict(
                    period=period,
                    complete72=tag // 4,
                    complete48=(tag // 2) % 2,
                    complete24=tag % 2,
                    n=n,
                )
            )
        pairs(period, part, 28, results)
        if period == "1975-2025":
            pairs(period, part, 56, results)
    for name, rows in results.items():
        dump(out, name, rows)
    size = {k: len(v) for k, v in results.items()}
    save(out / "report.json", dict(inputs=sha(src / "summary.json"), rows=size))
    print(size)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("statistics", type=Path)
    p.add_argument("out", type=Path)
    cmd = p.parse_args()
    with threadpool_limits(limits=1):
        run(cmd.statistics, cmd.out)
