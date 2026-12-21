"""Alternative reconstruction. No imports from the analysis or search programs."""

import csv
import json
from collections import Counter, defaultdict
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from io import StringIO
from math import fsum
from pathlib import Path
from zipfile import ZipFile

import numpy as np

ROOT = Path(__file__).resolve().parent
UNIT = 10**10
LEADS = [21, 45, 69]
FIRST = "2023-01-01"
LAST = "2026-09-30"
PAIRS = [
    "D-C",
    "D-A",
    "D-x",
    "D-f",
    "D-half",
    "D-trend",
    "D-G_plus",
    "C-half",
    "C-A",
    "C-B",
    "C-G_plus",
    "B-Bm",
    "Bm-Am",
    "Am-A",
    "A-half",
]
ARMS = ["A", "Am", "Bm", "B", "C", "D"]
BASIC = ["x", "f", "half", "G_plus", "trend"]
VARIANTS = ["H", "P", "G", "Q", "f", "half", "adaptive"]


def ok(condition, detail):
    if not condition:
        raise ValueError(detail)


def sec(s):
    return int(datetime.fromisoformat(s).timestamp())


def midnight(day):
    return sec(day + "T00:00:00Z")


def stamp(number):
    return datetime.fromtimestamp(int(number), timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def date_at(number):
    return stamp(number)[:10]


def read(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f))


def unique(seq, key):
    rows = {}
    for r in seq:
        k = key(r)
        ok(k not in rows, ("Duplicate", k))
        rows[k] = r
    return rows


def exact(record):
    v = Decimal(record) * UNIT
    ok(int(v) == v, "Precision")
    return int(v)


def close(x, y, eps=5.1e-11):
    ok(abs(float(x) - float(y)) <= eps, (x, y))


def raw(archive):
    manifest = (ROOT / "inputs.json").read_bytes()
    ok(
        sha256(manifest).hexdigest()
        == "25d9ee6b8591b102ff44af0033eb78eb5f461a517f1c55518e51596f77655f6e",
        "Source digest",
    )
    tables = {}
    with ZipFile(archive) as z:
        for file, (_, signature) in json.loads(manifest).items():
            data = z.read(file)
            ok(sha256(data).hexdigest() == signature, file)
            if file.endswith(".csv"):
                tables[file[:-4]] = list(csv.DictReader(StringIO(data.decode())))
            else:
                tables[file[:-5]] = json.loads(data)
    return tables


