"""NumPy interface for the fixed scalar training and prediction windows.

A fit function gets one training fold. Its return value receives one issue
at a time, with no verification value and no data beyond the forecast cutoff.
These convenience boundaries do not sandbox arbitrary user code.
"""
from dataclasses import dataclass
import csv
from hashlib import sha256
import json
from numbers import Real
from pathlib import Path

import numpy as np

TASKS = {
    "wind-field-grid": ("2023", "2024", "2025", "2026"),
    "dst-grid": ("2023", "2024", "2025"),
    "psp-to-solo-grid": ("transfer",),
    "solo-to-psp-grid": ("transfer",),
}
COUNTS = {"wind-field-grid": 692, "dst-grid": 8760, "psp-to-solo-grid": 522, "solo-to-psp-grid": 818}
FIELDS = {
    "wind-field-grid": ("field_nt", "speed_kms", "density_cm3", "bz_gsm_nt"),
    "dst-grid": ("dst_nt", "speed_kms", "density_cm3", "bz_gsm_nt", "field_nt"),
    "psp-to-solo-grid": ("radial_speed_kms",),
    "solo-to-psp-grid": ("radial_speed_kms",),
}
VERSION = 1
HOUR = 3600 * 10**9


@dataclass(frozen=True)
class Train:
    task: str
    fold: str
    channels: tuple[str, ...]
    lead_hours: int
    fit_cutoff_utc: str
    source: str
    issue_utc: np.ndarray    # UTC datetime64[h]
    group: np.ndarray        # source orbit or year
    x: np.ndarray            # rows x 24 x channels, oldest hour first
    y: np.ndarray            # verifying value at issue_utc + lead_hours
    weight: np.ndarray       # normalized to sum to one


@dataclass(frozen=True)
class Issue:
    task: str
    issue_utc: str
    target_utc: str
    group: str
    x: np.ndarray            # 24 x channels, t-25 h through t-2 h


def require(ok, message):
    if not ok:
        raise ValueError(message)


def utc(t):
    return np.datetime_as_string(np.datetime64(int(t), "ns"), unit="s") + "Z"


def immutable(x):
    # A new buffer for each issue prevents seeing the rest of a batch via .base.
    return np.frombuffer(x.tobytes(), dtype=x.dtype).reshape(x.shape)


def stream(task, times, windows, groups, lead):
    for t, x, group in zip(times, windows, groups, strict=True):
        yield Issue(task, str(utc(t)), str(utc(t+lead*HOUR)), str(group), immutable(x))


def folds(directory, task):
    """Yield (Train, iterator of Issue) chronologically, loading one fold at a time."""
    root = Path(directory)
    require(task in TASKS, "Unknown task")
    index = json.loads((root/"folds.json").read_bytes())
    require(index["version"] == VERSION, "Wrong format")
    items = index["tasks"][task]
    require(tuple(r["fold"] for r in items) == TASKS[task], "Missing or unordered folds")
    require(sum(r["test_n"] for r in items) == COUNTS[task], "Incomplete test schedule")
    seen = None
    for spec in items:
        key = spec["fold"]
        file = root / task / (key+".npz")
        require(sha256(file.read_bytes()).hexdigest() == spec["sha256"], "Changed fold " + key)
        with np.load(file, allow_pickle=False) as z:
            require(set(z.files) == {"tr_time", "tr_x", "tr_y", "tr_group", "tr_weight",
                                     "test_time", "test_x", "test_group"}, "Unexpected fold field")
            t, y, x = z["tr_time"], z["tr_y"], z["tr_x"]
            group, w = z["tr_group"], z["tr_weight"]
            clocks, inputs, blocks = z["test_time"], z["test_x"], z["test_group"]
        width = len(FIELDS[task])
        n, m = spec["train_n"], spec["test_n"]
        lead = 72 if task == "wind-field-grid" else 24
        require(n > 0 and m > 0 and spec["lead_hours"] == lead
                and tuple(spec["channels"]) == FIELDS[task], "Task mismatch")
        require(t.shape == y.shape == w.shape == group.shape == (n,)
                and x.shape == (n, 24, width) and clocks.shape == blocks.shape == (m,)
                and inputs.shape == (m, 24, width), "Invalid shapes")
        require(np.all(np.diff(t)>0) and np.all(np.diff(clocks)>0)
                and np.all(t%HOUR == 0) and np.all(clocks%HOUR == 0)
                and (seen is None or seen < clocks[0]), "Nonchronological timestamps")
        expected_cut = "2023-01-01T00:00:00Z" if key == "transfer" else f"{int(key)-1}-12-05T00:00:00Z"
        require(spec["fit_cutoff_utc"] == expected_cut, "Unexpected cutoff")
        cutoff = int(np.datetime64(expected_cut[:-1], "ns").astype("int64"))
        require(t[-1]+(lead+1)*HOUR <= cutoff <= clocks[0], "Temporal overlap")
        if key == "transfer":
            source, target = task.replace("-grid","").split("-to-")
            require(spec["source"] == source and all(k.startswith(source+"_") for k in group)
                    and all(k.startswith(target+"_") for k in blocks), "Mission leakage")
        else:
            require(t[-1]+(lead+2)*HOUR < cutoff and (blocks == key).all()
                    and np.isfinite(x).all(), "Original training membership or cutoff")
        require(np.isfinite(y).all() and np.isfinite(w).all() and np.all(w > 0)
                and abs(w.sum()-1) < 1.e-10 and not np.isinf(x).any() and not np.isinf(inputs).any(),
                "Invalid value or weight")
        seen = clocks[-1]
        train = Train(task, key, FIELDS[task], lead, expected_cut, spec["source"],
                      immutable(t.astype("datetime64[ns]").astype("datetime64[h]")),
                      immutable(group), immutable(x), immutable(y), immutable(w))
        yield train, stream(task, clocks, inputs, blocks, lead)


def predict(directory, task, fit, output):
    """Fit once per fold. Return a scalar per issue, or None to abstain."""
    rows = []
    count = 0
    for train, cases in folds(directory, task):
        model = fit(train)
        for case in cases:
            count += 1
            y = model(case)
            if y is None:
                continue
            require(isinstance(y, Real) and not isinstance(y, (bool, np.bool_)) and np.isfinite(float(y)),
                    "Expected a finite real prediction or None")
            rows.append([case.issue_utc, case.target_utc, float(y)])
    require(count == COUNTS[task], "Incomplete replay")
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf8", newline="") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(["issue_utc", "target_utc", "prediction"])
        writer.writerows(rows)
    return {"task": task, "scheduled": count, "issued": len(rows), "abstained": count-len(rows)}
