"""Independent audits of the post-design stress checks. Uses no search code."""

import json
from collections import defaultdict
from fractions import Fraction as F

import numpy as np
from audit_timing import validate, weather
from independent import LEADS, UNIT, close, ok, read, sec, stamp, unique

MORE = [
    "D-F",
    "D-X",
    "U-T",
    "D-U",
    "D-T",
    "Dr-Cr",
    "Dr-D",
    "Cr-C",
    "Bmr-Amr",
    "Dr-half",
    "Dr-trend",
    "Dr-G_plus",
]


def medians(x, gap, y, eligible):
    # Median of a multiset with |step| copies of the implied rational weight.
    # Clip knots to [0,1] first. Sort once per horizon and feedback source.
    order = sorted(
        (min(F(1), max(F(0), F(int(yi - xi), int(gi)))), i)
        for i, (xi, gi, yi) in enumerate(zip(x, gap, y))
        if gi
    )
    keys = [j for val, j in order]
    cumulative = (eligible[:, keys] * np.abs(gap[keys])).cumsum(axis=1)
    n = cumulative[:, -1]
    left = np.argmax(2 * cumulative >= n[:, None], axis=1)
    right = np.argmax(2 * cumulative > n[:, None], axis=1)
    return [
        sorted([order[lo][0], order[r][0], F(1, 2)])[1] if count else F(1, 2)
        for lo, r, count in zip(left, right, n)
    ]


def extra_controls(v, folder, out, original):
    cases = unique(read(folder / "controls.csv"), lambda r: (r["target"], int(r["lead"])))
    ok(cases.keys() == v.test_keys, "Controls roster")
    replay = unique(read(out / "expanded_gaps.csv"), lambda r: r["target"])
    data = {tag: column for tag, column in original.items()}
    idx = np.array([v.copies.get(d, (2**48, 0))[0] for d in v.days])
    dsd = np.array([v.available[t] for t in v.days])
    reports = np.array([v.copies.get(t, (0, 0))[1] for t in v.days])
    observed = np.array([v.y[t] for t in v.days])
    groups = {}
    extra = {}
    annual = np.array([sec(str(int(t[:4]) - 1) + "-12-05T00:00:00Z") for t in v.test])
    for h in LEADS:
        issue = [v.views[t, h] for t in v.days]
        x, f, lag = [np.array([z[k] for z in issue]) for k in (2, 3, 4)]
        eligible = np.array([bool(z[1]) for z in issue])
        clock = np.array([z[0] for z in issue[-1004:]])
        yes = np.sign(f - x) == np.sign(lag)
        agree = np.where((x == f) | (lag == 0), 0, np.where(yes, 1, -1))
        for method in ("F", "X", "T", "U", "Cr", "Dr", "Amr", "Bmr"):
            both = method in ("Amr", "Bmr")
            at = np.maximum(idx, dsd) if both else idx
            y = observed if method == "Amr" else reports
            mask = ((annual if both else clock)[:, None] > at[None, :]) & eligible[None, :]
            condition = {"F": np.sign(f - x), "X": np.sign(lag), "U": agree, "Dr": agree}.get(
                method
            )
            if condition is not None:
                subset = (
                    mask
                    & (condition[None, :] == condition[-1004:, None])
                    & (condition[None, :] != 0)
                )
                use = subset.any(1)
                mask[use] = subset[use]
            gap = lag if method in ("T", "U") else f - x
            if method.endswith("r"):
                q = medians(x, gap, y, mask)
            else:
                losses = np.vstack([np.abs(4 * (x - y) + j * gap) for j in range(5)])
                risk = losses @ mask.T.astype(np.int64)
                q = [F(min(range(5), key=lambda j: (col[j], abs(2 - j), j)), 4) for col in risk.T]
            counts, latest = mask.sum(1), (mask * at[None, :]).max(axis=1)
            for i, d in enumerate(v.test):
                r = cases[d, h]
                value = int(x[i + 365]) + q[i] * int(gap[i + 365])
                ok(
                    int(r[method + "_count"]) == counts[i]
                    and stamp(latest[i]) == r[method + "_last"]
                    and F(r[method + "_w"]) == q[i]
                    and value == F(r[method]),
                    (d, h, method),
                )
                extra[d, h, method] = value * UNIT
        for i, t in enumerate(v.test):
            groups[t, h] = str(agree[i + 365])
        for pair in MORE:
            key = f"{h}_{pair}"
            a, b = pair.split("-")

            def loss(t, z):
                amount = extra[t, h, z] if (t, h, z) in extra else v.predictions[t, h][z]
                return abs(amount - v.y[t] * UNIT)

            change = [round(loss(t, a) - loss(t, b)) for t in v.test]
            ok(change == [int(replay[t][key]) for t in v.test], key)
            data[key] = np.array(change)
    for name, column in data.items():
        ok(column.tolist() == [int(replay[t][name]) for t in v.test], "Resampled losses")

    def keep(r):
        return [i for i, t in enumerate(v.test) if r["period"] in ("all", t[:4])]

    for r in read(out / "control_differences.csv"):
        delta = data[r["contrast"]][keep(r)]
        close(delta.mean() / UNIT, r["difference"], 1.01e-10)
        ok(len(delta) == int(r["n"]) and np.count_nonzero(delta) == int(r["changed"]), r)
    for r in read(out / "control_scores.csv"):
        errors = [
            abs(extra[v.test[i], int(r["lead"]), r["model"]] - UNIT * v.y[v.test[i]])
            for i in keep(r)
        ]
        close(float(sum(errors) / (len(errors) * UNIT)), r["mae"])
    for r in read(out / "split.csv"):
        indexes = keep(r)
        h = int(r["lead"])
        selected = [i for i in indexes if groups[v.test[i], h] == r["state"]]
        ok(len(selected) == int(r["n"]), r)
        close(sum(data[f"{h}_D-C"][selected]) / UNIT / len(indexes), r["contribution"])
    return v.resample(data, out, "expanded.csv")


