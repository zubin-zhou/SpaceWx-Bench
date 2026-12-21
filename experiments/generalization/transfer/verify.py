"""Independent reconstruction and exact checks from the released numeric fields.
No imports from the replay. Refuse optimized Python because checks use assertions.
"""

import csv
import hashlib
import io
import json
import zipfile
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent
DAY = timedelta(days=1)
CODES = {
    "direction": ("x", "direction"),
    "raw": ("x", "raw"),
    "mid": ("x", "mid"),
    "trend": ("x", "trend"),
    "capped": ("x", "capped"),
    "vs_mid": ("mid", "direction"),
    "vs_trend": ("trend", "direction"),
}
KEYS = ("x", "raw", "mid", "trend", "capped", "direction")
SPANS = {
    "N96": ("1996-01-01", "2012-12-31"),
    "N15": ("2015-01-01", "2022-12-29"),
    "N24": ("2024-01-01", "2026-09-30"),
    "B01": ("2001-06-01", "2012-12-31"),
    "B13": ("2013-01-01", "2026-09-30"),
}


def read(z, path):
    with io.TextIOWrapper(z.open(path), encoding="utf8") as stream:
        yield from csv.DictReader(stream)


def results(loc, k):
    with (loc / (k + ".csv")).open(encoding="utf8") as stream:
        return list(csv.DictReader(stream))


def packed(z, names):
    assert len(z.namelist()) == len(names)
    for k, h in names.items():
        assert hashlib.sha256(z.read(k)).hexdigest() == h, k


def close(row, k, x):
    assert row[k] and abs(float(row[k]) - x) < 5.01e-9, (k, row.get(k), x)


def intake():
    by = defaultdict(list)
    with zipfile.ZipFile(ROOT / "inputs.zip") as f:
        packed(f, json.loads((ROOT / "inputs.json").read_bytes()))
        for v in read(f, "events.csv"):
            if v["status"] == "ready":
                assert v["stamp"][:10] >= v["day"]
                by[v["group"]].append(v)
        labels = {a["day"]: int(a["flux"]) * 2 for a in read(f, "target.csv") if a["flux"]}
    assert len(labels) == 11230 and "1996-02-22" not in labels
    return by, labels


def candidates(events, region, setting, hhmm):
    led = {}
    for record in events[region]:
        k = date.fromisoformat(record["day"])
        minute = max(record["stamp"], record["second"])
        if region not in ("N15", "N24") and minute >= str(k) + "T" + hhmm + ":00Z":
            continue
        if setting == "same" and record["stamp"] != record["second"]:
            continue
        if setting == "table" and (
            record["table_check"] != "aligned"
            or record["table_issue"] > str(k) + "T13:00:00Z"
            or record["table_issue"][:10] != str(k)
        ):
            continue
        values = tuple(int(record[q]) if record[q] else None for q in ("x", "f1", "f2", "f3"))
        if setting in ("nonzero", "floor40") and any(
            x is not None and x < (1 if setting == "nonzero" else 40) for x in values
        ):
            continue
        when = (record["stamp"], record["second"]) if region in ("DAYPRE", "3HRCON") else (minute,)
        if k in led:
            old = led[k]
            if when == old[0]:
                assert values == old[2]
                if old[1] < record["key"]:
                    continue
            elif (when > old[0]) == (setting == "first"):
                continue
        led[k] = (when, record["key"], values)
    return led


