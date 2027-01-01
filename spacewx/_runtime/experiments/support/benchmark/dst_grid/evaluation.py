"""Calendar-first Dst scoring. Lower error is better. Every timestamp is a UTC hour."""
from __future__ import annotations
import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from hashlib import sha256
from io import StringIO
import json
import math
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
FIELDS = ("issue_utc", "target_utc", "prediction")
SEED = 314159
YEARS = (2023, 2024, 2025)
MAY = "2024-05-10T19:00:00Z"


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode()
    with path.open("xb") as f:
        f.write(raw)


def expected_file(run, name):
    signatures = json.loads((ROOT / "identities.json").read_bytes())
    p = run / name
    if digest(p) != signatures[name]:
        raise ValueError(f"Rebuild the frozen calendar data: {name} differs from its registered digest")
    return p


@dataclass
class Panel:
    schedule: str
    keys: list
    year: np.ndarray
    truth: np.ndarray
    persistence: np.ndarray
    legacy: np.ndarray
    gaps: np.ndarray
    episode: np.ndarray
    grid: np.ndarray
    signature: str

    @classmethod
    def read(cls, run, schedule="grid"):
        path = expected_file(run, f"inputs/{schedule}.csv")
        with path.open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f, strict=True))
        keys = [(r["issue_utc"], r["target_utc"]) for r in rows]
        start = datetime(2023, 1, 1)
        step = 3 if schedule == "grid" else 1
        if len(keys) != 26280 // step:
            raise ValueError("Incomplete calendar")
        for index, key in enumerate(keys):
            time = start + timedelta(hours=step * index)
            if key != tuple((time + timedelta(hours=h)).strftime("%Y-%m-%dT%H:%M:%SZ") for h in (0, 24)):
                raise ValueError(f"Incorrect issue/target at position {index}")
        get = lambda field: np.array([r[field] for r in rows])
        truth = np.array([float(r["truth_nt"]) if r["truth_nt"] else np.nan for r in rows])
        latest = get("latest_dst").astype(float)
        if np.isinf(truth).any() or not np.isfinite(latest).all():
            raise ValueError("Nonfinite verification or incomplete persistence reference")
        return cls(schedule, keys, np.array([int(i[:4]) for i, _ in keys]), truth, latest,
                   get("legacy_member") == "1", get("missing_cells").astype(int) > 0,
                   get("episode_id"), np.arange(len(keys)) * step % 3 == 0, digest(path))


def load_submission(path, panel, partial=True):
    data = path.read_bytes()
    stream = StringIO(data.decode("utf-8-sig"), newline="")
    reader = csv.reader(stream, strict=True)
    if tuple(next(reader, ())) != FIELDS:
        raise ValueError(f"Require {','.join(FIELDS)}")
    keys = {key: j for j, key in enumerate(panel.keys)}
    pred = np.full(len(keys), np.nan)
    for line, row in enumerate(reader, 2):
        if len(row) != 3 or tuple(row[:2]) not in keys:
            raise ValueError(f"Unknown or malformed UTC issue and target at line {line}")
        j = keys[tuple(row[:2])]
        if not np.isnan(pred[j]):
            raise ValueError(f"Duplicate forecast at line {line}")
        x = float(row[2])
        if not math.isfinite(x) or not math.isfinite(x*x):
            raise ValueError("Supply finite predictions with finite squared loss, or omit a missing issue")
        pred[j] = x
    if not partial and np.isnan(pred).any():
        raise ValueError("Incomplete submission. Use --partial to report omissions and score the fixed fallback")
    return pred, sha256(data).hexdigest()


def masks(p):
    keep = np.ones(len(p.keys), dtype=bool)
    yield "calendar", keep, False
    yield "legacy", p.legacy, False
    yield "added_grid", p.grid & ~p.legacy, False
    if p.schedule == "hourly":
        yield "off_grid", ~p.grid, False
        yield "three_hour_grid", p.grid, False
    for y in YEARS:
        yield str(y), p.year == y, False
    yield "incomplete", p.gaps, False
    yield "complete", ~p.gaps, False
    yield "without_may2024", p.episode != MAY, False
    yield "may2024_episode", p.episode == MAY, True
    for cutoff in (100, 200):
        storm = p.truth <= -cutoff
        yield f"dst_le_minus_{cutoff}", storm, True
        yield f"dst_le_minus_{cutoff}_incomplete", storm & p.gaps, True
        yield f"dst_le_minus_{cutoff}_without_may2024", storm & (p.episode != MAY), True


def interval(draws, n, n_groups):
    keep = draws[:, 0] > 0
    usable = int(keep.sum())
    ci = None
    if n_groups >= 2 and usable >= 0.95*n:
        a, b = np.sqrt(draws[keep, 1:] / draws[keep, :1]).T
        ci = np.quantile(a-b, [0.025, 0.975]).tolist()
    return dict(draws=n, valid=usable, groups=n_groups, delta_ci95_nt=ci)


