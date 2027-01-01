"""Generate a seventh, bulletin-only forecast on the covered states.

The final fallback remains the same as for the six original services.
No test or validation targets are used to fit the frequency tables.
"""

import argparse
from collections import Counter
from pathlib import Path

from common import HERE, PRIMARY, VALID, need, np
from metrics import panel


def histogram(bank):
    from inputs import historical_labels, view

    out = {}
    for family in VALID:
        tr = view(family, "train")
        y = historical_labels(tr) >= 15
        tables = []
        for h in (0, 1):
            s = slice(len(y) * h, len(y) * (h + 1))
            use = tr.ids[s, 0] >= 0
            values = np.rint(tr.x[s, 0, 1][use] * 3).astype(int)
            positives = y[use]
            rate = int(positives.sum()) / len(values)
            total = Counter(values)
            hits = Counter(values[positives])
            tables.append(np.array([(hits[k] + 10 * rate) / (total[k] + 10) for k in range(28)]))
        for name in [VALID[family]] + [n for n in PRIMARY if n.startswith(family + "-")]:
            d = panel(bank, name)
            source = view(family, name.split("-")[1])
            need(
                np.array_equal(d.ids, source.ids)
                and np.array_equal(d.target[: d.t], source.target),
                "rows",
            )
            i, j = np.nonzero(d.ids >= 0)
            out[name] = np.stack(tables)[i // d.t, np.rint(source.x[i, j, 1] * 3).astype(int)]
    return out


def add(d):
    v = d.p[:, :, -1].copy()
    with np.load(HERE / "data/histogram.npz", allow_pickle=False) as z:
        v[:, :4][d.ids >= 0] = z[d.name]
    need(np.all(np.isfinite(v) & (v >= 0) & (v <= 1)), "histogram")
    d.p = np.concatenate([d.p, v[:, :, None]], axis=2)
    d.models.append("entry")
    d.m += 1
    return d


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bank", type=Path)
    p.add_argument("out", type=Path)
    a = p.parse_args()
    with a.out.open("xb") as f:
        np.savez_compressed(f, **histogram(a.bank))
