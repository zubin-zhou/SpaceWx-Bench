"""Independent timing audit from task-specific ledgers, using NumPy.

No imports from the archive, routing or verification code. Build a release
matrix in seconds, replay individual files, then check analytical bounds,
attainment, within-day constraints, second traces and strict-sign budgets.
"""

from argparse import ArgumentParser
from collections import Counter
import csv
from datetime import datetime, timedelta
from functools import lru_cache
from hashlib import sha256
from itertools import combinations
import json
from math import isclose
from pathlib import Path
import numpy as np

EXP = Path(__file__).resolve().parents[1]
K = EXP / "kp"
F = EXP / "flare"
SEAL = "03888d30f8168ab579a20fa16b28c37dda331e57253b813be3c83d82f2379e67"
rng_key = 120913
EDGES = list(combinations(range(4), 2))
MAIN = "archive task period old new mode"


def need(test, msg):
    if not test:
        raise ValueError(msg)


@lru_cache(maxsize=12)
def records(file):
    with file.open(encoding="utf8", newline="") as stream:
        return list(csv.DictReader(stream))


def stamp(dt):
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ")


def record_source(task, archive, period):
    kp = task == "D4"
    path = K / ("data" if period == "2023-25" else "data-2026")
    times = {}
    if not kp:
        points = records(F / "forecasts.csv")
        for r in points:
            if r["state"] == "ok" and r["archive"] == archive:
                times[r["target_utc"], r["scheduled_utc"]] = (
                    int(r["r3_pct"]),
                    max(r["issued_utc"], r["archive_utc"]),
                )
        verify = {r["target_utc"]: 100 * int(r["flux"]) for r in records(F / "data/days.csv")}
    else:
        verify = {r["target_utc"]: int(r["kp_thirds"]) for r in records(path / "observations.csv")}
        if archive == "ncei":
            for r in records(path / "updates.csv"):
                if r["kp_thirds"]:
                    times[r["target_utc"], r["scheduled_utc"]] = (
                        int(r["kp_thirds"]),
                        max(r["issued_utc"], r["modified_utc"]),
                    )
        else:
            for r in records(K / "wire.csv"):
                if r["state"] != "chosen":
                    continue
                s = datetime.fromisoformat(r["scheduled_utc"])
                for h in range(0, 48, 3):
                    t = s.replace(hour=0, minute=0) + timedelta(hours=h + 24)
                    times[stamp(t), stamp(s)] = (
                        int(r[f"day{1 + h // 24}_h{h % 24:02d}"]),
                        max(r["wmo_utc"], r["issued_utc"]),
                    )
    return times, verify


