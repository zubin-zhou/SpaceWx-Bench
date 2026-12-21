"""Verify the 60 comparisons to *older* fixed prices in each block scheme."""

import json
from collections import defaultdict
from datetime import date

import numpy as np
from sensitivity import compare, random_counts
from verify_fit import require, rows


def check(data, inputs, out):
    w = json.loads((data / "sizeproofs.json").read_bytes())
    count = 0
    names = "H21 H45 H69 P21 P45 G21 G45 G69 Q21 Q45".split()
    for width in (28, 56):
        results = []
        for kind in ("recent", "printed", "earlier"):
            days = defaultdict(lambda: np.zeros(11, np.float64))
            for r in inputs[kind]:
                target = days[r["decision"]]
                target[-1] += 1 / 3
                for j, t in enumerate(names):
                    if r["lead"] == t[1:]:
                        target[j] = (r["loss"][t[0]] - r["loss"][t[0] + "_plus"]) / 1.0e10
            groups = defaultdict(list)
            for day, v in sorted(days.items()):
                block = (date.fromisoformat(day) - date(int(day[:4]), 1, 1)).days // width
                groups[day[:4], block].append(v)
            m = len(groups)
            resample = random_counts(m, 72100 + width + 100 * int(kind == "earlier"))
            wgt = np.vstack((np.ones(m), resample))
            for scale in ("relative", "sfu"):
                prices = np.array(w["radio_3542_all10_" + scale]["weights"], float)
                prices /= prices.sum()
                sums = []
                for a in groups.values():
                    y = np.array(a)
                    v = y[:, :10]
                    sums.append(
                        np.r_[
                            v.sum(0),
                            np.maximum(-v, 0).sum(0),
                            np.maximum(-(v @ prices), 0).sum(),
                            y[:, -1].sum(),
                        ]
                    )
                totals = wgt @ np.array(sums)
                totals /= totals[:, [-1]]
                maximum = totals[:, 10:20]
                upper = totals[:, 20:21]
                if scale == "relative":
                    gains = totals[:, :10]
                    contrasts = maximum * (gains @ prices)[:, None] - upper * gains
                else:
                    contrasts = maximum - upper
                results.append(contrasts)
        saved = list(rows(out / f"all-ten-bands-{width}.csv"))
        require(len(saved) == 60, "price family")
        draw = np.column_stack(results)
        compare(saved, draw[0], draw[1:])
        count += len(saved)
    return count
