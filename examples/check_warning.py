"""Check the default both-service example against the original replay."""
import csv
from pathlib import Path
import sys


def rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


root = Path(sys.argv[1])
expected = {
    ("R1", "2025"): (64, 23, 23, 6, 6, 642, 786),
    ("R1", "2026"): (40, 5, 8, 0, 3, 261, 384),
    ("R3", "2025"): (13, 3, 1, 2, 0, 3, 2),
    ("R3", "2026"): (9, 1, 1, 0, 0, 5, 3),
}
fields = "events hits reference_hits gained lost false reference_false".split()
for row in rows(root / "warnings.csv"):
    service, period = row["service"], row["period"]
    assert tuple(int(row[k]) for k in fields) == expected.pop((service, period))
    events = rows(root / service / "report/events.csv")
    for event in events:
        for field in ("entry_h", "reference_h"):
            if event[field]:
                h = float(event[field])
                assert (12 <= h <= 48 and h % 3 == 0) if service == "R1" else h in (23.5, 35.5, 47.5)
assert not expected
print("Both warning replays passed")