class Replica:
    def __init__(self, z):
        self.z = z
        self.days = [date_at(u) for u in range(midnight(FIRST), midnight(LAST) + 1, 86400)]
        self.test = self.days[365:]
        ok(len(self.test) == 1004, "Calendar")
        self.publications = unique(z["documents"], lambda r: r["doc"])
        self.copies, self.fields = {}, {}
        eligible = {}
        for r in z["report"]:
            doc = self.publications[r["doc"]]
            if {r["status"], doc["status"]} != {"ready"}:
                continue
            t = r["date"]
            at = max(sec(doc["issued_utc"]) + 59, sec(doc["archive_utc"]))
            ok(
                doc["kind"] == "RSGA"
                and t not in self.copies
                and doc["origin"] == t
                and t + "T20:00:00Z" <= min(doc["issued_utc"], doc["archive_utc"])
                and stamp(at) == r["release"] == doc["eligible_utc"],
                "Report",
            )
            self.copies[t] = (at, int(r["flux"]), r["doc"])
            eligible[r["doc"]] = t
        for r in z["values"]:
            if r["doc"] in eligible and int(r["flux"] or 0) > 0:
                day = eligible[r["doc"]]
                date = date_at(midnight(day) + 86400 * int(r["position"]))
                ok(date == r["date"] and (day, date) not in self.fields, "Heading")
                self.fields[day, date] = int(r["flux"])
        self.available = {}
        self.y = {}
        for row in z["daily"]:
            t = row["date"]
            if t < FIRST:
                continue
            dt = max(map(sec, (row["modified_utc"], row["issue_upper_utc"])))
            ok(
                row["primary"] == "1"
                and t not in self.y
                and dt == sec(row["eligible_utc"]) > midnight(t) + 72000,
                "DSD",
            )
            self.y[t] = int(row["flux"])
            self.available[t] = dt
        ok(set(self.days) == self.y.keys() and len(self.copies) == 1363, "Verifier keys")
        self.views = {(t, h): self.at(t, h) for t in self.days for h in LEADS}
        self.test_keys = {(d, h) for d in self.test for h in LEADS}
        self.predictions = {}
        self.older = {}

    def at(self, t, h, blocked=()):
        deadline = midnight(t) + (20 - h) * 3600

        def measurement(at):
            day = date_at(at)
            if day in self.copies:
                released, value, doc = self.copies[day]
                if released <= deadline and doc not in blocked:
                    return value, self.fields.get((day, t)), released, doc
            return None, None, 0, ""

        today = measurement(deadline)
        old = [measurement(deadline - k * 86400) for k in range(1, 8)]
        num = (h + 3) // 24
        x, f, release, name = today
        if f is None:
            backup = next((r for r in old if r[0]), (100, None, 0, ""))
            return (deadline, "", backup[0], backup[0], 0, backup[2], {})
        c = {"x": x, "step": f - x}
        fields = {"lag" + str(i): r[0] for i, r in enumerate(old, 1)}
        fields.update({"rot" + str(d): measurement(midnight(t) - d * 86400)[0] for d in (27, 54)})
        fields.update(old1=old[0][1], old2=old[1][1])
        for k, val in fields.items():
            c[k] = (val or x) - x
            c[k + "_absent"] = int(val is None)
        return deadline, name, x, f, x - (old[num - 1][0] or x), max(release, old[num - 1][2]), c

    def ridge(self):
        count, largest = 0, 0

        def key(r):
            return r["target_utc"][:10], int(r["lead"])

        tables = [unique(self.z[name], key) for name in ("predictions", "translated")]
        ok(all(tab.keys() == self.test_keys for tab in tables), "Model keys")

        def match(t, h, frozen, inactive=()):
            nonlocal count, largest
            clock, file, x, f, lag, latest, columns = self.at(t, h, inactive)
            row = dict(
                x=x * UNIT, f=f * UNIT, half=(x + f) * UNIT // 2, trend=(2 * x + lag) * UNIT // 2
            )
            for k in ("x", "f", "half"):
                ok(row[k] == exact(frozen[k]), k)
            for k in ("H", "G", "P", "Q"):
                group = self.z["estimates" if k in ("H", "P") else "offsets"][f"{t[:4]}-{h}"]
                for model in [k, k + "_plus"]:
                    val = x
                    if file:
                        q = group[model]
                        dot = [
                            (columns[id_] - mu) * beta / scale
                            for id_, mu, beta, scale in zip(
                                q["names"], q["mean"], q["coef"], q["scale"], strict=True
                            )
                        ]
                        val = fsum([x, q["intercept"], *dot])
                    row[model] = exact(frozen[model])
                    count += 1
                    largest = max(largest, abs(val - row[model] / UNIT))
            return row

        for t, h in sorted(self.test_keys):
            record = tables[0][t, h] | tables[1][t, h]
            ok(
                all(tab[t, h]["decision_utc"] == stamp(self.views[t, h][0]) for tab in tables),
                "Time",
            )
            self.predictions[t, h] = match(t, h, record)
        for r in self.z["older"]:
            t, h = r["target"][:10], int(r["lead"])
            key = (t, h, r["lost"])
            ok(key not in self.older and stamp(self.views[t, h][0]) == r["decision"], "Old key")
            self.older[key] = match(t, h, r, (r["lost"],))
        ok(largest <= 5.1e-11 and count == 3015 * 8, ("Ridge", count, largest))
        return count, largest

    def calibration(self, folder):
        acts = unique(read(folder / "actions.csv"), lambda r: (r["target"], int(r["h"])))
        issued = unique(read(folder / "decisions.csv"), lambda r: (r["target"], int(r["lead"])))
        ok(acts.keys() == self.views.keys() and issued.keys() == self.test_keys, "Decision keys")
        for k, (clock, doc, x, f, lag, last, _) in self.views.items():
            actual = acts[k]
            ok(
                (
                    actual["clock"],
                    actual["current"],
                    int(actual["x"]),
                    int(actual["f"]),
                    int(actual["change"]),
                    actual["latest"],
                )
                == (stamp(clock), doc, x, f, lag, stamp(last) if last else ""),
                ("Action", k),
            )
        # Alternate implementation. Inner joins over date masks, no mutable queue.
        D = np.array([self.available[d] for d in self.days], dtype=np.int64)
        F = np.array([self.copies.get(d, (2**50, 0))[0] for d in self.days])
        Y = np.array([self.y[d] for d in self.days])
        X = np.array([self.copies.get(d, (0, 0))[1] for d in self.days])
        ok(np.all(np.minimum(D, F) > [midnight(d) + 72000 for d in self.days]), "Early label")
        year = np.array([sec(str(int(d[:4]) - 1) + "-12-05T00:00:00Z") for d in self.test])
        log = {}
        for h in LEADS:
            view = [self.views[d, h] for d in self.days]
            valid = np.array([bool(r[1]) for r in view])
            x, f, trend = [np.array([r[j] for r in view]) for j in (2, 3, 4)]
            state = np.sign((f - x) * trend)
            values = 4 * x[:, None] + (f - x)[:, None] * np.array([2, 1, 3, 0, 4])
            deadlines = np.array([r[0] for r in view[-1004:]])
            m = np.maximum(D, F)
            for policy in ARMS:
                release = {"Am": m, "Bm": m, "A": D}.get(policy, F)
                asof = deadlines if policy in ("C", "D") else year
                eligible = (release[None, :] < asof[:, None]) & valid[None, :]
                if policy == "D":
                    subset = (
                        eligible & (state[-1004:, None] == state[None, :]) & (state[None, :] != 0)
                    )
                    supported = subset.any(1)
                    eligible[supported, :] = subset[supported, :]
                labels = Y if policy in ("A", "Am") else X
                loss = np.abs(values - 4 * labels[:, None])
                result = eligible.astype(np.int64) @ loss
                q = np.array([2, 1, 3, 0, 4])[result.argmin(axis=1)]
                count = eligible.sum(1)
                latest = (release[None, :] * eligible).max(1)
                latest_day = len(self.days) - 1 - eligible[:, ::-1].argmax(axis=1)
                for i, t in enumerate(self.test):
                    r = issued[t, h]
                    expected = (
                        int(count[i]),
                        stamp(latest[i]),
                        self.days[latest_day[i]],
                        int(q[i]),
                    )
                    seen = (
                        int(r[policy + "_n"]),
                        r[policy + "_at"],
                        r[policy + "_last"],
                        int(r[policy + "_quarters"]),
                    )
                    ok(
                        expected == seen and latest_day[i] < 365 + i,
                        ("Feedback", policy, t, h, expected, seen),
                    )
                    if policy == "D":
                        ok(
                            int(supported[i]) == int(r["conditional"])
                            and int(state[365 + i]) == int(r["state"]),
                            "Context",
                        )
                    j = i + 365
                    v = int(q[i] * f[j] + (4 - q[i]) * x[j])
                    ok(
                        int(r[policy + "_value4"]) == v and r["decision"] == stamp(deadlines[i]),
                        "Prediction",
                    )
                    self.predictions[t, h][policy] = v * UNIT // 4
                log[f"{policy}{h}"] = [int(count.min()), int(count.max())]
        return log

    def scores(self, out):
        values = {}
        by = {h: {} for h in LEADS}
        for h in LEADS:
            loss = {}
            for tag in BASIC + ARMS:
                loss[tag] = np.array(
                    [abs(self.predictions[d, h][tag] - self.y[d] * UNIT) for d in self.test]
                )
                by[h][tag] = loss[tag]
            for pair in PAIRS:
                a, b = pair.split("-")
                values[f"{h}_{pair}"] = loss[a] - loss[b]
        gaps = unique(read(out / "daily_gaps.csv"), lambda r: r["target"])
        ok(list(gaps) == self.test and len(gaps[self.test[0]]) == 46, "Panel")
        for name, column in values.items():
            ok([int(r[name]) for r in gaps.values()] == column.tolist(), name)
        T = np.array([v[:4] for v in self.test])

        def mask(r):
            return T != "" if r["period"] == "all" else T == r["period"]

        paired = {h: np.array([bool(self.views[t, h][1]) for t in self.test]) for h in LEADS}
        for r in read(out / "performance.csv"):
            h = int(r["lead"])
            a = by[h][r["model"]] / UNIT
            sel = mask(r)
            close(a[sel].mean(), r["mae"])
            close(a[sel & paired[h]].mean(), r["mae_issued"])
            close(np.sqrt((a[sel] ** 2).mean()), r["rmse"])
        for r in read(out / "policies.csv"):
            sel = mask(r)
            a = values[r["contrast"]]
            h = int(r["lead"])
            close(a[sel].mean() / UNIT, r["change"])
            close(a[sel & paired[h]].mean() / UNIT, r["issued_change"])
            ok(
                int(r["wins"]) == (a[sel] < 0).sum() and int(r["losses"]) == (a[sel] > 0).sum(),
                "Signs",
            )
        return values

    def resample(self, values, out, name="bands.csv"):
        verified = 0
        rows = read(out / name)
        n = 45 if name == "bands.csv" else 81
        ok(len(rows) == 4 * n and len(values) == n, "Simultaneous comparisons")
        for clock in ("decision", "target"):
            for width in (56, 28):
                pieces = [r for r in rows if r["clock"] == clock and int(r["width"]) == width]
                labels = [r["contrast"] for r in pieces]
                ok(len(pieces) == n and set(labels) == set(values), "Missing band")

                def block(d, offset):
                    ref = midnight(d) - offset * 86400
                    year = date_at(ref)[:4]
                    return (year, (ref - midnight(year + "-01-01")) // (86400 * width))

                keys = {
                    h: [block(t, 0 if clock == "target" else (h + 3) // 24) for t in self.test]
                    for h in LEADS
                }
                hist = Counter(yr for yr, b in set().union(*[set(v) for v in keys.values()]))
                prng = np.random.Generator(np.random.PCG64(151201))
                weights = {}
                for yr, count in sorted(hist.items()):
                    draw = prng.multinomial(count, np.full(count, 1 / count), 10000)
                    b0 = min(j for seq in keys.values() for yy, j in seq if yy == yr)
                    for j in range(count):
                        weights[yr, b0 + j] = draw[:, j]
                rhos = []
                for r in pieces:
                    name = r["contrast"]
                    x = values[name] / UNIT
                    h = int(name[:2])
                    grouped = defaultdict(list)
                    for key, v in zip(keys[h], x, strict=True):
                        grouped[key].append(v)
                    boot_sum = sum(weights[key] * fsum(v) for key, v in grouped.items())
                    boot_n = sum(weights[key] * len(v) for key, v in grouped.items())
                    sample = boot_sum / boot_n
                    sd = sample.std(ddof=1)
                    avg = fsum(x) / len(x)
                    dropped = [(fsum(x) - fsum(v)) / (len(x) - len(v)) for v in grouped.values()]
                    close(min(dropped), r["delete_min"], 5.1e-10)
                    close(max(dropped), r["delete_max"], 5.1e-10)
                    close(sd, r["sd"], 5.1e-10)
                    if sd > 1e-12:
                        rhos.append(np.abs(sample - avg) / sd)
                    else:
                        ok(not r["low"] and not r["high"], "Zero variation")
                c = np.percentile(np.max(np.stack(rhos), axis=0), 95)
                for r in pieces:
                    close(c, r["critical"], 5.1e-10)
                    if r["low"]:
                        x = values[r["contrast"]] / UNIT
                        close(x.mean() - c * float(r["sd"]), r["low"], 4e-9)
                        close(x.mean() + c * float(r["sd"]), r["high"], 4e-9)
                    verified += 1
        return verified
