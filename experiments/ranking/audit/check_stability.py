"""Independently check the half-gap margins, field alternatives and omissions."""

import argparse
import csv
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
import sys
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from replica import Replica, raw, read, unique, ok, midnight, date_at, weather
from independent import UNIT

N = 1004


def signed(rows):
    h = sum(rows[:3])
    return (
        [-2 * x for x in rows] + [x if x <= 0 else 3 * x for x in rows] + [-h if h <= 0 else -3 * h]
    )


def edition_audit(v, folder, report, ref):
    # The archived verifiers file is independently derived in the parent
    # verifier audit. Recheck its digest and use the distinct values per target.
    ok(
        sha256((folder / "verifiers.csv").read_bytes()).hexdigest()
        == "00f5f1bf5707d970071f19393e565cde10678e1c48d896c646cbc4f6e1b5b806",
        "Versions",
    )
    truth = {}
    for q in read(folder / "verifiers.csv"):
        t = q["target"]
        vals = {int(q[k]) * UNIT for k in ("report", "first", "last", "dsd") if q[k]}
        y = v.y[t] * UNIT
        ok(y in vals and len(vals) <= 2, "Field menu")
        truth[t] = [y] + sorted(vals - {y})
    dates = sorted(t for t in truth if len(truth[t]) == 2)
    ok(report["target_dates"] == dates and len(dates) == 13, "Disagreements")
    keys = ["H", "H", "H", "P", "P", "G", "G", "G", "Q", "Q"]
    leads = [21, 45, 69, 21, 45, 21, 45, 69, 21, 45]
    paths = {}
    for (target, h), r in v.predictions.items():
        day = date_at(midnight(target) + (20 - h) * 3600)
        paths.setdefault(day, {})[h] = target, r
    # Enumerate at most eight edition assignments locally, then sum the
    # appropriate row for each of the 8,192 global target masks.
    mask = np.arange(8192)
    totals = np.zeros((8192, 21), dtype=np.int64)
    fixed = np.zeros(21, dtype=np.int64)
    for day, items in sorted(paths.items()):
        variants = sorted(t for t, row in items.values() if t in dates)
        for bits in product((0, 1), repeat=len(variants)):
            use = dict(zip(variants, bits))
            row = []
            for k, h in zip(keys, leads):
                if h not in items:
                    row.append(0)
                else:
                    t, p = items[h]
                    y = truth[t][use.get(t, 0)]
                    row.append(abs(p[k + "_plus"] - y) - abs(p[k] - y))
            if not any(bits):
                ok(list(ref[day][()][:10]) == row, day)
            if not variants:
                fixed += signed(row)
            else:
                applicable = np.ones(len(mask), bool)
                for d, b in use.items():
                    applicable &= ((mask >> dates.index(d)) & 1) == b
                totals[applicable] += signed(row)
    totals += fixed
    ok(
        len(totals) == report["editions"]
        and int((totals.min(axis=1) > 0).sum()) == report["positive_editions"],
        "Edition tally",
    )
    entries = read(folder / "editions.csv")
    for j, r in enumerate(entries):
        col = totals[:, j]
        ok(
            int(r["minimum_mask"]) == col.argmin() and int(r["maximum_mask"]) == col.argmax(),
            "Masks",
        )
        for label, actual in (("original", col[0]), ("minimum", col.min()), ("maximum", col.max())):
            ok(abs(float(r[label]) - actual / (2 * N * UNIT)) <= 5.1e-11, label)
    return [q["margin"] for q in entries]


def omit(daily, days, selected, key, proofs, discover):
    # Direct enumeration of per-decision maxima. A missed current
    # report gives zero in all ten columns under the locked cap.
    kept = daily[~selected]
    original = -kept.sum(0)
    ok(min(original) > 0, "Nonnegative original gap")
    separate = 2 * np.maximum(kept, 0).sum(0) > original
    if discover:
        for w in ([1, 1, 1] + [0] * 7, [3, 2, 1] + [0] * 7):
            if 2 * np.maximum(kept @ w, 0).sum() <= original @ w:
                proofs[key] = dict(weights=w)
                break
        else:
            from size import discover as solve

            opts = [
                {(): tuple(map(int, r)), (str(i),): (0,) * 10}
                for i, r in enumerate(kept)
                if np.any(r)
            ]
            sol = solve(opts, tuple(map(int, original)))
            proofs[key] = sol
    cert = proofs[key]
    w = cert["weights"]
    ok(len(w) == 10 and min(w) >= 0 and sum(w) > 0 and all(type(x) is int for x in w), "Prices")
    target = sum(x * int(y) for x, y in zip(w, original))
    best = sum(max(0, sum(x * int(y) for x, y in zip(w, row))) for row in kept)
    if 2 * best <= target:
        shared = False
    else:
        files = cert["files"]
        ok(
            len(files) == len(set(files))
            and all(0 <= int(i) < len(kept) and np.any(kept[int(i)]) for i in files),
            "Omission witness",
        )
        retained = kept.copy()
        retained[[int(x) for x in files]] = 0
        ok((2 * retained.sum(0) > original).all(), key)
        shared = True
    return int(separate.sum()), shared