class Panel:
    def __init__(self, r):
        task, archive, period = [r[k] for k in ("task", "archive", "period")]
        data, y = record_source(task, archive, period)
        kp = task == "D4"
        self.scale = 3 if kp else 10000
        self.nil = 6 if kp else 5
        self.kp = kp
        self.start = 60 if archive == "iem" else 0
        jan = datetime(int(period[:4]), 1, 1)
        dates = [jan + timedelta(days=i) for i in range(1096 if jan.year == 2023 else 273)]
        n = len(dates) * (8 if kp else 1)
        self.n = n
        num = sorted(
            {stamp(t + timedelta(hours=h, minutes=30)) for t in dates for h in [-48, -36, -24, -12]}
        )
        ids = {u: i for i, u in enumerate(num)}
        self.num = num
        self.actual = np.full(len(ids), 2**32, dtype=np.int64)
        self.slot = np.zeros((4, n), dtype=int)
        self.v = np.full((4, n), -1, dtype=int)
        self.y = np.empty(n, dtype=int)
        self.date = np.empty(n, dtype=int)
        audit = sha256()
        for j in range(n):
            day = j // (8 if kp else 1)
            t = stamp(dates[day] + timedelta(hours=3 * (j % 8) if kp else 0))
            self.y[j] = y[t]
            self.date[j] = day
            check = []
            for m in range(4):
                mid = 2 * day + m
                s = num[mid]
                self.slot[m, j] = mid
                if (t, s) in data:
                    value, issued = data[t, s]
                    dt = (
                        datetime.fromisoformat(issued) - datetime.fromisoformat(s)
                    ).total_seconds()
                    need(self.actual[mid] in (2**32, dt), "One time per file")
                    self.actual[mid] = int(dt)
                    self.v[m, j] = value
                picks = [self.nil]
                for k in range(m + 1):
                    d = self.actual[self.slot[k, j]]
                    limit = (m - k) * 43200 + self.start
                    if k < m:
                        need(d // 60 != limit // 60, "Older tie")
                    picks.append(int(self.v[k, j]) if d < limit + 60 else picks[-1])
                tie = s if self.actual[mid] // 60 == self.start // 60 else None
                check.append([tie, picks])
            audit.update((t + " " + json.dumps(check, separators=(",", ":")) + "\n").encode())
        self.ties = self.actual // 60 == self.start // 60
        need(
            n == r["targets"] and self.ties.sum() == r["ties"] and audit.hexdigest() == r["sha256"],
            "Coarsened issuance proof",
        )

    def route(self, slot, last, second, actual=None):
        times = self.actual if actual is None else actual
        value = np.full(self.n, self.nil, dtype=int)
        for k in range(last + 1):
            available = times[self.slot[k]] <= (slot - k) * 43200 + self.start + second
            need((self.v[k, available] >= 0).all(), "Missing routed value")
            value[available] = self.v[k, available]
        return abs(value - self.y) ** (1 if self.kp else 2)

    def contrast(self, i, j, mode, s, actual=None):
        return self.route(j, j, s, actual) - self.route(i if mode == "total" else j, i, s, actual)

    def audit(self, folder, key, lookup, counts):
        i, j, mode = key[3:]
        i, j = int(i), int(j)
        start = self.contrast(i, j, mode, 59)
        initial = int(start.sum())
        stop = self.contrast(i, j, mode, -1)
        last = int(stop.sum())
        weights = Counter()
        by_day = Counter()
        independent = []
        for slot, direction in ((j, 1), (i, -1)):
            if mode == "scheduled" and slot == i:
                continue
            ix = self.slot[slot]
            tied = self.ties[ix]
            diff = direction * (self.route(slot, slot, -1) - self.route(slot, slot, 59))
            need(not np.any(diff[~tied]), "An untied issue changed")
            for f, d, v in zip(ix[tied], self.date[tied], diff[tied], strict=True):
                weights[f] += int(v)
                by_day[f, d] += int(v)
                independent.append(int(v))
        for f, z in weights.items():
            row = lookup["files"][(*key[:3], self.num[f])]
            need(row.pop(f"{mode}_{i}{j}") == str(z), "Wrong file effect")
            counts["file_effects"] += 1
        ids = np.asarray(list(weights))
        changes = np.array(list(weights.values()))

        def limits(g):
            return (initial + sum(x for x in g if x < 0), initial + sum(x for x in g if x > 0))

        lb, ub = limits(weights.values())
        need(initial + sum(weights.values()) == last, "Unrecoverable tied schedule")

        def minimum(v):
            # Certify both sufficiency and minimality at the crossing.
            gain = np.sort(changes * v)[::-1]
            scores = initial * v + np.r_[0, gain.cumsum()]
            idx = np.flatnonzero(scores > 0)
            if not len(idx):
                return None
            count = int(idx[0])
            need(not count or scores[count - 1] <= 0, "Bad prefix")
            return count

        # Construct assignments attaining both endpoints, then reroute
        # 32 additive checks with the same time for every cell of each file.
        def direct(late):
            when = self.actual.copy()
            when[ids] = self.start + late.astype(int) * 59
            return int(self.contrast(i, j, mode, 30, when).sum())

        for use, score in ((changes < 0, lb), (changes > 0, ub)):
            need(direct(use) == score, "Unattained bound")
            counts["endpoints"] += 1
        for s in range(32):
            z = np.random.default_rng(rng_key + s).integers(0, 2, len(self.num), dtype=np.int8)[ids]
            need(direct(z > 0) == initial + int(z @ changes), "Assignment disagreement")
            counts["rerouted"] += 1

        low, high = limits(independent)
        den = self.n * self.scale
        stats = lookup["bounds"].pop(key)
        verify(
            stats,
            dict(
                n=self.n,
                denominator=den,
                files=len(weights),
                active=np.count_nonzero(changes),
                cells=len(independent),
                early_sum=initial,
                late_sum=last,
                lower_sum=lb,
                upper_sum=ub,
                cells_lower_sum=low,
                cells_upper_sum=high,
                early=initial / den,
                late=last / den,
                lower=lb / den,
                upper=ub / den,
                min_negative=minimum(-1),
                min_positive=minimum(1),
            ),
        )
        day_lo, day_hi = limits(by_day.values())

        def sign(a, b):
            return 1 if a > 0 else -1 if b < 0 else 0

        verify(
            lookup["grouping"].pop(key),
            dict(
                denominator=den,
                groups=len(by_day),
                day_lower_sum=day_lo,
                day_upper_sum=day_hi,
                cell_sign=sign(low, high),
                day_sign=sign(day_lo, day_hi),
                file_sign=sign(lb, ub),
            ),
        )
        counts["bounds"] += 1
        counts["grouping"] += 1
        if key[0] == "iem":
            for clock, v in [("wmo_0", last), ("wmo_1", initial)]:
                rec = lookup["past"].get((key[1], key[2], clock, str(i), str(j), mode))
                if rec:
                    need(abs(float(rec["delta"]) - v / den) < 1e-12, "Previous point estimate")
                    counts["older"] += 1
        else:
            delay = self.actual[ids] - self.start
            previous = None
            for s in range(60):
                score = int(self.contrast(i, j, mode, s).sum())
                n = int((delay > s).sum())

                # Select n smallest and largest contributions independently
                # instead of looking up a pre-ordered cumulative sum.
                def extremum(direction):
                    return (
                        initial
                        if not n
                        else initial
                        + direction * int(np.partition(direction * changes, n - 1)[:n].sum())
                    )

                lower, upper = extremum(1), extremum(-1)
                need(lower <= score <= upper, "Missed exact budget")
                verify(
                    lookup["seconds"].pop((*key, str(s))),
                    dict(
                        delayed=n,
                        recovered_sum=score,
                        budget_lower_sum=lower,
                        budget_upper_sum=upper,
                        denominator=den,
                        recovered=score / den,
                    ),
                )
                counts["seconds"] += 1
                if s:
                    gains = -changes[delay == s]
                    need(score - previous == gains.sum(), "Gain decomposition")
                    verify(
                        lookup["transitions"].pop((*key[1:], str(s))),
                        dict(
                            arrivals=len(gains),
                            active=np.count_nonzero(gains),
                            sum_delta=score - previous,
                            minimum_file=int(min(gains)) if len(gains) else None,
                            maximum_file=int(max(gains)) if len(gains) else None,
                            strict_reversal=int(score * previous < 0),
                        ),
                    )
                    counts["transitions"] += 1
                previous = score


def verify(row, expected):
    need(expected.keys() == row.keys(), "Wrong schema")
    for k, v in expected.items():
        if isinstance(v, float):
            need(isclose(float(row[k]), v, abs_tol=1e-12, rel_tol=6e-12), "Score mismatch " + k)
        else:
            need(("" if v is None else str(v)) == row[k], f"Wrong {k}: {v} {row[k]}")


def keyed(path, cols):
    out = {}
    for row in records(path):
        data = dict(row)
        key = tuple(data.pop(k) for k in cols.split())
        need(key not in out, "Repeated key")
        out[key] = data
    return out


def run(folder, increments):
    seal = (folder / "before-labels.json").read_bytes()
    need(sha256(seal).hexdigest() == SEAL, "Unrecognized forecast-only receipt")
    data = {
        k: keyed(folder / (k + ".csv"), c)
        for k, c in dict(
            bounds=MAIN,
            seconds=MAIN + " second",
            files="archive task period slot",
            grouping=MAIN,
            transitions="task period old new mode second",
        ).items()
    }
    data["past"] = keyed(increments, "task period clock old new effect")
    counts = Counter()
    clocks = {}
    for info in json.loads(seal)["panels"]:
        p = Panel(info)
        prefix = tuple(info[k] for k in ["archive", "task", "period"])
        ids = set(p.num[k] for k in np.flatnonzero(p.ties))
        need(ids == {k[-1] for k in data["files"] if k[:3] == prefix}, "Missing or extra file")
        key = prefix[0], prefix[2]
        need(
            np.array_equal(clocks.setdefault(key, p.actual), p.actual), "Cross-task clock mismatch"
        )
        for i, j in EDGES:
            for mode in ("total", "scheduled"):
                p.audit(folder, (*prefix, str(i), str(j), mode), data, counts)
    need(
        all(not data[k] for k in ["bounds", "grouping", "seconds", "transitions"]),
        "Unchecked scores",
    )
    need(
        all(all(v == "" for v in r.values()) for r in data["files"].values()), "Unexplained effects"
    )
    counts["files"] = len(data["files"])
    need(counts["older"] == 64, "Missing anchor")
    return dict(status="passed", checks=dict(counts))


if __name__ == "__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("study", type=Path)
    p.add_argument("increments", type=Path, help="effects.csv from increment.py")
    p.add_argument("out", type=Path)
    a = p.parse_args()
    report = run(a.study, a.increments)
    with a.out.open("x", encoding="utf8", newline="\n") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    print(report)
