"""Convert locked inputs and predictions to additive blocks for publication and independent reuse."""

from argparse import ArgumentParser
import csv
import json
import math

import numpy as np
from threadpoolctl import threadpool_limits

from panel import (
    HERE,
    PLAN,
    arguments,
    forecasts,
    support,
    FIRST,
    TASKS,
    K,
    FALLBACKS,
    schedule,
    hour,
    stamp,
    require,
)
from policy import panel, options
from fit import digest, label, save

POLICY = "82dba96cc29a431725538d6e96a419c32e37f531c1a35e725fd74bd7f83b6410"


def write(file, items):
    with file.open("x", encoding="utf8", newline="") as stream:
        g = csv.DictWriter(stream, fieldnames=list(items[0]), lineterminator="\n")
        g.writeheader()
        g.writerows(items)


def product_sum(x, y):
    """Round each product once and sum with the same precision across BLAS kernels."""
    require(x.ndim == 1 and x.shape == y.shape, "Moment alignment")
    return math.fsum((x * y).tolist())


def lead_rows(history, year, task, x, kp):
    for k in K:
        pred = history[task, k]
        times = schedule(year, task, k)
        y = label(task, times - FIRST, k, x[:, 0], kp)
        for name in ("strict", *FALLBACKS):
            v = pred[name]
            mask = np.isfinite(v)
            err = v[mask] - y[mask]
            yield dict(
                year=year,
                task=task,
                lead=k,
                model=name,
                scheduled=len(y),
                direct=int(mask.sum()),
                sq=product_sum(err, err),
                absolute=float(abs(err).sum()),
                positives=int(y[mask].sum()) if task == "entry" else "",
                predicted=float(v[mask].sum()) if task == "entry" else "",
            )


def moments(history, year, task, x, kp):
    d = panel(history, year, task, x, kp, hour(year + 1) + 30)
    block = (d["t"] - hour(year)) // (28 * 24)
    next_year = d["when"] < hour(year, 12, 5)
    # Split at the label release boundary for verifying weights. Rejoin before resampling.
    part = 2 * block + (~next_year).astype(int)
    for token in np.unique(part):
        group = part == token
        use = d["eligible"][group]
        meta = dict(
            year=year,
            task=task,
            block=int(token // 2),
            trainable=int(token % 2 == 0),
            last_release=stamp(d["when"][group].max()),
            n=int(group.sum()),
            failed=int((~d["ready"][group]).sum()),
            use48=int(d["donor48"][group].sum()),
            use72=int((use & ~d["donor48"][group]).sum()),
        )
        for name in options(task):
            current = np.where(d["ready"][group], d["issued"][group], d["base"][name][group])
            e = current - d["y"][group]
            a = d["earlier"][group][use] - current[use]
            m = d["mean"][group][use] - current[use]
            # Sum (e + u*a + v*m)^2 over every measured decision, including unchanged ones.
            yield dict(
                **meta,
                fallback=name,
                s0=product_sum(e, e),
                ga=product_sum(a, e[use]),
                gm=product_sum(m, e[use]),
                aa=product_sum(a, a),
                am=product_sum(a, m),
                mm=product_sum(m, m),
            )


def later_kp(kp, last):
    evidence = {}
    for year, path in [(2023, "data"), (2026, "data-2026")]:
        if year > last:
            continue
        p = HERE.parent / "kp" / path / "observations.csv"
        with p.open(encoding="utf8", newline="") as f:
            data = list(csv.DictReader(f, strict=True))
        start = hour(year)
        end = hour(2026) if year == 2023 else hour(2026, 10, 1)
        require(
            [stamp(t) for t in range(start, end, 3)] == [r["target_utc"] for r in data], "GFZ grid"
        )
        gfz = np.array([int(r["kp_thirds"]) for r in data])
        omni = np.rint(kp[start - FIRST : end - FIRST : 3] * 3)
        evidence[path] = dict(
            n=len(data),
            changed=int((omni != gfz).sum()),
            max_difference_thirds=int(abs(gfz - omni).max()),
            sha256=digest(p),
        )
    return evidence


def run(a):
    spec = json.loads((a.policy / "policy.json").read_bytes())
    require(
        spec["protocol"] == PLAN and digest(a.policy / "weights.csv") == spec["sha256"] == POLICY,
        "Sealed rule",
    )
    x, kp = support(a, a.end)
    leads, blocks = [], []
    for year, history in forecasts(a, through=a.end):
        for task in TASKS:
            leads.extend(lead_rows(history, year, task, x, kp))
            blocks.extend(moments(history, year, task, x, kp))
    a.out.mkdir(exist_ok=False, parents=True)
    write(a.out / "blocks.csv", blocks)
    write(a.out / "horizons.csv", leads)
    save(
        a.out / "summary.json",
        dict(
            protocol=PLAN,
            first=1975,
            last=a.end,
            policy=POLICY,
            blocks=len(blocks),
            horizons=len(leads),
            verifications=later_kp(kp, a.end),
            files={f.name: digest(f) for f in sorted(a.out.glob("*.csv"))},
        ),
    )
    print(len(blocks), len(leads), sum(r["scheduled"] for r in leads if r["model"] == "native"))


if __name__ == "__main__":
    p = arguments(ArgumentParser(description=__doc__), scoring=True)
    from pathlib import Path

    p.add_argument("--policy", required=True, type=Path)
    p.add_argument("--end", type=int, choices=(2025, 2026), required=True)
    with threadpool_limits(limits=1):
        run(p.parse_args())
