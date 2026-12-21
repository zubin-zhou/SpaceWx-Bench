"""Aligned decisions and an explicit release filter. No model is fitted here."""

import numpy as np
from panel import FALLBACKS, FIRST, schedule
from fit import EXTRA, label, require


def options(task):
    return FALLBACKS + (("persistence",) if task == "Dst" else ())


def panel(data, year, task, x, kp, cutoff):
    """Make only decisions whose outcome release precedes the supplied boundary."""
    short = schedule(year, task, 24)
    t = short[16:]
    require(
        np.array_equal(t, schedule(year, task, 48)[8:] + 24)
        and np.array_equal(t, schedule(year, task, 72) + 48),
        "Incomplete triple",
    )
    when = t + 24 + EXTRA[task]
    ok = when < cutoff
    require(ok.any() and when[ok].max() < cutoff and (ok[:-1] >= ok[1:]).all(), "Release mask")
    n = int(ok.sum())
    latest, mid, old = [data[task, k] for k in (24, 48, 72)]

    def get(d, key, start):
        return d[key][start : start + n]

    use48 = np.isfinite(get(mid, "strict", 8))
    strict = get(latest, "strict", 16)
    earlier = np.where(use48, get(mid, "strict", 8), get(old, "strict", 0))
    mean = np.where(use48, get(mid, "climate", 8), get(old, "climate", 0))
    reusable = ~np.isfinite(strict) & np.isfinite(earlier)
    active = use48 & reusable
    base = {name: get(latest, name, 16) for name in FALLBACKS}
    if task == "Dst":
        base["persistence"] = x[t[:n] - FIRST - 2, 0]
    # Early application cuts both history and training labels before indexing.
    limit = cutoff - FIRST
    y = label(task, t[:n] - FIRST, 24, x[:limit, 0], kp[:limit])
    require(
        len(y) == n and np.isfinite(y).all() and np.isfinite(list(base.values())).all(),
        "Training data",
    )
    return dict(
        when=when[:n],
        t=t[:n],
        y=y,
        ready=np.isfinite(strict),
        issued=strict,
        eligible=reusable,
        donor48=active,
        earlier=earlier,
        mean=mean,
        base=base,
    )