def reconstruct(archive, events, file):
    panel, setting = file[:-4].split("-")
    variant = None
    if panel not in SPANS:
        variant = setting
        version = panel
        panel = "N24"
        setting = "floor40" if version == "floor40" else "base"
        x_alt = candidates(events, "3HRCON", version, "23:00")
        f_alt = candidates(events, "DAYPRE", version, "23:00")
    belgian = panel[0] == "B"
    hhmm = {"early": "12:30", "late": "14:00"}.get(setting, "13:00") if belgian else "23:00"
    roster = candidates(events, "B" if belgian else panel, setting, hhmm)
    start, last = map(date.fromisoformat, SPANS[panel])
    cases = []
    cache = {}
    for j, row in enumerate(read(archive, file)):
        t = start + (j // 3) * DAY
        step = (j % 3) + 1
        d = t - (step - int(belgian)) * DAY
        deadline = str(d) + "T" + hhmm + ":00Z"
        assert (row["day"], row["target"], row["step"], row["deadline"]) == (
            str(d),
            str(t),
            str(step),
            deadline,
        )
        if d not in cache:
            prev = [roster.get(d - i * DAY) for i in range(8)]
            prev = [v if v and v[0][0] <= deadline else None for v in prev]
            cache[d] = prev
        prev = cache[d]
        old = prev[step]
        prior = old[2][0] if old else None
        assert row["history"] == (old[1] if old else "")
        assert row["prior"] == (str(prior) if old else "")
        backup = 100
        for v in reversed(prev[1:]):
            if v:
                backup = v[2][0]
        assert int(row["backup"]) == backup
        obs = forecast = prev[0] if prev[0] and prev[0][2][step] is not None else None
        if variant in ("change_x", "both"):
            obs = x_alt.get(d)
        if variant in ("change_f", "both"):
            forecast = f_alt.get(d)
        assert row["observation"] == (obs[1] if obs else "") and row["forecast"] == (
            forecast[1] if forecast else ""
        )
        active = bool(obs and forecast)
        assert int(row["active"]) == active
        if not active:
            pred = [backup] * 6
        else:
            x = obs[2][0]
            f = forecast[2][step]
            q = prior if prior is not None else x
            if q < x < f or q > x > f:
                a = f
            elif q == x or f == x:
                a = (x + f) / 2
            else:
                a = x
            capped = (x + sorted([x - 3, x + 3, f])[1]) / 2
            pred = [x, f, (x + f) / 2, (3 * x - q) / 2, capped, a]
        assert [int(row[k]) for k in KEYS] == [2 * p for p in pred], (file, j)
        cases.append((str(d), str(t), step, active, dict(zip(KEYS, [int(2 * p) for p in pred]))))
    assert len(cases) == 3 * ((last - start).days + 1)
    return cases


def diffs(cases, labels, comparison):
    a, b = CODES[comparison]
    return [
        (d, n, int(active), abs(p[a] - labels[t]), abs(p[b] - labels[t]), p["x"])
        for d, t, n, active, p in cases
        if t in labels
    ]


def score_check(cases, labels, rows):
    output = {}
    for key, (a, b) in CODES.items():
        matrix = diffs(cases, labels, key)
        g = defaultdict(dict)
        x = {}
        for d, n, active, left, right, v in matrix:
            if active:
                g[d][n] = left - right
                if d in x:
                    assert x[d] == v
                x[d] = v
            else:
                assert left == right
        selected = {d: tuple(u[n] for n in [1, 2, 3]) for d, u in g.items() if len(u) == 3}
        for scope in ("1", "2", "3", "calendar", "complete"):
            row = rows[scope, key]
            group = [
                v
                for v in matrix
                if (
                    scope == "calendar"
                    or scope == str(v[1])
                    or (scope == "complete" and v[0] in selected)
                )
            ]
            assert int(row["scored"]) == len(group)
            left = sum(v[3] for v in group)
            right = sum(v[4] for v in group)
            assert [int(row[k]) for k in ["without2", "with2", "delta2"]] == [
                left,
                right,
                left - right,
            ]
            close(row, "gain", (left - right) / 2 / len(group))
            if scope == "calendar":
                miss = sum(abs(v[a] - v[b]) for d, t, n, active, v in cases if t not in labels)
                close(row, "upper", (left - right + miss) / 2 / len(cases))
                close(row, "lower", (left - right - miss) / 2 / len(cases))
        output[key] = (
            selected,
            x,
            {d: tuple(v.get(i, 0) for i in (1, 2, 3)) for d, v in g.items()},
        )
    return output


def deplete(values):
    histogram = Counter(v if v > 0 else 0 for v in values)
    u = [0]
    for size in sorted(histogram, reverse=True):
        u.extend(
            range(u[-1] + size, u[-1] + (histogram[size] + 1) * size, size)
            if size
            else [u[-1]] * histogram[0]
        )
    return np.asarray(u, dtype=np.int64)


def max_removed(docs, extra=None, dp=False):
    # In each block consider all feasible counts k. Each column can sacrifice
    # its best k uses. Compute the best allocation across blocks by max-plus DP.
    by = defaultdict(list)
    for day, v in docs.items():
        by[day[:7], extra[day] if extra else 0].append(v)
    state = np.zeros(1, dtype=np.int64)
    flat = []
    for group in by.values():
        scores = [sorted(vec, reverse=True) for vec in zip(*group, strict=True)]
        marginals = [sum(v) for v in zip(*scores, strict=True)]
        if dp:
            a = np.full(len(state) + len(group), -(10**12), dtype=np.int64)
            val = 0
            for k, term in enumerate([0] + marginals):
                val += term
                np.maximum(a[k : k + len(state)], state + val, out=a[k : k + len(state)])
            state = a
        flat.extend(marginals)
    result = deplete(flat)
    if dp:
        assert np.array_equal(result, np.maximum.accumulate(state))
    return result


def validate_line(doc, line, extra=None, dp=False):
    total = sum(sum(g) for g in doc.values())
    assert total == int(line["total2"]) and len(doc) == int(line["files"])
    base = deplete(sum(v) for v in doc.values())
    curves = {"file": base}
    if "month" in line:
        curves["month"] = max_removed(doc, dp=dp)
    if "month_x" in line:
        curves["month_x"] = max_removed(doc, extra=extra)
    if "per_step" in line:
        curves["per_step"] = sum(
            (deplete(values) for values in zip(*doc.values(), strict=True)),
            np.zeros(len(base), dtype=np.int64),
        )
        curves["selective"] = deplete(sum(v for v in row if v > 0) for row in doc.values())
    for k, v in curves.items():
        assert int(line[k]) == np.searchsorted(v, total), line
    if "month" in line:
        width = int(line["file"]) - int(line["month"])
        assert width == int(line["gap"]) and width >= 0
        assert line["result"] == (
            "nonpositive" if total <= 0 else "tie" if not width else "separated"
        )
    return {k: total - v for k, v in curves.items()}


def product_check(versions, labels, output):
    master = versions["original"]
    mem = {}
    for change, alt in versions.items():
        if change == "original":
            continue
        for key, (a, b) in CODES.items():
            parts = defaultdict(int)
            observations = []
            for i, (left, right) in enumerate(zip(master, alt, strict=True)):
                d, t, n, old, p = left
                new, q = right[3:]
                assert left[:3] == right[:3]
                y = labels[t]
                val = abs(q[a] - y) - abs(q[b] - y) - abs(p[a] - y) + abs(p[b] - y)
                parts["values2" if old and new else "lost2" if old else "added2"] += val
                observations.append(
                    (
                        n,
                        val,
                        old and new,
                        all(v[i][3] for v in versions.values()),
                        abs(q[b] - p[b]),
                        abs(q[b] - y) - abs(p[b] - y),
                    )
                )
            for scope in ["calendar", "paired", "all_four"]:
                for n in range(4):
                    r = output[change, key, scope, str(n)]
                    sel = [
                        v
                        for v in observations
                        if (not n or v[0] == n)
                        and (scope == "calendar" or v[2 if scope == "paired" else 3])
                    ]
                    assert len(sel) == int(r["uses"]) and sum(v[1] for v in sel) == int(r["delta2"])
                    for k, pos in [("change_gain", 1), ("mean_abs_change", 4), ("delta_mae", 5)]:
                        close(r, k, sum(v[pos] for v in sel) / 2 / len(sel))
                    if not n and scope == "calendar":
                        assert all(int(r[k]) == parts[k] for k in ["values2", "lost2", "added2"])
                        mem[(change, key)] = int(r["delta2"])
    return len(mem) * 12


def verify(issued, folder):
    if not __debug__:
        raise RuntimeError("Assertions required")
    events, y = intake()
    primary = {}
    counters = Counter()

    def rows(file, keys=("panel", "screen", "pair")):
        return {tuple(r[k] for k in keys): r for r in results(folder, file)}

    gains = rows("mae", ("panel", "screen", "scope", "pair"))
    links = rows("linked")
    calendar = rows("calendar")
    steps = rows("later")
    byyear = results(folder, "years")
    deletion = results(folder, "delete")
    with zipfile.ZipFile(issued) as z, zipfile.ZipFile(folder / "curves.zip") as paths:
        packed(z, json.loads((ROOT / "issued.json").read_bytes()))
        packed(paths, json.loads((folder / "curves.json").read_bytes()))
        for p, s in sorted({(p, s) for p, s, k in links}):
            cases = reconstruct(z, events, f"{p}-{s}.csv")
            counters["predictions"] += len(cases)
            led = score_check(
                cases,
                y,
                {(scope, k): r for (i, j, scope, k), r in gains.items() if (i, j) == (p, s)},
            )
            if s == "base":
                primary[p] = led
            for k, (triples, x, full) in led.items():
                curves = validate_line(triples, links[p, s, k], x, dp=s == "base")
                all_paths = validate_line(full, calendar[p, s, k])
                validate_line({d: g[1:] for d, g in triples.items()}, steps[p, s, k])
                counters["threshold_panels"] += 3
                if s != "base":
                    continue
                counters["dynamic_programs"] += 1
                for tag, value in [("calendar", all_paths), ("complete", curves)]:
                    checked = list(read(paths, f"{p}/{k}/{tag}.csv"))
                    expected = len(value["file"])
                    assert len(checked) == expected
                    for j, r in enumerate(checked):
                        assert int(r["k"]) == j and all(
                            int(r[name + "_gain2"]) == v[j] for name, v in value.items()
                        )
                    counters["curve_points"] += len(value) * expected
                for line in byyear + deletion:
                    if (p, k) != (line["panel"], line["pair"]):
                        continue
                    sub = {
                        d: v
                        for d, v in triples.items()
                        if ("year" in line and d[:4] == line["year"])
                        or ("dropped" in line and d[:4] != line["dropped"])
                    }
                    validate_line(sub, line)
                    counters["time_slices"] += 1
        for line in results(folder, "aligned"):
            us, be = line["window"].split("-")

            def targetset(name):
                data = primary[name][line["pair"]][0]
                return {
                    (date.fromisoformat(d) + int(name == us) * DAY).isoformat(): d for d in data
                }

            left, right = targetset(us), targetset(be)
            p = line["panel"]
            mapping = left if p == us else right
            start, last = SPANS[be if us == "N96" else us]
            selected = {
                d: primary[p][line["pair"]][0][d]
                for t, d in mapping.items()
                if (line["scope"] == "window" or t in left and t in right)
                and t >= start
                and date.fromisoformat(t) + 2 * DAY <= date.fromisoformat(last)
            }
            validate_line(selected, line)
            counters["aligned"] += 1
        allv = results(folder, "products")
        for s in ("last", "first", "nonzero", "floor40"):
            variants = {
                "original": reconstruct(
                    z, events, "N24-floor40.csv" if s == "floor40" else "N24-base.csv"
                )
            }
            for name in ("change_x", "change_f", "both"):
                variants[name] = reconstruct(z, events, s + "-" + name + ".csv")
                counters["predictions"] += len(variants[name])
            index = {
                (r["variant"], r["pair"], r["scope"], r["step"]): r
                for r in allv
                if r["screen"] == s
            }
            counters["product_records"] += product_check(variants, y, index)
    assert counters["dynamic_programs"] == 35 and counters["product_records"] == len(allv) == 1008
    return dict(counters)


if __name__ == "__main__":
    import sys

    print(json.dumps(verify(Path(sys.argv[1]), Path(sys.argv[2])), indent=2, sort_keys=True))
