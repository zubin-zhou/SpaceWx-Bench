"""Post-design sensitivity to the mixture of years. No selection."""

from collections import defaultdict

import numpy as np
from association import gain, grid
from blocks import REPS, band
from forecast import VERSIONS, read_panel
from versions import load_versions
from wxio import ISO, PAIRS, PANELS, put


def stats(rows, width, control=None):
    out = defaultdict(lambda: np.zeros(len(PAIRS) + 1))
    for i, r in enumerate(rows):
        if r["y"] is None:
            continue
        day = ISO(r["day"])
        key = (day.year, (day.timetuple().tm_yday - 1) // width)
        out[key][0] += 2
        for j, ab in enumerate(PAIRS.values(), start=1):
            out[key][j] += gain(r, *ab) - (gain(control[i], *ab) if control else 0)
    return out


def run(z, y, root):
    panels = {p: grid(list(read_panel(z[p + "-base.csv"])), p, y) for p in PANELS}
    versions = load_versions(z, y, "last")
    records = []
    for width in [28, 56, 366]:
        main = {p: stats(v, width) for p, v in panels.items()}
        channels = {k: stats(versions[k], width, versions["original"]) for k in VERSIONS[1:]}
        groups = sorted(set().union(*[set(terms) for terms in main.values()]))
        w = np.random.Generator(np.random.PCG64(95600 + width)).exponential(
            size=(REPS, len(groups))
        )
        for label, values in [("gain", main), ("product", channels)]:
            levels = {k: np.stack([s[g] for g in groups]) for k, s in values.items()}
            for row in band(levels, w, width):
                row.pop("months")
                records.append(dict(family_name=label, days=width, **row))
    put(root / "year_mix.csv", records)
    return records
