"""Validate the closed 2026 input prefix and compare its three-hour index with GFZ.

Read provider bytes locally. Never rewrite the source or infer missing targets.
"""

from argparse import ArgumentParser
from collections import Counter
import csv
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from fractions import Fraction
from hashlib import sha256
import json
from pathlib import Path
import math

HERE = Path(__file__).resolve().parent


def need(ok, why):
    if not ok:
        raise ValueError(why)


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def validate(p):
    meta = json.loads((HERE / "version.json").read_bytes())
    stop = datetime(2026, 10, 1, tzinfo=timezone.utc)
    start = datetime(2026, 1, 1, tzinfo=timezone.utc)
    limit = datetime.fromisoformat(meta["archive_cutoff_utc"].replace("Z", "+00:00"))
    stamp = parsedate_to_datetime(meta["last_modified"])
    need(
        stamp == datetime(2026, 11, 25, 19, 8, 39, tzinfo=timezone.utc) and stamp < limit, "Edition"
    )
    need(
        meta["prefix_sha256"] == digest(p)
        and meta["protocol_sha256"] == digest(HERE / "protocol.md"),
        "Input digest",
    )
    lines = p.read_bytes().splitlines(keepends=True)
    need(
        len(lines) == meta["hours"] == 6552
        and p.stat().st_size == meta["prefix_bytes"] == 6552 * 328
        and start + timedelta(hours=len(lines)) == stop,
        "Prefix",
    )
    lookup = {round(Fraction(10 * k, 3)): k for k in range(28)}
    thirds = []
    counter = Counter({k: 0 for k in (9, 17, 24, 25, 41)})
    for i, b in enumerate(lines):
        v = b.decode("ascii").split()
        when = start + timedelta(hours=i)
        need(
            len(b) == 328
            and b.endswith(b"\n")
            and len(v) == 55
            and tuple(map(int, v[:3])) == (when.year, when.timetuple().tm_yday, when.hour),
            "Hour " + str(i),
        )
        for col, fill in [(9, 999.9), (17, 999.9), (24, 999.9), (25, 9999), (41, 99999)]:
            value = float(v[col - 1])
            need(math.isfinite(value), "Bad numerical field")
            counter[col] += int(value == fill)
        code = int(v[38])
        need(code in lookup, "Kp missing or off grid")
        thirds.append(lookup[code])
    need(counter[41] == 0, "Missing Dst verification")
    need(thirds[::3] == thirds[1::3] == thirds[2::3], "Inconsistent three-hour Kp")
    gfz = HERE.parent / "kp/data-2026/observations.csv"
    need(digest(gfz) == meta["gfz_sha256"], "Other Kp record changed")
    with gfz.open(encoding="utf8", newline="") as f:
        obs = list(csv.DictReader(f, strict=True))
    need(len(obs) == len(lines) // 3, "Missing GFZ bin")
    diff = Counter()
    for j, r in enumerate(obs):
        t = start + timedelta(hours=3 * j)
        need(r["target_utc"] == t.strftime("%Y-%m-%dT%H:%M:%SZ"), "GFZ time")
        diff[thirds[3 * j] - int(r["kp_thirds"])] += 1
    return dict(
        status="passed",
        version=digest(HERE / "version.json"),
        hours=len(lines),
        field_fill_counts=counter,
        kp_bins=len(obs),
        omni_minus_gfz_thirds=diff,
    )


if __name__ == "__main__":
    a = ArgumentParser(description=__doc__)
    a.add_argument("prefix", type=Path, help="Local pinned prefix with 6552 hourly records")
    a.add_argument("result", type=Path)
    x = a.parse_args()
    report = validate(x.prefix)
    with x.result.open("x", encoding="utf8", newline="\n") as f:
        json.dump(report, f, indent=2)
        f.write("\n")
    print(report)
