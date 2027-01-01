"""UTC flare days with at least twelve hours' notice. Validation selects thresholds."""

import argparse, gzip, hashlib, json, sys, tempfile
from pathlib import Path
from collections import Counter

from comparison import BASE, Calendar, Problem, need, np, save, write, sha, bounds_pair
from common import read, encode

DIGEST = "7d80fdf3697ad36d919f637ab1bdfee0d9e8299520618cd35acbe71a910b66ff"
NAMES = ["latest", "ridge", "boost", "mlp"]
YEARS = ["val", "2025", "2026"]


def source():
    payload = gzip.decompress((BASE / "days.json.gz").read_bytes())
    need(hashlib.sha256(payload).hexdigest() == DIGEST, "D5 payload changed")
    return json.loads(payload)


def features(issue, target, cycle, x):
    return dict(
        issued=issue,
        target=target,
        cycle=cycle,
        **{f"value_{i}": ("" if v is None else v) for i, v in enumerate(x)},
    )


def queries(data):
    for year in YEARS:
        for t, day in data["panels"][year].items():
            for cycle, issue, links, rows in day["rows"]:
                for mask, (values, probs) in enumerate(rows[:-1]):
                    key = hashlib.sha256(
                        encode(["flare-v1", year, t, issue, links, mask])
                    ).hexdigest()[:24]
                    yield dict(
                        id=key,
                        split=("validation" if year == "val" else "test"),
                        **features(issue, t, cycle, values),
                    ), probs


def attach(data, path):
    rows = read(path)
    need(rows and list(rows[0]) == ["id", "p"], "Require id,p")
    values = {}
    for r in rows:
        need(
            list(r) == ["id", "p"] and r["p"] is not None and r["id"] not in values,
            "Invalid or duplicate row",
        )
        p = float(r["p"])
        need(0 <= p <= 1, "Probability range")
        values[r["id"]] = p
    for row, probs in queries(data):
        k = row["id"]
        need(k in values, "Missing ID " + k)
        probs.append(values.pop(k))
    need(not values, "Unknown IDs")


def day_links(day):
    return sorted({(s, f) for _, _, links, _ in day["rows"] for s, f in links})


def options(day, lost, m):
    out = []
    for cycle, issue, links, rows in day["rows"]:
        mask = sum(1 << i for i, (_, f) in enumerate(links) if f in lost)
        values, probs = rows[mask]
        if mask == len(rows) - 1:
            probs = [probs[0]] * m
        out.append(probs)
    return np.array(out)


