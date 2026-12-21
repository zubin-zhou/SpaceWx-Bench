"""Small reader for the counterexample. Only the Python 3.11 standard library.

Run python -IBS why.py inputs.zip. This code reads five CSVs, no stored
scores or solver output. Integer tenths of a billionth of a sfu are used.
"""

import csv
from datetime import datetime, timedelta
from decimal import Decimal
from fractions import Fraction as F
from hashlib import sha256
import io
import json
import sys
from zipfile import ZipFile
from pathlib import Path

D = 10**10
H = ("H21", "H45", "H69")
NAMES = H + ("P21", "P45", "G21", "G45", "G69", "Q21", "Q45")
CAP = 3542
LOCK = "25d9ee6b8591b102ff44af0033eb78eb5f461a517f1c55518e51596f77655f6e"


def need(ok):
    if not ok:
        raise ValueError("Expected the frozen, complete D6 calendar")


def why(path):
    manifest = (Path(__file__).resolve().parents[1] / "joint/inputs.json").read_bytes()
    need(sha256(manifest).hexdigest() == LOCK)
    expected = json.loads(manifest)
    with ZipFile(path) as z:
        need(sorted(z.namelist()) == sorted(expected))

        def rows(name):
            data = z.read(name + ".csv")
            need(sha256(data).hexdigest() == expected[name + ".csv"][1])
            return csv.DictReader(io.StringIO(data.decode("utf8")))

        y = {r["date"]: int(r["flux"]) * D for r in rows("daily") if r["primary"] == "1"}
        extended = {(r["target_utc"], r["lead"]): r for r in rows("translated")}
        ready = {r["doc"]: r for r in rows("report") if r["status"] == "ready"}
        stamps = [
            (r["origin"], r["doc"], datetime.fromisoformat(r["eligible_utc"]))
            for r in rows("documents")
            if r["kind"] == "RSGA" and r["status"] == "ready" and r["doc"] in ready
        ]
        scores, seen = {}, set()
        for r in rows("predictions"):
            t, h = r["target_utc"], r["lead"]
            decision = datetime.fromisoformat(r["decision_utc"])
            need(datetime.fromisoformat(t) - decision == timedelta(hours=int(h)))
            need((t, h) not in seen and extended[t, h]["decision_utc"] == r["decision_utc"])
            seen.add((t, h))
            r.update(extended[t, h])
            key = str(decision.date())
            row = scores.setdefault(key, dict.fromkeys(NAMES, 0))

            def error(label):
                x = Decimal(r[label]) * D
                need(int(x) == x)
                return abs(int(x) - y[t[:10]])

            for model in "HPGQ":
                if model + h in row:
                    row[model + h] = error(model + "_plus") - error(model)
    need(len(scores) == 1006 and len(seen) == 3012)
    can_miss = {}
    for origin, file, release in stamps:
        deadline = release.replace(hour=23, minute=0, second=0)
        day = str(deadline.date())
        if day in scores and release <= deadline < release + timedelta(seconds=CAP):
            need(
                origin == day and day not in can_miss and str(release.date()) == ready[file]["date"]
            )
            can_miss[day] = file
    need(len(set(can_miss.values())) == len(can_miss) == 985)
    # At this cap only the current file can miss. Without it, both arms
    # use the same backup, hence every contrast on that decision date is zero.
    need(all(not any(row.values()) for d, row in scores.items() if d not in can_miss))
    magnitude = {m: -sum(q[m] for q in scores.values()) for m in NAMES}
    need(min(magnitude.values()) > 0)
    # If allowed a different history per column, retain just its positive rows.
    separate = {m: sum(max(0, row[m]) for row in scores.values()) for m in NAMES}
    weakest = min(F(separate[m], magnitude[m]) for m in NAMES)
    # In one history, either keep the whole row or replace it by zero.
    h_upper = sum(max(0, sum(row[m] for m in H)) for row in scores.values())
    h_before = sum(magnitude[m] for m in H)
    conflict = sum(min(row[m] for m in H) < 0 < max(row[m] for m in H) for row in scores.values())
    need(weakest > F(1, 2) and 2 * h_upper < h_before)
    scale = 1004 * D
    return dict(
        decisions=len(scores),
        files=len(can_miss),
        targets_per_lead=len(seen) // 3,
        H_opposite_contributions=conflict,
        individual_minimum_ratio=str(weakest),
        H_sum_abs_before_sfu=f"{h_before / scale:.7f}",
        H_required_half_sfu=f"{h_before / (2 * scale):.7f}",
        H_best_shared_sum_sfu=f"{h_upper / scale:.7f}",
        H_sum_separate_maxima_sfu=f"{sum(separate[m] for m in H) / scale:.7f}",
        simple_upper_ratio=str(F(h_upper, h_before)),
        individual_above_half=len(NAMES),
        joint_above_half=False,
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("python -IBS why.py inputs.zip")
    print(json.dumps(why(sys.argv[1]), indent=2, sort_keys=True))
