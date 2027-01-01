"""File conventions, UTC calendars and checks for the service-choice study."""

import csv
import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

for key in ("OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS", "OMP_NUM_THREADS", "BLIS_NUM_THREADS"):
    os.environ[key] = "1"
os.environ["CUDA_VISIBLE_DEVICES"] = "-1"
os.environ["HIP_VISIBLE_DEVICES"] = "-1"
import numpy as np  # noqa: F401  (set single-thread defaults before loading NumPy)

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
sys.path.insert(1, str(ROOT))  # Keep this directory's replay.py ahead of the repository launcher.
UTC = timezone.utc
HOUR = timedelta(hours=1)
END = "2026-12-13T15:09:54Z"
SEEDS = 17, 43, 101
MODELS = ["linear", "hinge", "tree", "mlp", "residual", "fallback"]
PANELS = {
    "valid24": ("2024-02-04", "2025-01-01"),
    "year25": ("2025-02-03", "2026-01-01"),
    "year26": ("2026-01-03", "2026-10-01"),
    "later": ("2026-02-03", "2026-10-01"),
    "oct": ("2026-10-03", "2026-11-01"),
}
PRIMARY = [
    "fixed-year25",
    "fixed-year26",
    "fixed-later",
    "rolling-later",
    "portable-later",
    "portable-oct",
]
VALID = {"fixed": "fixed-valid24", "rolling": "rolling-year25", "portable": "portable-year25"}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def dt(s):
    return datetime.fromisoformat(s.replace("Z", "+00:00")).astimezone(UTC)


def stamp(d):
    return d.strftime("%Y-%m-%dT%H:%M:%SZ")


def day(s):
    return dt(s + "T00:00:00Z")


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def digest(b):
    return hashlib.sha256(b).hexdigest()


def encode(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()


def save(path, obj):
    with path.open("xb") as f:
        f.write(encode(obj))


def load(path):
    return json.loads(path.read_bytes())


def write(path, data):
    rows = iter(data)
    first = next(rows)
    with path.open("x", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, list(first), lineterminator="\n")
        w.writeheader()
        w.writerow(first)
        for r in rows:
            need(first.keys() == r.keys(), f"column mismatch in {path}")
            w.writerow(r)


def read(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def grid(period):
    a, b = map(day, PANELS[period])
    return [stamp(a + 3 * j * HOUR) for j in range((b - a).days * 8)]
