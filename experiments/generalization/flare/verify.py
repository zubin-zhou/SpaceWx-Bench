"""Frozen D5 schedule and probability scores. Dates mean UTC target days."""

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score
from threadpoolctl import threadpool_limits

from read_bulletins import HERE, KP, FIRST, END, lock, need, cycles, digest

PANEL = "0920d9749a1978e51c239e0aadd6994f75839498420097496180ea32f09d0352"
CLOCKS = {
    "wmo_5": ("iem", True, 5),
    "wmo_0": ("iem", True, 0),
    "wmo_1": ("iem", True, 1),
    "wmo_60": ("iem", True, 60),
    "header": ("ncei", False, 0),
    "modified_5": ("ncei", True, 5),
}
PERIODS = {"2023-25": slice(0, 1096), "2026": slice(1096, 1369)}
EDGES = [(1, 0), (2, 1), (3, 2), (3, 0)]
BACKUPS = [0.05, 0.0, 0.10]
LIMITS = [0, 0.01, 0.025, 0.05, 0.1, 0.2, 0.4, 0.6, 0.8, 1.000001]
CALENDAR = pd.date_range(FIRST, END, inclusive="left", tz="UTC")
SECONDS = 10**9


def sealed():
    lock()
    file = HERE / "panel.json"
    need(digest(file) == PANEL, "D5 lock")
    for name, h in json.loads(file.read_bytes()).items():
        need(digest(HERE / name) == h, "D5 identity " + name)


def schedule():
    """Construct the template even when no observations exist."""
    keys = [(t, u, j) for u, j, t, _ in cycles()]
    return pd.DataFrame(keys, columns=["scheduled_utc", "target_utc", "cycle"])


def ns(s):
    return pd.to_datetime(s, utc=True).array.as_unit("ns").asi8.reshape(-1, 4)


def routes(p, issued, slots, delay):
    """Apply a common delay to each deadline. Index -1 indicates no eligible copy."""
    deadlines = slots + delay * 60 * SECONDS
    need(np.all(deadlines[:, 1:] > deadlines[:, :-1]), "Deadline order")
    direct = np.where(issued <= deadlines, p, np.nan)
    final = np.full_like(p, np.nan)
    choices = np.full(p.shape, -1, dtype=int)
    for d in range(4):
        for k in range(d + 1):
            keep = np.isfinite(p[:, k]) & (issued[:, k] <= deadlines[:, d])
            choices[keep, d] = k
            final[keep, d] = p[keep, k]
        need(np.array_equal(choices[:, d] == d, np.isfinite(direct[:, d])), "Wrong priority")
    return direct, final, choices


def load_forecasts():
    sealed()
    frame = pd.read_csv(HERE / "forecasts.csv")
    key = schedule()
    slots = ns(key.scheduled_utc)
    need(len(frame) == 2 * len(key), "Slot count")
    data = {}
    for name in ("ncei", "iem"):
        f = frame[frame.archive == name].reset_index(drop=True)
        need(
            key.equals(f[list(key)]) and np.array_equal(f.state == "ok", f.r3_pct.notna()),
            "Forecast roster",
        )
        need((f.r3_pct.dropna().between(0, 100)).all(), "Probability domain")
        need(
            (f.r3_pct.notna() == f.issued_utc.notna()).all()
            and (f.r3_pct.notna() == f.archive_utc.notna()).all(),
            "Clock status",
        )
        data[name] = f
    result = {}
    for mode, (archive, two, delay) in CLOCKS.items():
        f = data[archive]
        issue = ns(f.issued_utc)
        if two:
            issue = np.maximum(issue, ns(f.archive_utc))
        result[mode] = routes(f.r3_pct.to_numpy().reshape(-1, 4) / 100, issue, slots, delay)
    return data, result


def labels():
    f = pd.read_csv(HERE / "data/days.csv")
    need(np.array_equal(f.target_utc, CALENDAR.strftime("%Y-%m-%dT%H:%M:%SZ")), "Outcomes")
    for n in ["flux", "code", "start", "edited", "uncertain"]:
        need(
            np.isin(f[n].dropna(), [0, 1]).all() and (n == "edited" or f[n].notna().all()),
            "Binary labels",
        )
    return f