def audit(folder, path, proofs, out, discover):
    doc = json.loads((folder / "summary.json").read_bytes())
    v = Replica(raw(path))
    v.ridge()
    table, labels = weather(v, 3542)
    ok(all(not any(row[max(row, key=len)][:10]) for row in table.values()), "Fallback assumption")
    names = edition_audit(v, folder, doc, table)
    ok(
        names
        == ["original_" + s for s in labels[:10]]
        + ["separate_" + s for s in labels[:10]]
        + ["joint_H"],
        "Quantities",
    )
    days = list(table)
    rawdata = np.array([r[()][:10] for r in table.values()], dtype=np.int64)
    margins = np.array([signed(list(map(int, z))) for z in rawdata], dtype=np.int64)
    check = {}
    ledger = []
    summary = []
    for width, legacy in ((28, False), (56, False), (28, True)):
        groups = {}
        for i, d in enumerate(days):
            year = int(d[:4])
            unit = int((midnight(d) - midnight(d[:4] + "-01-01")) // (86400 * width))
            if year == 2023 and not legacy:
                unit = -1
            groups.setdefault((year, unit), []).append(i)
        name = "calendar28" if legacy else "bands"
        band = unique(
            [q for q in read(folder / (name + ".csv")) if int(q["width"]) == width],
            lambda r: r["margin"],
        )
        deleted = unique(
            [
                q
                for q in read(folder / ("calendar28_omit.csv" if legacy else "deletions.csv"))
                if int(q["width"]) == width
            ],
            lambda r: (int(r["year"]), int(r["block"])),
        )
        spec = doc["earlier_calendar"] if legacy else doc["sensitivity"][0 if width == 28 else 1]
        rng = np.random.default_rng(151201)
        freq = {}
        for y in sorted({k[0] for k in groups}):
            keys = [k for k in groups if k[0] == y]
            m = len(keys)
            draws = rng.multinomial(m, [1 / m] * m, size=10000)
            for j, k in enumerate(keys):
                freq[k] = draws[:, j]
        scored = np.zeros((10000, len(names)), dtype=np.int64)
        counts = np.zeros(10000, dtype=np.int64)
        positive = 0
        rates = []
        for k, idx in groups.items():
            vals = margins[idx].sum(axis=0)
            scored += freq[k][:, None] * vals
            counts += freq[k] * len(idx)
            use = np.zeros(len(days), bool)
            use[idx] = True
            left = margins[~use]
            expected = left.mean(0) * len(days) / (2 * UNIT * N)
            positive += int(min(expected) > 0)
            actual = deleted[k]
            ok(
                len(idx) == int(actual["n"])
                and max(abs(float(actual[tag]) - e) for tag, e in zip(names, expected)) <= 5.1e-11,
                "Deletion",
            )
            key = f"{width}-{k[0]}-{k[1]}"
            separate, shared = omit(rawdata, days, use, key, proofs, discover)
            check[key] = True
            rates.append((separate, shared))
            ledger.append(
                dict(
                    calendar="prior" if legacy else "fixed",
                    width=width,
                    first=days[min(idx)],
                    last=days[max(idx)],
                    key=key,
                    separate=separate,
                    shared=int(shared),
                    simple=int(min(expected) > 0),
                )
            )
        ok(
            positive == spec["positive_deletions"] and len(groups) == spec["units"],
            "Deletion tally",
        )
        vals = (scored * 1.0 / counts[:, None]) * (len(days) / (2 * UNIT * N))
        ok(int((vals.min(axis=1) > 0).sum()) == spec["positive_draws"], "Draw tally")
        nominal = margins.sum(0) / (2 * UNIT * N)
        sd = vals.std(axis=0, ddof=1)
        z = np.abs((vals - nominal) / sd)
        c = np.quantile(z.max(axis=1), 0.95, method="higher")
        for i, q in enumerate(names):
            ref = band[q]
            for field, value in (
                ("sd", sd[i]),
                ("estimate", nominal[i]),
                ("critical", c),
                ("low", nominal[i] - sd[i] * c),
                ("high", nominal[i] + sd[i] * c),
            ):
                ok(abs(float(ref[field]) - value) <= 5.1e-11, (q, field))
            ok(int(ref["n_nonpositive"]) == int((vals[:, i] <= 0).sum()), "Signs")
        summary.append(
            dict(
                width=width,
                calendar="prior" if legacy else "fixed",
                units=len(groups),
                simple=positive,
                individual=sum(a == 10 for a, b in rates),
                conflict=sum(a == 10 and not b for a, b in rates),
                shared=sum(b for a, b in rates),
            )
        )
    ok(check.keys() == proofs.keys(), "Extra proofs")
    out.mkdir(parents=True)
    with (out / "omissions.csv").open("x", encoding="utf8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=list(ledger[0]), lineterminator="\n")
        wr.writeheader()
        wr.writerows(ledger)
    (out / "checks.json").write_bytes(
        (json.dumps(dict(editions=8192, summary=summary), indent=2, sort_keys=True) + "\n").encode()
    )
    print(summary)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    for k in ("inputs", "stability", "proofs", "out"):
        ap.add_argument(k, type=Path)
    ap.add_argument("--discover", action="store_true")
    a = ap.parse_args()
    ok(
        sha256((HERE / "OMISSIONS.md").read_bytes()).hexdigest()
        == "95aa77d96b5e15e128656e2a80274087214ac9459b03c2af2665a72263eea89a",
        "Omission design",
    )
    z = {} if a.discover else json.loads(a.proofs.read_bytes())
    audit(a.stability, a.inputs, z, a.out, a.discover)
    if a.discover:
        with a.proofs.open("x", encoding="utf8", newline="\n") as f:
            json.dump(z, f, sort_keys=True, indent=2)
            f.write("\n")