def thresholds(days, m, rate):
    neg = np.array([options(d, set(), m).max(0) for d in days.values() if d["y"] == 0])
    return np.sort(neg, axis=0)[-1 - len(neg) * rate // 100]


class Daily:
    def __init__(self, year, days, names, q):
        self.year, self.names, self.days, self.q = year, names, days, q
        self.calendar = Calendar({f for d in days.values() for f in day_links(d)})
        index = {f: j for j, f in enumerate(self.calendar.files)}
        terms = {k: Counter() for k in ("hits", "false")}
        self.known = Counter(d["y"] for d in days.values())
        # For each day form its complete truth table. Convert each local indicator
        # into a sum of coefficients activated when all files in a subset are lost.
        for day in days.values():
            if day["y"] is None:
                continue
            links = [f for _, f in day_links(day)]
            need(len(links) <= 3, "Too many early slots")
            field = "hits" if day["y"] else "false"
            values = []
            keys = []
            for mask in range(1 << len(links)):
                dropped = [f for j, f in enumerate(links) if mask >> j & 1]
                keys.append(tuple(index[f] for f in dropped))
                values.append((options(day, dropped, len(names)) > q).any(0))
            z = np.array(values, dtype="int64")
            for b in range(len(links)):
                a = z.reshape(-1, 2, 1 << b, len(names))
                a[:, 1] -= a[:, 0]
            for k, v in zip(keys, z):
                for j, x in enumerate(v):
                    terms[field][j, k] += int(x)
        self.obj = {}
        for j, name in enumerate(names):
            self.obj[name] = {
                key: Problem(
                    self.calendar.files,
                    counts[j, ()],
                    {k: -v for (i, k), v in counts.items() if i == j and k},
                )
                for key, counts in terms.items()
            }
        self.base = self.replay([])
        self.cache = {(): self.base}

    def replay(self, ids):
        lost = set(self.calendar.files[i] for i in ids)
        hits = [{} for _ in self.names]
        fp = [[] for _ in self.names]
        brier = np.zeros(len(self.names))
        for t, d in self.days.items():
            if d["y"] is None:
                continue
            p = options(d, lost, len(self.names))
            brier += ((p - d["y"]) ** 2).mean(0)
            for j in np.flatnonzero((p > self.q).any(0)):
                if d["y"]:
                    hits[j][t] = 47.5 - 12 * int(np.argmax(p[:, j] > self.q[j]))
                else:
                    fp[j].append(t)
        return {
            name: dict(
                hits=len(hits[j]),
                false=len(fp[j]),
                event_leads=hits[j],
                false_dates=fp[j],
                brier=float(brier[j] / (self.known[1] + self.known[0])),
            )
            for j, name in enumerate(self.names)
        }

    def detail(self, name, ids):
        if tuple(ids) not in self.cache:
            self.cache[tuple(ids)] = self.replay(ids)
        r = self.cache[tuple(ids)][name]
        for field, obj in self.obj[name].items():
            need(r[field] == obj.value(ids), "D5 replay")
        before = set(self.base[name]["event_leads"])
        after = set(r["event_leads"])
        return dict(**r, lost=sorted(before - after), gained=sorted(after - before))

    def summary(self):
        rows = []
        for j, name in enumerate(self.names):
            low, ids = self.calendar.optimum(self.obj[name]["hits"])
            high, fids = self.calendar.optimum(self.obj[name]["false"], True)
            need(
                self.detail(name, ids)["hits"] == low and self.detail(name, fids)["false"] == high,
                "day endpoints",
            )
            b = self.base[name]
            rows.append(
                dict(
                    panel=self.year,
                    model=name,
                    **self.calendar.info(),
                    q=float(self.q[j]),
                    positives=self.known[1],
                    negatives=self.known[0],
                    unknown=self.known[None],
                    intact=b["hits"],
                    minimum=low,
                    false_days=b["false"],
                    max_false_days=high,
                    brier=b["brier"],
                    min_ids=" ".join(map(str, ids)),
                    false_ids=" ".join(map(str, fids)),
                )
            )
        return rows


def score(data, dest, rate=5, path=None, against=None):
    names = NAMES.copy()
    if path:
        attach(data, path)
        names.append("entry")
    if against:
        attach(data, against)
        names.append("other")
    val = data["panels"]["val"]
    q = thresholds(val, len(names), rate)
    out = []
    panels = {}
    gaps = []
    for year in YEARS:
        daily = Daily(year, data["panels"][year], names, q)
        rows = daily.summary()
        if year == "val":
            need(
                all(r["false_days"] * 100 <= rate * r["negatives"] for r in rows), "Validation FPR"
            )
            chosen = min(rows, key=lambda r: (-r["intact"], r["max_false_days"]))["model"]
            save(
                dest / "selection.json",
                dict(
                    selected=chosen,
                    validation=rows,
                    rate=rate,
                    source=DIGEST,
                    input_sha256=sha(path) if path else None,
                    **({"against_sha256": sha(against)} if against else {}),
                ),
            )
        cases = {}
        for row in rows:
            m = row["model"]
            cases[m] = daily.detail(m, list(map(int, row["min_ids"].split())))
        a = "entry" if path else "mlp"
        b = "other" if against else "latest"
        pair = bounds_pair(daily.calendar, daily.obj, a, b, daily.detail)
        gaps.append(
            dict(panel=year, first=a, second=b, **{k: v["value"] for k, v in pair.items()})
        )
        save(
            dest / (year + ".json"),
            dict(
                **daily.calendar.rules,
                first=a,
                second=b,
                paired=pair,
                intact=daily.base,
                min_cases=cases,
            ),
        )
        out.extend(rows)
        panels[year] = daily
    write(dest / "scores.csv", out)
    from report_fair import render

    write(dest / "paired.csv", gaps)
    render(dest, out, gaps, True)
    print("Validation choice", chosen, "at", rate, "%")
    return panels, chosen


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for verb in ("prepare", "example", "score"):
        p = sub.add_parser(verb, aliases=["fair"] if verb == "score" else [])
        p.add_argument("--out", type=Path, required=True)
    p.add_argument("--against", type=Path, help="Optional second CSV instead of latest")
    p.add_argument("--predictions", type=Path)
    p.add_argument("--rate", type=int, choices=[1, 5, 10], default=5)
    sub.choices["example"].add_argument("--data", type=Path, required=True)
    a = parser.parse_args()
    need(not a.out.exists(), "Output exists")
    if a.action == "example":

        def latest(row):
            return next(row[f"value_{j}"] for j in range(3, -1, -1) if row[f"value_{j}"])

        write(a.out, [dict(id=r["id"], p=latest(r)) for r in read(a.data / "queries.csv")])
        return
    a.out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=a.out.parent) as folder:
        dest = Path(folder) / "results"
        dest.mkdir()
        data = source()
        if a.action == "prepare":
            write(
                dest / "train.csv",
                [dict(**features(i, t, c, x), y=y) for i, t, c, x, y in data["train"]],
            )
            rows = [r for r, p in queries(data)]
            need(len(rows) == len({r["id"] for r in rows}), "ID collision")
            write(dest / "queries.csv", rows)
        else:
            score(data, dest, a.rate, a.predictions, a.against)
        dest.rename(a.out)


if __name__ == "__main__":
    main()
