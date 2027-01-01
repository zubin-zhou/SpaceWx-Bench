"""Shared registration and public holdout membership for AlphaSolar-Bench R2."""

from datetime import datetime
import gzip
import json

import numpy as np

TASKS = {"c1": ("c1_wind_b72", "ridge96", 72), "c2": ("c2_dst24", "tree", 24)}
HOUR = 3_600_000_000_000


def parent_rows(manifest, task):
    name, _, _ = TASKS[task]
    contents = gzip.decompress(manifest.read(name + "_origins.jsonl.gz"))
    return [row for line in contents.splitlines()
            if (row := json.loads(line))["is_historical_score_member"]]


def public_mask(rows, task):
    if task == "c1":
        return np.ones(len(rows), dtype=bool)
    return np.asarray([row["target_hour_end_utc"] <= "2026-01-01T00:00:00Z"
                       and row["target_archive_quality"] in ("provisional", "final") for row in rows])


def stamp_ns(stamps):
    canonical = []
    for stamp in stamps:
        if len(stamp) != 20:
            raise ValueError(f"Timestamp must be UTC YYYY-MM-DDThh:mm:ssZ: {stamp}")
        datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
        canonical.append(stamp[:-1])
    return np.asarray(canonical, dtype="datetime64[ns]").astype("<i8")


def public_rows(manifest, task):
    all_rows = parent_rows(manifest, task)
    rows = [row for row, keep in zip(all_rows, public_mask(all_rows, task)) if keep]
    issues = stamp_ns(row["issue_utc"] for row in rows)
    targets = stamp_ns(row["target_hour_start_utc"] for row in rows)
    if not np.all(np.diff(issues) > 0) or not np.array_equal(targets, issues + TASKS[task][2] * HOUR):
        raise ValueError("Registered issue or verifying horizon changed")
    return rows, issues