def calendar_bootstrap(p, table):
    rng = np.random.default_rng(SEED)
    reps = 4000
    result = np.zeros((reps, 3))
    width = 28 * (8 if p.schedule == "grid" else 24)
    occupied = 0
    for year in YEARS:
        values = table[p.year == year]
        size = len(values)
        blocks, tail = divmod(size, width)
        # Sample moving starts on the complete time axis, including unscored slots.
        starts = rng.integers(0, size, size=(reps, blocks + int(tail > 0)))
        occupied += int(np.count_nonzero(np.add.reduceat(values[:, 0], np.arange(0, size, width))))
        prefix = np.vstack((np.zeros(3), np.cumsum(np.vstack((values, values[:width])), axis=0)))
        head = starts[:, :blocks]
        result += (prefix[head+width] - prefix[head]).sum(axis=1)
        if tail:
            last = starts[:, -1]
            result += prefix[last+tail] - prefix[last]
    return dict(unit="28-day circular blocks within issue year", **interval(result, reps, occupied))


def episode_diagnostics(p, table, use):
    keys, inv = np.unique(p.episode[use], return_inverse=True)
    if "" in keys:
        raise ValueError("Storm row lacks an episode")
    count = len(keys)
    totals = np.zeros((count, 3))
    np.add.at(totals, inv, table[use])
    ix = np.random.default_rng(SEED).integers(0, count, size=(10000, count))
    boot = interval(totals[ix].sum(axis=1), 10000, count)
    m = totals[:, 1:] / totals[:, :1]
    a, b = np.sqrt(m.mean(axis=0))
    drop = None
    if count > 1:
        remaining = totals.sum(axis=0) - totals
        ra, rb = np.sqrt(remaining[:, 1:]/remaining[:, :1]).T
        drop = [float(np.min(ra-rb)), float(np.max(ra-rb))]
    return dict(unit="episode", **boot, equal_episode_rmse_nt=[float(a), float(b)],
                equal_episode_delta_nt=float(a-b), leave_one_episode_delta_range_nt=drop,
                events_a_lower=int((m[:,0]<m[:,1]).sum()), events_b_lower=int((m[:,0]>m[:,1]).sum()))


def pair(p, a, b, use, by_episode, uncertainty):
    n = int(use.sum())
    if not n:
        return {"n": 0, "rmse_nt": None, "delta_nt": None, "interval": None, "issue_sha256": None}
    table = np.zeros((len(p.keys), 3))
    table[use, 0] = 1
    with np.errstate(over="raise", invalid="raise"):
        table[use, 1] = (a[use] - p.truth[use])**2
        table[use, 2] = (b[use] - p.truth[use])**2
        x, y = np.sqrt(table[:, 1:].sum(axis=0)/n)
    detail = None
    if uncertainty:
        detail = episode_diagnostics(p, table, use) if by_episode else calendar_bootstrap(p, table)
    digest = sha256("".join(p.keys[i][0]+"\n" for i in np.flatnonzero(use)).encode()).hexdigest()
    return dict(n=n, rmse_nt=[float(x), float(y)], delta_nt=float(x-y), interval=detail, issue_sha256=digest)


def evaluate(p, a, b, names, uncertainty=True):
    issued_a, issued_b = np.isfinite(a), np.isfinite(b)
    filled_a, filled_b = np.where(issued_a,a,p.persistence), np.where(issued_b,b,p.persistence)
    known = np.isfinite(p.truth)
    results = {}
    for label, include, storm in masks(p):
        verified = include & known
        common = verified & issued_a & issued_b

        def coverage(issued, forecast):
            used = verified & issued
            def error(arr):
                return float(np.sqrt(np.mean((arr[used]-p.truth[used])**2))) if used.any() else None
            return dict(issued=int((include & issued).sum()), issued_verified=int(used.sum()),
                        issued_without_truth=int((include & issued & ~known).sum()),
                        unissued=int((include & ~issued).sum()), fallback_scored=int((verified & ~issued).sum()),
                        own_rmse_nt=error(forecast), persistence_on_own_nt=error(p.persistence))

        left = coverage(issued_a, a)
        right = coverage(issued_b, b)
        paired = pair(p, a, b, common, storm, uncertainty)
        whole = paired if np.array_equal(common, verified) else pair(p, filled_a, filled_b, verified, storm, uncertainty)
        results[label] = dict(eligible=int(include.sum()), truth_known=int(verified.sum()),
                              truth_unknown=int((include & ~known).sum()),
                              incomplete_inputs=int((include & p.gaps).sum()),
                              lowest_truth_nt=float(p.truth[verified].min()) if verified.any() else None,
                              a=left,b=right, paired=paired, policy=whole)
    return dict(protocol="D2-calendar-v1", schedule=p.schedule, lead_hours=24, units="nT",
                order=names, delta="A minus B in RMSE, negative favors A",
                fallback="Both systems use Dst(t-2 h) when unissued. Never replace missing truth.",
                scope="Retrospective. Threshold and event subsets use known verification and are descriptive.",
                calendar_sha256=p.signature, bootstrap_seed=SEED, strata=results)