def bootstrap(index):
    yr = index.year.to_numpy()
    group = yr * 100 + (index.dayofyear.to_numpy() - 1) // 28
    keys, code = np.unique(group, return_inverse=True)
    random = np.random.default_rng(141201)
    draw = []
    for y in np.unique(yr):
        n = (keys // 100 == y).sum()
        draw.append(random.multinomial(n, np.full(n, 1 / n), size=10000))
    return code, np.column_stack(draw)


def metric(p, y):
    valid = np.isfinite(y) & np.isfinite(p)
    n = int(valid.sum())
    if not n:
        return dict(n=0)
    a, b = p[valid], y[valid]
    z = np.clip(a, 1e-6, 1.0 - 1e-6)
    return dict(
        n=n,
        positive=int(b.sum()),
        mean=a.mean(),
        rate=b.mean(),
        brier=np.mean((a - b) ** 2),
        log_loss=-np.mean(b * np.log(z) + (1 - b) * np.log1p(-z)),
        average_precision=average_precision_score(b, a) if b.any() else None,
    )


def gap(p, q, y, blocks):
    """q minus p on a fixed roster. The revision identity is checked before rounding."""
    valid = np.isfinite(p) & np.isfinite(q) & np.isfinite(y)
    changed = valid & (p != q)
    n = int(valid.sum())
    obj = dict(
        n=n,
        changed=int(changed.sum()),
        higher=int((changed & (q > p)).sum()),
        lower=int((changed & (q < p)).sum()),
    )
    if not n:
        return obj
    d = np.where(valid, (q - y) ** 2 - (p - y) ** 2, 0)
    step = (q - p)[valid]
    square = np.mean(step**2)
    correction = 2 * np.mean(step * (y - p)[valid])
    need(abs(d.sum() / n - (square - correction)) < 1e-12, "Brier identity")
    ix, draw = blocks
    k = draw.shape[1]
    # The archived probabilities and all backups are integer percentages.
    # Sum exact squared-percentage differences before dividing. BLAS can
    # otherwise round the last displayed digit of a paired interval differently.
    need(
        all(
            np.allclose(100 * x, np.rint(100 * x), rtol=0, atol=1e-12) for x in (p[valid], q[valid])
        ),
        "Nonintegral percent",
    )
    scaled = np.rint(10_000 * d).astype(np.int64)
    need(np.allclose(d, scaled / 10_000, rtol=0, atol=1e-14), "Nonintegral Brier contrast")
    sums = np.zeros((k, 2), dtype=np.int64)
    np.add.at(sums, ix, np.column_stack([scaled, valid]))
    active = len(set(ix[changed]))
    obj.update(
        positive=int(y[valid].sum()),
        improved=int((d < 0).sum()),
        worsened=int((d > 0).sum()),
        older=np.mean((p[valid] - y[valid]) ** 2),
        newer=np.mean((q[valid] - y[valid]) ** 2),
        delta=d.sum() / n,
        changed_delta=d[changed].mean() if changed.any() else None,
        step_squared=square,
        twice_alignment=correction,
        active_blocks=active,
    )
    draws = draw @ sums
    ok = draws[:, 1] > 0
    obj["nonempty"] = int(ok.sum())
    if active >= 2 and ok.mean() >= 0.95:
        obj["low"], obj["high"] = np.quantile(draws[ok, 0] / draws[ok, 1] / 10_000, [0.025, 0.975])
    leave = sums.sum(0) - sums
    if (leave[:, 1] > 0).all():
        obj["delete_min"], obj["delete_max"] = np.quantile(
            leave[:, 0] / leave[:, 1] / 10_000, [0, 1]
        )
    return obj


def ambiguity(p, q, y, uncertain):
    ok = np.isfinite(p) & np.isfinite(q)
    known = ok & ~uncertain
    u = ok & uncertain
    base = np.sum((q[known] - y[known]) ** 2 - (p[known] - y[known]) ** 2)
    a = q[u] ** 2 - p[u] ** 2
    b = (1 - q[u]) ** 2 - (1 - p[u]) ** 2
    n = int(ok.sum())
    out = dict(n=n, ambiguous=int(u.sum()), active=int(np.sum(u & (p != q))))
    if n:
        out.update(
            minimum=(base + np.minimum(a, b).sum()) / n, maximum=(base + np.maximum(a, b).sum()) / n
        )
        value = np.mean((q[ok] - y[ok]) ** 2 - (p[ok] - y[ok]) ** 2)
        need(out["minimum"] - 1e-12 <= value <= out["maximum"] + 1e-12, "Truth outside range")
    return out


def reliability(p, y):
    for left, right in zip(LIMITS, LIMITS[1:]):
        keep = (p >= left) & (p < right) & np.isfinite(y)
        yield dict(
            low=left,
            high=min(right, 1.0),
            n=int(keep.sum()),
            probability=p[keep].mean() if keep.any() else None,
            frequency=y[keep].mean() if keep.any() else None,
        )


def actions(p, y):
    valid = np.isfinite(p) & np.isfinite(y)
    n = int(valid.sum())
    for threshold in (0.05, 0.1, 0.2, 0.5):
        a = valid & (p >= threshold)
        b = valid & (y == 1)
        hits = int((a & b).sum())
        misses = int(b.sum()) - hits
        false = int(a.sum()) - hits
        yield dict(
            threshold=threshold,
            n=n,
            hits=hits,
            misses=misses,
            false_alarms=false,
            correct_negatives=n - hits - misses - false,
        )


def kp_wmo(selected):
    """The D4 primary fifth-minute comparison on exactly these days, integer thirds."""
    wire = pd.read_csv(KP / "wire.csv")
    wire = wire[wire.state == "chosen"].set_index("scheduled_utc", verify_integrity=True)
    matrix = np.stack(
        [wire[[f"day{d}_h{k:02d}" for k in range(0, 24, 3)]].to_numpy() for d in (2, 1)], axis=1
    )
    keys = wire.index.get_indexer(schedule().scheduled_utc).reshape(-1, 4)
    result = np.full((len(keys), 4, 8), 6, dtype=int)
    for c in range(4):
        pick = selected[:, c]
        day = np.where(pick >= 0)[0]
        source = keys[day, pick[day]]
        need((source >= 0).all(), "R3 and Kp schedule discrepancy")
        result[day, c] = matrix[source, pick[day] // 2]
    target = []
    for panel, name in [("data", "panel.json"), ("data-2026", "later.json")]:
        file = KP / panel / "observations.csv"
        need(digest(file) == json.loads((KP / name).read_bytes())[file.name], "Kp truth")
        target.extend(pd.read_csv(file).kp_thirds.to_list())
    return np.abs(result - np.asarray(target).reshape(-1, 1, 8)).sum(axis=2)


def export(dest, values):
    dest.mkdir(parents=True, exist_ok=False)
    for name, v in values.items():
        pd.DataFrame(v).to_csv(
            dest / (name + ".csv"), index=False, mode="x", lineterminator="\n", float_format="%.12g"
        )


def score(out):
    data, forecasts = load_forecasts()
    obs = labels()
    kp = kp_wmo(forecasts["wmo_5"][2])
    outputs = {
        n: []
        for n in (
            "overlap",
            "scores",
            "changes",
            "verification",
            "calibration",
            "alerts",
            "joint",
            "bounds",
            "coverage",
        )
    }
    for period, part in PERIODS.items():
        y = obs.flux.to_numpy()[part]
        uncertain = obs.uncertain.to_numpy(bool)[part]
        b = bootstrap(CALENDAR[part])
        a, h = [d.r3_pct.to_numpy().reshape(-1, 4)[part] for d in data.values()]
        for j in range(4):
            pair = np.isfinite(a[:, j]) & np.isfinite(h[:, j])
            outputs["overlap"].append(
                dict(
                    period=period,
                    cycle=j,
                    days=len(y),
                    ncei=int(np.isfinite(a[:, j]).sum()),
                    iem=int(np.isfinite(h[:, j]).sum()),
                    both=int(pair.sum()),
                    different=int((pair & (a[:, j] != h[:, j])).sum()),
                )
            )
        for const in BACKUPS:
            outputs["scores"].append(
                dict(
                    period=period,
                    clock="constant",
                    cycle=-1,
                    backup=const,
                    **metric(np.full(len(y), const), y),
                )
            )
        for mode, setup in forecasts.items():
            direct, last, selected = (v[part] for v in setup)
            context = dict(period=period, clock=mode)
            for j in range(4):
                source = selected[:, j]
                outputs["coverage"].append(
                    dict(
                        **context,
                        cycle=j,
                        days=len(y),
                        direct=int((source == j).sum()),
                        back=int(((source >= 0) & (source < j)).sum()),
                        default=int((source < 0).sum()),
                    )
                )
            for default in [None, *BACKUPS]:
                p = direct if default is None else np.where(selected >= 0, last, default)
                tags = dict(**context, backup="direct" if default is None else default)
                for j in range(4):
                    group = dict(**tags, cycle=j)
                    outputs["scores"].append(dict(**group, **metric(p[:, j], y)))
                    outputs["calibration"].extend(
                        dict(**group, **z) for z in reliability(p[:, j], y)
                    )
                    outputs["alerts"].extend(dict(**group, **z) for z in actions(p[:, j], y))
                for j, i in EDGES:
                    group = dict(**tags, new=j, old=i)
                    x, z = p[:, i], p[:, j]
                    same = selected[:, j] == selected[:, i]
                    row = gap(x, z, y, b)
                    row["source_changes"] = int(((~same) & np.isfinite(x) & np.isfinite(z)).sum())
                    outputs["changes"].append(dict(**group, **row))
                    outputs["bounds"].append(dict(**group, **ambiguity(x, z, y, uncertain)))
                    for definition in ("code", "start", "edited"):
                        outputs["verification"].append(
                            dict(
                                **group,
                                label=definition,
                                **gap(x, z, obs[definition].to_numpy()[part], b),
                            )
                        )
                    if mode == "wmo_5" and default == 0.05:
                        ks = np.sign(kp[part, j] - kp[part, i])
                        ps = np.sign((z - y) ** 2 - (x - y) ** 2)
                        for kc in (-1, 0, 1):
                            for pc in (-1, 0, 1):
                                keep = (ks == kc) & (ps == pc)
                                outputs["joint"].append(
                                    dict(
                                        period=period,
                                        new=j,
                                        old=i,
                                        kp_delta_sign=kc,
                                        brier_delta_sign=pc,
                                        days=int(keep.sum()),
                                        positive=int(y[keep].sum()),
                                    )
                                )
    export(out, outputs)
    print(
        "D5",
        len(obs),
        "UTC days",
        len(outputs["changes"]),
        "contrasts",
        len(outputs["verification"]),
        "alternative-label checks",
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("out", type=Path)
    with threadpool_limits(limits=1):
        score(p.parse_args().out)
