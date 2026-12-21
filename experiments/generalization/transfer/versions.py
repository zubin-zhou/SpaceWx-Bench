"""N24 fixed-history substitutions. No candidate may see a score."""

from collections import Counter, defaultdict

from association import gain, grid, loss
from forecast import EVALUATIONS, VERSIONS, read_panel
from wxio import PAIRS, check, put, ratio


def load_versions(z, y, regime):
    data = {}
    for v in VERSIONS:
        key = (
            ("N24-floor40" if regime == "floor40" else "N24-base")
            if v == "original"
            else regime + "-" + v
        )
        data[v] = grid(list(read_panel(z[key + ".csv"])), "N24", y)
    return data


def coverage(base, alt):
    if base["active"]:
        return "common" if alt["active"] else "lost"
    return "added" if alt["active"] else "neither"


def components(base, alt, a, b):
    def g(r):
        return gain(r, a, b)

    left, right = g(base), g(alt)
    delta = right - left
    category = coverage(base, alt)
    return (
        left,
        right,
        delta,
        delta if category == "lost" else 0,
        delta if category == "added" else 0,
        delta if category == "common" else 0,
        abs(alt[b] - base[b]),
        abs(alt[a] - base[a]),
        loss(alt, b) - loss(base, b),
        loss(alt, a) - loss(base, a),
    )


def version_stats(base, alt, indices, rule):
    a, b = PAIRS[rule]
    rows = [components(base[i], alt[i], a, b) for i in indices]
    outputs = [sum(c) for c in zip(*rows, strict=True)]
    left, right, delta, lost, added, value, change, reference, err, referr = outputs
    n = len(rows)
    check(
        delta == right - left == lost + added + value == referr - err, "substitution decomposition"
    )
    div = 2 * n
    return dict(
        uses=n,
        switched=sum(r[6] > 0 for r in rows),
        reference_switched=sum(r[7] > 0 for r in rows),
        gain0_2=left,
        gain1_2=right,
        delta2=delta,
        lost2=lost,
        added2=added,
        values2=value,
        gain0=ratio(left, div),
        gain1=ratio(right, div),
        change_gain=ratio(delta, div),
        lost=ratio(lost, div),
        added=ratio(added, div),
        values=ratio(value, div),
        mean_abs_change=ratio(change, div),
        mean_abs_ref=ratio(reference, div),
        delta_mae=ratio(err, div),
        delta_ref=ratio(referr, div),
    )


def versions(z, root, y):
    result, counts, detail, drops, identity = [], [], [], [], []
    for regime in EVALUATIONS:
        candidate = load_versions(z, y, regime)
        base = candidate["original"]
        days = defaultdict(list)
        for i, row in enumerate(base):
            days[row["day"]].append(i)
        check(len(days) == 1006 and len(base) == 3012, "N24 schedule")
        all_four = [
            i for i in range(len(base)) if all(opts[i]["active"] for opts in candidate.values())
        ]
        for name in VERSIONS[1:]:
            other = candidate[name]
            for a, b in zip(base, other, strict=True):
                check(
                    all(
                        a[key] == b[key]
                        for key in (
                            "day",
                            "target",
                            "step",
                            "prior",
                            "history",
                            "backup",
                            "deadline",
                        )
                    ),
                    "changed history",
                )
            tally = Counter(coverage(a, b) for a, b in zip(base, other, strict=True))
            shared = [i for i in range(len(base)) if base[i]["active"] and other[i]["active"]]

            def different(i, q):
                return base[i][q] != other[i][q]

            counts.append(
                dict(
                    screen=regime,
                    variant=name,
                    **{k: tally[k] for k in ("common", "lost", "added", "neither")},
                    common_files=len({base[i]["day"] for i in shared}),
                    matched4=len(all_four),
                    different_x=sum(different(i, "x") for i in shared),
                    different_f=sum(different(i, "raw") for i in shared),
                    days_x=len({base[i]["day"] for i in shared if different(i, "x")}),
                    days_f=len({base[i]["day"] for i in shared if different(i, "raw")}),
                )
            )
            for scope, indices in [
                ("calendar", range(len(base))),
                ("paired", shared),
                ("all_four", all_four),
            ]:
                for step in (0, 1, 2, 3):
                    idx = [i for i in indices if not step or base[i]["step"] == step]
                    for pair in PAIRS:
                        result.append(
                            dict(
                                screen=regime,
                                variant=name,
                                scope=scope,
                                step=step,
                                pair=pair,
                                **version_stats(base, other, idx, pair),
                            )
                        )
            for d, ix in days.items():
                for pair, ab in PAIRS.items():
                    terms = [components(base[i], other[i], *ab) for i in ix]
                    summed = [sum(row) for row in zip(*terms, strict=True)]
                    if any(v[2] or v[6] or v[7] for v in terms):
                        delta = summed[2]
                        detail.append(
                            dict(
                                screen=regime,
                                variant=name,
                                pair=pair,
                                day=d,
                                uses=len(ix),
                                delta2=delta,
                                lost2=summed[3],
                                added2=summed[4],
                                values2=summed[5],
                                movement2=summed[6],
                                error2=summed[8],
                                reference2=summed[9],
                            )
                        )
            for pair, ab in PAIRS.items():
                delta = [gain(b, *ab) - gain(a, *ab) for a, b in zip(base, other, strict=True)]
                total = sum(delta)
                shifts = {d: sum(delta[i] for i in ix) for d, ix in days.items()}
                bounds = {
                    d: (total - v) / (2 * (len(base) - len(days[d]))) for d, v in shifts.items()
                }
                drops.append(
                    dict(
                        screen=regime,
                        variant=name,
                        pair=pair,
                        total2=total,
                        minimum=f"{min(bounds.values()):.8f}",
                        maximum=f"{max(bounds.values()):.8f}",
                        at_min=min(bounds, key=bounds.get),
                        at_max=max(bounds, key=bounds.get),
                    )
                )
        # One record per complete original file, as well as a check on all observed uses.
        for full in [False, True]:
            info = Counter()
            for d, ix in days.items():
                act = [i for i in ix if base[i]["active"]]
                if not act or full and len(act) != 3:
                    continue
                info["eligible"] += 1
                x, f, both = (candidate[v] for v in VERSIONS[1:])
                active_x = all(x[i]["active"] for i in act)
                active_f = all(f[i]["active"] for i in act)
                active_both = all(both[i]["active"] for i in act)
                eqx = active_x and all(x[i]["x"] == base[i]["x"] for i in act)
                eqf = active_f and all(f[i]["raw"] == base[i]["raw"] for i in act)
                check(active_both == (active_x and active_f), "two channels")
                info["obs"] += active_x
                info["forecasts"] += active_f
                info["both"] += active_both
                info["same"] += eqx and eqf
                info["diff_x"] += active_x and not eqx
                info["diff_f"] += active_f and not eqf
            if regime == "last" and full:
                check(
                    [
                        info[k]
                        for k in (
                            "eligible",
                            "obs",
                            "forecasts",
                            "both",
                            "same",
                            "diff_x",
                            "diff_f",
                        )
                    ]
                    == [981, 862, 958, 860, 849, 9, 2],
                    "prior audit",
                )
            identity.append(dict(screen=regime, complete=int(full), **info))
    for k, rows in [
        ("products", result),
        ("availability", counts),
        ("influence", detail),
        ("leave_day", drops),
        ("identity", identity),
    ]:
        put(root / (k + ".csv"), rows)
    return result
