"""Numerical audit of the four bulletin version tables. Requires NumPy.

Use the study output directory including ranges.csv. This implementation
runs the separate Python selector before reading observations. It uses
vector masks and matrix multiplication instead of the scalar score code.
"""

import argparse
from collections import defaultdict
from datetime import timedelta
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from control import replay, synthetic
from plan import aliases, PERIODS, TASKS, db
from extract import digest, dump, need, read
from study import b, SEALED

PAIRS = (("dual", "first"), ("dual", "ncei"), ("latest", "first"))


def tables(path):
    layout = dict(
        availability="minutes status",
        policies="task period minutes cycle policy",
        contrasts="task period minutes cycle a b support",
        ranges="task period minutes cycle a b omit",
    )
    data = {}
    for name, labels in layout.items():
        data[name] = {}
        for row in read(path / (name + ".csv")):
            key = tuple(row.pop(k) for k in labels.split())
            need(key not in data[name], "Repeated result")
            data[name][key] = row
    counts = defaultdict(int)

    def check(group, keys, **values):
        key = tuple(str(k) for k in keys)
        row = data[group].pop(key)
        need(values.keys() == row.keys(), "Missing fields " + str(values.keys() ^ row.keys()))
        for k, v in values.items():
            if v is None:
                need(row[k] == "", "Unexpected number")
            else:
                need(abs(float(row[k]) - v) < 2e-10, f"{group}/{key}/{k}: {row[k]} vs {v}")
        counts[group] += len(values)

    return data, check, counts


def coverage(check, selected, info):
    for minutes in (0, 1, 5, 60):
        picked = defaultdict(set)
        for (_, _, grace, _, policy), rows in selected.items():
            if grace == minutes:
                picked[policy].update(i for i, _, _ in rows)
        for status in ("retained", "chosen", "revision"):
            ids = {i for i, r in info.items() if r["status"] == status}
            own = possible = 0
            for i in ids:
                r = info[i]
                s = b.utc(r["scheduled_utc"])
                ready = b.utc(max(r["issued_utc"], r["stamp_utc"]))
                limit = min(s.replace(hour=12) + timedelta(days=1), b.utc("2026-09-29T12:30:00Z"))
                own += ready <= s + timedelta(minutes=minutes)
                possible += ready <= limit + timedelta(minutes=minutes)
            check(
                "availability",
                (minutes, status),
                files=len(ids),
                own=own,
                any_decision=possible,
                **{"used_" + k: len(ids & v) for k, v in picked.items()},
            )


def score(x, loss, event, mask, threshold):
    n = mask.sum()
    alert = x >= threshold
    return dict(
        n=n,
        positive=int(event[mask].sum()) if n else None,
        score=loss[mask].mean() if n else None,
        hits=int((alert & event & mask).sum()) if n else None,
        false_alarms=int((alert & ~event & mask).sum()) if n else None,
    )


def intervals(diff, changed, idx, mask, draws):
    q = draws.shape[1]
    size = np.bincount(idx[mask], minlength=q)
    vals = np.bincount(idx[mask], weights=diff[mask], minlength=q)
    active = np.unique(idx[mask & changed]).size
    total = size.sum()
    den = draws @ size
    usable = den > 0
    lo = hi = None
    if active >= 2 and usable.sum() >= 9500:
        boot = (draws[usable] @ vals) / den[usable]
        lo, hi = np.percentile(boot, (2.5, 97.5))
    keep = size < total
    jack = (vals.sum() - vals[keep]) / (total - size[keep])
    return dict(
        active_blocks=active,
        net_loss_blocks=np.sum(abs(vals) > 1e-12),
        nonempty=usable.sum(),
        low=lo,
        high=hi,
        delete_min=jack.min() if len(jack) else None,
        delete_max=jack.max() if len(jack) else None,
    )


def masks(i, j, a, c, x, z, cycle, origin):
    return dict(
        object=i != j,
        archive=(i * j != 0) & (origin[i] != origin[j]),
        cycle=a != c,
        value=x != z,
        gain_direct=(a == cycle) & (c < cycle),
        lose_direct=(c == cycle) & (a < cycle),
        from_backup=(c < 0) & (a >= 0),
        to_backup=(a < 0) & (c >= 0),
        from_older_to_direct=(c >= 0) & (c < cycle) & (a == cycle),
        same_cycle_value=(a == c) & (x != z),
    )


