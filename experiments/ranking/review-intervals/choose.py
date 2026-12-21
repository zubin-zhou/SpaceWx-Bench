"""Choose and seal the targets without reading the concealed labels as selection inputs."""

import argparse
import hashlib
from pathlib import Path
import numpy as np

from cases import data, DESIGN, check, panels, proof, sha
from audit_files import now, save
from decision_intervals import decision, certified, peak


def arguments(description):
    p = argparse.ArgumentParser(description=description)
    p.add_argument("--run", type=Path, required=True, help="Existing 75-table paper run")
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path, help="Defaults to RUN/inputs")
    a = p.parse_args()
    a.cache = a.cache or a.run / "inputs"
    a.panel = a.run / "transfer"
    a.proof = proof(a.run)
    return a


def seal(arrays):
    h = hashlib.sha256()
    for k in sorted(arrays):
        a = arrays[k]
        check(a.ndim == 2 and a.shape[1] == 11 and a.dtype.str == "<i8", "Selection schema")
        h.update(k.encode("ascii") + b"\0" + a.tobytes("C"))
    return h.hexdigest()


def limits_at_hidden(base, b, box):
    lo, hi = box
    return base + np.where(b > 0, b * lo, b * hi)


def decide(a, b, spread, box, left_y, right_y, left_gap, right_gap):
    # Only two visible slices are provided. The masks are contiguous in
    # the observed series. No full-sample gap with a subtraction is used.
    low = limits_at_hidden(a, b, box)
    prior = left_gap + right_gap + low.sum(axis=0)
    if (certified(prior) >= 0).all():
        # All admissible readings work, so length and empirical count tie.
        width = spread.sum(axis=1)
        i = int(peak(width, relative=True).argmax())
        picks = (i, i, i, *(int(peak(v, relative=True).argmax()) for v in spread.T))
        return 1, 1, picks, None
    visible = np.concatenate([left_y, right_y])
    left, right, mass, _, picks = decision(prior, b, box, visible, spread)
    return 0, int(mass.max() > 0), picks, (left, right)


def exposed(a, b, spread, readings, box, mask):
    """Rebuild an input without using any masked measurement."""
    ids = np.flatnonzero(~mask)
    visible = readings[ids]
    gaps = a[ids] + b[ids] * visible[:, None, None, None]
    x = gaps.sum(axis=0)
    return decide(a[mask], b[mask], spread[mask], box, visible, visible[:0], x, np.zeros_like(x))


def compact(intervals, picks, box, store, window=0):
    if intervals is None:
        return
    left, right = intervals
    for h in sorted(set(picks)):
        for i, j in zip(*np.nonzero(np.maximum(left[h], box[0]) < np.minimum(right[h], box[1]))):
            store.append((window, h, i, j, left[h, i, j], right[h, i, j]))


def selection(x, days):
    n = len(x.t)
    a, b, spread = x.inputs()
    gaps = a + b * x.y[:, None, None, None]
    shape = (n + 1, *gaps.shape[1:])
    prefix = np.zeros(shape)
    suffix = np.zeros(shape)
    prefix[1:] = gaps.cumsum(axis=0)
    suffix[:-1] = gaps[::-1].cumsum(axis=0)[::-1]
    ends = np.searchsorted(x.t, x.t + 24 * days)
    plan = np.empty((n, 11), dtype="<i8")
    records = []
    next_start = x.t[0]
    probes = 0
    for i, j in enumerate(ends):
        before, possible, picks, intervals = decide(
            a[i:j], b[i:j], spread[i:j], x.limits, x.y[:i], x.y[j:], prefix[i], suffix[j]
        )
        if i in (0, n // 2, n - 1) or (x.phase == "00" and not before):
            # Remove or corrupt the hidden targets and compare decisions.
            m = np.zeros(n, dtype=bool)
            m[i:j] = True
            y = x.y.copy()
            y[m] = np.nan
            one = exposed(a, b, spread, y, x.limits, m)
            y[m] = 1.0e20
            two = exposed(a, b, spread, y, x.limits, m)
            check(
                one[:3] == two[:3] == (before, possible, picks),
                "Selection depends on withheld readings",
            )
            probes += 1
        disjoint = x.t[i] >= next_start
        if disjoint:
            next_start = x.t[i] + days * 24
        plan[i] = [x.t[i], j - i, before, possible, disjoint, *picks, len(records)]
        compact(intervals, picks, x.limits, records, i)
    return plan, np.asarray(records, dtype="<f8").reshape((-1, 6)), probes


def natural(x):
    a, b, s = x.inputs()
    m = np.isnan(x.y)
    check(m.any(), "No natural gaps")
    before, possible, picks, intervals = exposed(a, b, s, x.y, x.limits, m)
    records = []
    compact(intervals, picks, x.limits, records)
    row = np.array([[x.t[0], m.sum(), before, possible, 0, *picks, 0]], dtype="<i8")
    return row, np.asarray(records, dtype="<f8").reshape((-1, 6))


def load(a):
    d = data(a.out / "sealed.json")
    check(d["plan"] == DESIGN and d["run"] == a.proof, "Wrong study inputs")
    for key in ["choices", "intervals"]:
        p = a.out / ("choices-local.npz" if key == "choices" else "bounds-local.npz")
        check(sha(p) == d[key], "Altered selections or ranges")
    with np.load(a.out / "choices-local.npz", allow_pickle=False) as src:
        plans = {k: src[k] for k in src.files}
    check(seal(plans) == d["decisions"], "Decision digest mismatch")
    return plans


def main(a):
    a.out.mkdir(exist_ok=False, parents=True)
    plans, intervals = {}, {}
    probes = windows = natural_count = 0
    for x in panels(a):
        if np.isnan(x.y).any():
            plans[x.key(0)], intervals[x.key(0)] = natural(x)
            natural_count += 1
        if x.phase == "pooled":
            continue
        if x.phase in ("00", "grid"):
            print("Selection", x.panel, x.spec, flush=True)
        y = x.measure()
        for days in (7, 27):
            key = x.key(days)
            plans[key], intervals[key], num = selection(y, days)
            probes += num
            windows += len(y.t)
    check(windows == 95190 + 4 * (671 + 8760), "Mask totals changed")
    check(natural_count == 102, "Natural schedule count changed")
    np.savez_compressed(a.out / "choices-local.npz", **plans)
    np.savez_compressed(a.out / "bounds-local.npz", **intervals)
    save(
        a.out / "sealed.json",
        dict(
            plan=DESIGN,
            run=a.proof,
            finished=now(),
            windows=windows,
            genuine_schedules=natural_count,
            removed_or_poisoned=probes,
            decisions=seal(plans),
            columns=[
                "start_hour",
                "count",
                "already",
                "possible",
                "nonoverlap",
                "length",
                "empirical",
                "width",
                "first",
                "second",
                "range_start",
            ],
            choices=sha(a.out / "choices-local.npz"),
            intervals=sha(a.out / "bounds-local.npz"),
        ),
    )
    print("Sealed", windows, "windows and", natural_count, "natural schedules")


if __name__ == "__main__":
    main(arguments(__doc__))
