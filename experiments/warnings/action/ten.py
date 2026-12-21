"""Cross-check the older 'reverse every lead' result using fixed integer witnesses.
The annual comparisons are by target year, including all edge cases.
"""

import json
from fractions import Fraction

import numpy as np
from bands import resample, simultaneous
from choose import issued
from common import HOURS, money, need, write
from fit import LEVEL, TEN, labels
from impact import plans, records, subsets

UNITS = ("relative", "sfu")


def cases(data, forecasts):
    truth = labels(data)
    for kind, tab in issued(forecasts).items():
        for group, year, panel in subsets(kind, list(records(tab, truth)), tab, truth):
            if group not in ("all", "year"):
                continue
            n = sum(v["N"] for v in panel) // 3
            need(all(sum(h in v["leads"] for v in panel) == n for h in HOURS), "Unbalanced year")
            initial = list(map(sum, zip(*(v["ten"] for v in panel), strict=True)))
            for unit in UNITS:
                scale = initial if unit == "relative" else [n * LEVEL] * len(TEN)
                yield kind, year, panel, unit, n, initial, scale


def dot(a, b):
    return sum(x * y for x, y in zip(a, b, strict=True))


def bound(panel, scale, cert):
    w = cert["weights"]
    ids = cert["files"]
    need(len(w) == len(TEN) and all(type(x) is int and x >= 0 for x in w) and sum(w) > 0, "Pricing")
    need(all(x > 0 for x in scale), "No defined scale")
    files = set(ids)
    need(sorted(files) == ids and files <= {v["key"] for v in panel if v["pair"]}, "File witness")
    keep = [0] * len(TEN)
    one = [0] * len(TEN)
    upper = 0
    for v in panel:
        row = v["ten"]
        upper += max(0, -dot(w, row))
        for j, x in enumerate(row):
            one[j] += max(0, -x)
            if v["key"] not in files:
                keep[j] -= x
    ratio = lambda u: [Fraction(x, s) for x, s in zip(u, scale)]
    sep = ratio(one)
    upper = Fraction(upper, dot(w, scale))
    lo = min(ratio(keep))
    hi = min(upper, min(sep))
    need(0 <= lo <= hi, "Certificate")
    return lo, hi, sep, keep, upper


def prior(data):
    obj = json.loads((data / "sizeproofs.json").read_bytes())
    return {k: obj["radio_3542_all10_" + k] for k in UNITS}


def evaluate(data, forecasts, out):
    lookup = json.loads((data / "duration.json").read_bytes())
    reference = prior(data)
    compact = []
    detail = []
    for kind, y, panel, unit, n, init, scale in cases(data, forecasts):
        good = sum(v > 0 for v in init)
        tag = dict(clock=kind, year=y, scale=unit, dates=n, improved=good)
        if min(scale) <= 0:
            # Current released cases all have positive nominal gains.
            need(False, "Relative value unavailable; preserve nonpositive directions")
        key = kind + "_" + y + "_" + unit
        c = lookup.pop(key)
        if kind == "recent" and y == "all":
            need(c == reference[unit], "Preserve the old witness")
        lo, hi, sep, kept, ceil = bound(panel, scale, c)
        fixed = reference[unit]["weights"]
        price = Fraction(sum(max(0, -dot(fixed, v["ten"])) for v in panel), dot(fixed, scale))

        def dec(x):
            return money(x.numerator, x.denominator, 11)

        compact.append(
            dict(
                **tag,
                separate=dec(min(sep)),
                attained=dec(lo),
                ceiling=dec(hi),
                gap_floor=dec(min(sep) - hi),
                gap_top=dec(min(sep) - lo),
                fixed_ceiling=dec(price),
                fixed_gap=dec(min(sep) - price),
                witnesses=len(c["files"]),
                half=(
                    "unavailable"
                    if good < 10 or unit != "relative"
                    else "shared_feasible"
                    if lo > Fraction(1, 2)
                    else "separate_fail"
                    if min(sep) <= Fraction(1, 2)
                    else "shared_fail"
                    if hi <= Fraction(1, 2)
                    else "unresolved"
                ),
            )
        )
        for j, name in enumerate(TEN):
            detail.append(
                dict(
                    **tag,
                    contrast=name,
                    nominal=money(init[j], n * LEVEL),
                    separate=dec(sep[j]),
                    feasible=money(kept[j], scale[j], 11),
                    price=c["weights"][j],
                    previous_price=fixed[j],
                    previous_margin=dec(sep[j] - price),
                )
            )
    need(not lookup, "Extra certificates")
    write(out / "all-ten.csv", compact)
    write(out / "all-ten-cells.csv", detail)


def linear(data, panels, out):
    # An inferential check on additive quantities only. For a relative
    # margin, the sufficient sign test is A_j * D_w - U_w * D_j > 0,
    # where D is the nominal gain and A,U are separate and priced extrema.
    # Divide each sum by the same number of nominal target dates; scale the
    # price vector to sum to one. This avoids a ratio in bootstrap samples.
    fixed = prior(data)
    for width in (28, 56):
        plan = plans(panels, width)
        rows = []
        for kind, tab in panels.items():
            part = plan[kind]
            a = np.array([v["ten"] for v in tab], np.int64)
            base = np.array([v["N"] for v in tab])
            den = resample(base, part) * (LEVEL / 3)
            full = int(base.sum()) // 3 * LEVEL
            old = resample(a, part) / den[:, None]
            obs = a.sum(0) / full
            need(min(obs) > 0, "Report undefined relative comparison")
            sep = np.maximum(-a, 0)
            singleton = resample(sep, part) / den[:, None]
            one = sep.sum(0) / full
            for unit in UNITS:
                w = fixed[unit]["weights"]
                raw = [dot(w, r["ten"]) for r in tab]
                highs = np.array([max(0, -x) / sum(w) for x in raw], float)
                price = resample(highs, part) / den
                price0 = sum(max(0, -x) for x in raw) / (full * sum(w))
                means = np.array(w) / sum(w)
                for j, name in enumerate(TEN):
                    if unit == "relative":
                        x = one[j] * (obs @ means) - price0 * obs[j]
                        u = singleton[:, j] * (old @ means) - price * old[:, j]
                    else:
                        x = one[j] - price0
                        u = singleton[:, j] - price
                    rows.append((dict(clock=kind, scale=unit, contrast=name), x, u))
        need(len(rows) == 60, "Fixed weights")
        simultaneous(out, "all-ten-bands-", width, *zip(*rows))