def curves(row, mask, kp, replaced, y, lx, delta, other):
    """Enumerate 27,001 or 10,001 shared values independently of the root solver."""
    n = mask.sum()
    inc = replaced & mask
    v = y[inc]
    points = np.linspace(0, 9, 27001) if kp else np.linspace(0, 1, 10001)
    extra = lx[inc].sum()
    unaffected = delta[mask & ~inc].sum()

    def grid(z):
        vec = np.full(len(z), unaffected + extra)
        for key, freq in zip(*np.unique(v, return_counts=True)):
            err = np.abs(z - key)
            vec -= freq * (err if kp else err**2)
        return vec / n

    curve = grid(points)
    lo, hi = (1, 3) if kp else (0, 0.10)
    center = 2 if kp else 0.05
    d, m, p = grid(np.array([center, lo, hi]))
    need(abs(d - delta[mask].mean()) < 1e-13, "Common backup")
    minimum, maximum = curve.min(), curve.max()
    if not kp and len(v):
        # The empirical proportion is a grid-free Brier maximizer for this envelope.
        maximum = grid(np.array([v.mean()]))[0]
        need(0 <= maximum - curve.max() + 1e-12 <= 2.51e-9, "Quadratic grid")
    left = right = None
    if maximum > 1e-13:
        left, right = (float(row[s]) for s in ("worse_left", "worse_right"))
        need(0 <= left < right <= points[-1], "Order of roots")
        inner = (points > left) & (points < right)
        exterior = (points < left) | (points > right)
        need((curve[inner] >= -1e-13).all() and (curve[exterior] <= 1e-13).all(), "Interval")
        if left > 0:
            need(abs(grid(np.array([left]))[0]) < 1e-12, "Lower boundary")
        if right < points[-1]:
            need(abs(grid(np.array([right]))[0]) < 1e-12, "Upper boundary")
    return dict(
        scheduled=n,
        default=d,
        alt_low=m,
        alt_high=p,
        incoming_loss=extra,
        min_gap=minimum,
        max_gap=maximum,
        worse_left=left,
        worse_right=right,
        include_left=int(curve[0] > 1e-13),
        include_right=int(curve[-1] > 1e-13),
        **{k: (u & mask).sum() for k, u in other.items()},
        **{
            k + "_contribution": delta[mask & other[k]].sum() / n
            for k in ("extra", "switched_slot", "switched_copy", "other")
        },
    )


def reasons(grid, minutes, cycle, info):
    # Gap class for the second arm on extra coverage. A timely stamp in
    # any one available earlier slot moves the decision past the issue gate.
    earliest = defaultdict(lambda: "Z")
    for r in info.values():
        k = r["archive"], r["scheduled_utc"]
        earliest[k] = min(earliest[k], r["issued_utc"])
    reasons = {}
    for name in ("ncei", "iem"):
        g = []
        for _, s, _ in grid:
            limit = b.stamp(db.clock(s[cycle]) + timedelta(minutes=minutes))
            first = min(earliest[name, t] for t in s[: cycle + 1])
            g.append(0 if first == "Z" else 1 if first > limit else 2)
        reasons[name] = np.array(g)
    return reasons


