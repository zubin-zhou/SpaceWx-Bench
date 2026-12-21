"""Private regeneration from pinned Fractions inputs and frozen JPL tables."""

import sys
import math
import json
import hashlib
import csv
from pathlib import Path
from datetime import datetime
from collections import defaultdict

root, private, full, out = map(Path, sys.argv[1:])
sys.path.insert(0, str(root.resolve() / "experiments/fractions"))
from issue import sim_rows
from score import verification

vectors = full / "companions/horizons-vectors"
inventory = json.loads((vectors / "inventory.json").read_bytes())
groups = defaultdict(list)
for mission in ("psp", "solo"):
    name = mission + "_orbits"
    data = (vectors / (name + ".json")).read_bytes()
    assert hashlib.sha256(data).hexdigest() == inventory[name]["extract_sha256"]
    for row in csv.reader(json.loads(data)["result"].splitlines()[1:-1]):
        # TDB coordinate sampled at the nominal UTC grid plus 69.184 seconds.
        if not row[1].strip().endswith("00:01:09.1840"):
            continue
        day = datetime.strptime(row[1].strip()[5:16], "%Y-%b-%d").date().isoformat()
        km = math.hypot(*map(float, row[2:5]))
        assert abs(km / 149597870.7 - 0.5) > 1e-7
        groups[mission, day] = int(km >= 149597870.7 / 2)
offers = {}
cohort = {}
for key, name, d, g, issue, old, new, _, a, b, *rest in sim_rows(private, root, full):
    if key not in ("solo", "psp"):
        continue
    if name == "strict_base_72_24":
        cohort[key, d] = g
    if name == "read":
        offers[key, d] = float(a), float(b)
sim = verification(root, private, full)[0]
result = defaultdict(lambda: [0, 0, 0, 0, 0.0])
assert len(cohort) == 1340 and set(offers) <= set(cohort)
for k, g in cohort.items():
    flag = groups[k]
    assert type(flag) is int
    v = result[g, flag]
    v[0] += 1
    v[1] += int(bool(sim[k]))
    v[2] += int(k in offers)
    if k in offers and sim[k]:
        x, y = offers[k]
        v[3] += 1
        v[4] += (x - float(sim[k])) ** 2 - (y - float(sim[k])) ** 2
with out.open("x", newline="") as f:
    w = csv.writer(f, lineterminator="\n")
    w.writerow("orbit outer scheduled verified paired scored sum_gain".split())
    for orbit in sorted(set(cohort.values())):
        for j in [0, 1]:
            w.writerow([orbit, j, *result[orbit, j]])