def two_periods(events, report):
    # Search the retained interior first. Upper bound each outside segment
    # separately in each coordinate, then evaluate the surviving suffixes.
    times = list(events)
    values = np.array([r[()][:10] for r in events.values()], dtype=np.int64)
    full = np.vstack((np.zeros(10, dtype=np.int64), values.cumsum(0)))
    suffix = full[-1] - full
    n = len(values)
    best_left = np.maximum.accumulate(full, axis=0)
    best_right = np.maximum.accumulate(suffix[::-1], axis=0)[::-1]
    optimum = n + 1
    visited = 0
    for j in range(1, n - 1):
        for delta in np.flatnonzero(
            (full[j + 1 : n] - full[j] + best_left[j - 1] + best_right[j + 2 :] > 0).all(1)
        ):
            k = j + 1 + int(delta)
            middle = full[k] - full[j]
            left = full[:j] + middle
            for i in np.flatnonzero((left + best_right[k + 1] > 0).all(1)):
                visited += 1
                possible = (suffix[k + 1 :] + left[i] > 0).all(1)
                if possible.any():
                    span = j - int(i) + 1 + int(possible.argmax())
                    optimum = min(optimum, span)
    x = json.loads(report.read_bytes())
    flagged = {t for t in times for low, high in x["intervals"] if low <= t <= high}
    total = values[[d not in flagged for d in times]].sum(0)
    ok(
        optimum == x["days"] == len(flagged) and total.tolist() == x["totals"] and min(total) > 0,
        "Best two intervals",
    )
    ok(sum(len(events[t]) > 1 for t in flagged) == x["files"], "Charged files")
    return dict(days=optimum, candidate_prefixes=visited)


def disturbances(v, proof_path, out):
    cases = json.loads(proof_path.read_bytes())
    reference, names = weather(v, 3542)
    window = two_periods(reference, out / "two_episodes.json")
    fields = {
        r["target"]: {k: int(r[k]) for k in ("dsd", "report", "first", "last") if r[k]}
        for r in read(out / "verifiers.csv")
    }
    bounds = unique(read(out / "thresholds.csv"), lambda r: r["setting"])
    observed = json.loads((out / "shared_witness.json").read_bytes())
    # Direct losses when a report stays visible. At this cap delaying it
    # erases every difference at its decision, under every admissible field.
    vectors = defaultdict(dict)
    for t in v.test:
        for field, value in fields[t].items():
            row = []
            for name in names[:10]:
                h = int(name[-2:])
                model = name[:-2]
                f = v.predictions[t, h]
                row.append(abs(value * UNIT - f[model + "_plus"]) - abs(value * UNIT - f[model]))
            vectors[t][field] = tuple(row)

    def menu(op):
        matrix = {}
        for day, options in reference.items():
            z = []
            for j, name in enumerate(names[:10]):
                h = int(name[-2:])
                t = stamp(sec(day + "T23:00:00Z") + h * 3600)[:10]
                raw = vectors.get(t)
                if raw is None:
                    z.append(0)
                    continue
                ok(raw["dsd"][j] == options[()][j], "Nominal")
                z.append(op(row[j] for row in raw.values()))
            matrix[day] = {s: ((0,) * 10 if s else tuple(z)) for s in options}
            ok(
                not any(options[max(options, key=len)][:10]) and len(options) <= 2,
                "Erased differences",
            )
        return matrix

    for key, cert in cases.items():
        if key.startswith("exceed"):
            shift = int(key.split("_")[1]) * len(v.test) * UNIT // 100
            table = {
                t: {s: tuple(z[:10]) for s, z in states.items()} for t, states in reference.items()
            }
            start = min(table)
            table[start] = {s: tuple(x - shift for x in arr) for s, arr in table[start].items()}
        else:
            shift = 0
            table = menu(min if key == "every_field" else max)
        _, totals, leaves, _ = validate(cert, table, range(10))
        row = bounds[key]
        ok(
            len(cert["witness"]) == int(row["minimum"]) and leaves == int(row["leaves"]),
            "Tightness",
        )
        close((min(totals) + shift) / (len(v.test) * UNIT), row["smallest_witness_gap"])
    delayed = set(cases["relaxed_fields"]["witness"])

    def chosen(t, k):
        return np.array(
            [
                value if v.views[t, int(names[j][-2:])][1] not in delayed else 0
                for j, value in enumerate(vectors[t][k])
            ],
            dtype=np.int64,
        )

    base = sum(chosen(t, "dsd") for t in v.test)
    ok(
        observed["default_sums"] == base.tolist() and len(delayed) == observed["files"],
        "DSD witness",
    )
    hits = []
    for t, rows in fields.items():
        for field, num in rows.items():
            if num != rows["dsd"]:
                alt = base + chosen(t, field) - chosen(t, "dsd")
                if min(alt) > 0:
                    hits.append(
                        dict(
                            target=t,
                            field=field,
                            original=rows["dsd"],
                            alternative=num,
                            sums=alt.tolist(),
                        )
                    )
    ok(hits == observed["single_substitutions"] and len(hits) > 0, "Shared field proof")
    return window