def audit(path, out):
    need(digest(path / "before-labels.json") == SEALED, "Sealed plans")
    selected, verified = replay(path)
    verified.update(synthetic())
    data, check, counts = tables(path)
    info = aliases()
    labels = np.array([""] + [r["status"] for r in info.values()])
    origin = np.array([""] + [r["archive"] for r in info.values()])
    coverage(check, selected, info)
    points = 0
    for task in TASKS:
        kp = task == "D4"
        cutoff = 5 if kp else 0.10
        for period in PERIODS:
            grid = list(b.schedule(task, period))
            y, amb = map(np.array, zip(*b.labels(task, period, grid)[0]))
            event = y >= 5 if kp else y == 1
            idx = np.array([q for _, _, q in grid])
            years = np.array([t[:4] for t, _, _ in grid])
            draws = np.asarray(b.draws(task, period))
            allrows = np.ones(len(grid), bool)
            for grace in (0, 1, 5, 60):
                for step in range(4):
                    reasons_for = reasons(grid, grace, step, info)
                    base = (task, period, grace, step)
                    plan = {}
                    for k in ("first", "latest", "dual", "ncei"):
                        i, s, v = np.array(selected[base + (k,)]).T
                        x = v / (3 if kp else 100)
                        loss = abs(x - y) ** (1 if kp else 2)
                        plan[k] = i, s, x, loss
                        stats = {}
                        for label, mask in (("direct", s == step), ("complete", allrows)):
                            for t, z in score(x, loss, event, mask, cutoff).items():
                                stats[label + "_" + t] = z
                        check(
                            "policies",
                            base + (k,),
                            scheduled=len(grid),
                            direct=(s == step).sum(),
                            older=((s >= 0) & (s < step)).sum(),
                            backup=(i == 0).sum(),
                            ncei=(origin[i] == "ncei").sum(),
                            iem=(origin[i] == "iem").sum(),
                            later_iem=(labels[i] == "revision").sum(),
                            **stats,
                        )
                    for a, c in PAIRS:
                        i, s, x, lx = plan[a]
                        j, t, z, lz = plan[c]
                        delta = lx - lz
                        m = masks(i, j, s, t, x, z, step, origin)
                        key = base + (a, c)
                        for mode, mask in (
                            ("paired_direct", (s == step) & (t == step)),
                            ("complete", allrows),
                        ):
                            first = score(x, lx, event, mask, cutoff)
                            second = score(z, lz, event, mask, cutoff)
                            n = mask.sum()
                            rates = {}
                            for label, v in (("a", first), ("b", second)):
                                for name in ("score", "hits", "false_alarms"):
                                    rates[label + "_" + name] = v[name]
                            for name in ("hits", "false_alarms"):
                                rates[name + "_delta"] = first[name] - second[name] if n else None
                            lo = hi = num = None
                            if n and not kp:
                                alt = (x - z) * (x + z - 2 * (1 - y))
                                num = (amb & mask & (x != z)).sum()
                                diff = np.where(amb, alt, delta)
                                lo = np.minimum(delta, diff)[mask].mean()
                                hi = np.maximum(delta, diff)[mask].mean()
                            check(
                                "contrasts",
                                key + (mode,),
                                n=n,
                                events=first["positive"],
                                **{"changed_" + k: (p & mask).sum() for k, p in m.items()},
                                **rates,
                                delta=delta[mask].mean() if n else None,
                                uncertain_active=num,
                                minimum=lo,
                                maximum=hi,
                                **intervals(delta, x != z, idx, mask, draws),
                            )
                        extra = (j == 0) & (i != 0)
                        need(np.all((j == 0) | (i != 0)) and np.all(s >= t), "Superset of coverage")
                        gate = reasons_for["ncei" if c == "ncei" else "iem"]
                        flags = dict(
                            extra=extra,
                            switched_slot=(j != 0) & (s != t),
                            switched_copy=(i != j) & (s == t),
                            other=(i == j),
                            absent=extra & (gate == 0),
                            issued_late=extra & (gate == 1),
                            archive_late=extra & (gate == 2),
                            events=extra & event,
                            hits=extra & event & (x >= cutoff),
                            false_alarms=extra & (~event) & (x >= cutoff),
                        )
                        for omit in (
                            ["none", "2023", "2024", "2025"] if period == "2023-25" else ["none"]
                        ):
                            what = key + (omit,)
                            row = data["ranges"][tuple(map(str, what))]
                            d = curves(row, years != omit, kp, extra, y, lx, delta, flags)
                            points += 27001 if kp else 10001
                            check("ranges", what, **d)
    need(not any(data.values()), "Unchecked records")
    verified.update(quantities=dict(counts), backup_grid_values=points)
    dump(out, verified)
    print(verified)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("study", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    audit(a.study, a.out)
