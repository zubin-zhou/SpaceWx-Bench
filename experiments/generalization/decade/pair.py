"""Exact loss numerators and paired calendar-block resampling. No fitting or routing."""

import csv
from pathlib import Path
from hashlib import sha256
import numpy as np


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def content(path):
    with path.open(encoding="utf8", newline="") as f:
        return list(csv.DictReader(f, strict=True))


def digest(path):
    return sha256(Path(path).read_bytes()).hexdigest()


def csv_rows(file, records):
    require(records, "No results")
    names = list(dict.fromkeys(k for row in records for k in row))
    with file.open("x", encoding="utf8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=names, lineterminator="\n")
        writer.writeheader()
        for item in records:
            cells = {}
            for k, v in item.items():
                if isinstance(v, (float, np.floating)):
                    require(np.isfinite(v), "Nonfinite output in " + k)
                    cells[k] = format(v, ".12g")
                else:
                    cells[k] = v
            writer.writerow(cells)
    print(file.name, len(records))


def bootstrap(days):
    """Draw whole UTC blocks, preserving the number available in each year."""
    key = np.array([d.year * 100 + (d.timetuple().tm_yday - 1) // 28 for d in days])
    codes, idx, inv = np.unique(key, return_inverse=True, return_index=True)
    require(np.all(np.diff(idx) > 0) and np.all(np.diff(inv) >= 0), "Out-of-order days")
    rng = np.random.default_rng(141201)
    parts = []
    for yr in np.unique(codes // 100):
        size = int((codes // 100 == yr).sum())
        parts.append(rng.multinomial(size, np.full(size, 1 / size), size=10000))
    return idx, np.column_stack(parts).astype(float)


def uncertainty(delta, mask, changed, scale, design):
    starts, counts = design
    raw = np.column_stack((np.where(mask, delta, 0).sum(1), mask.sum(1), changed.sum(1)))
    blocks = np.add.reduceat(raw, starts, axis=0)
    active = int(np.count_nonzero(blocks[:, 2]))
    result = dict(blocks=len(starts), active_blocks=active)
    if not np.any(mask):
        return result

    def ratios(total):
        z = total[total[:, 1] > 0]
        return z[:, 0] / (z[:, 1] * scale)

    delete = ratios(blocks.sum(0) - blocks)
    if delete.size:
        result.update(delete_min=delete.min(), delete_max=delete.max())
    if active >= 2:
        samples = ratios(counts @ blocks[:, :2])
        result["nonempty"] = len(samples)
        if len(samples) >= 9500:
            result["low"], result["high"] = np.quantile(samples, [0.025, 0.975])
    return result


# Unit denominators in the input matrices. Kp in thirds, Ap in eighths, probability in percent.
UNIT = {"Kp": 3, "Ap": 8, "R3": 100}
THRESHOLD = {"Kp": 15, "R3": 10}


def losses(task, y, a, b):
    """Exact contributions to a minus b. Missing observations or direct forecasts use -1."""
    require(y.ndim == 2 and y.shape == a.shape == b.shape, "Pair dimensions")
    require(all(np.issubdtype(k.dtype, np.integer) for k in (y, a, b)), "Use integer units")
    valid = (y >= 0) & (a >= 0) & (b >= 0)
    if task == "R3":
        require(
            np.isin(y, [-1, 0, 1]).all() and a.max() <= 100 and b.max() <= 100,
            "Invalid probabilities",
        )
        return valid, (a.astype("int64") - 100 * y) ** 2, (b.astype("int64") - 100 * y) ** 2, 10000
    bound = 27 if task == "Kp" else 3200
    require(max(k.max() for k in (a, b, y)) <= bound, "Invalid physical scale")
    return valid, np.abs(a - y), np.abs(b - y), UNIT[task]


def contrast(task, y, a, b, blocks, route_a=None, route_b=None):
    valid, lhs, rhs, scale = losses(task, y, a, b)
    n = int(valid.sum())
    changed = valid & (a != b)
    delta = lhs - rhs
    r = dict(
        n=n,
        changed=int(changed.sum()),
        better=int((valid & (delta < 0)).sum()),
        worse=int((valid & (delta > 0)).sum()),
        higher=int((valid & (a > b)).sum()),
        lower=int((valid & (a < b)).sum()),
    )
    if route_a is not None:
        require(len(route_a) == len(route_b) == len(y), "Sources")
        r.update(
            switched=int(valid[route_a != route_b].sum()),
            a_default=int(valid[route_a < 0].sum()),
            b_default=int(valid[route_b < 0].sum()),
        )
    if task in THRESHOLD:
        threshold = THRESHOLD[task]
        positive = y >= 15 if task == "Kp" else y == 1
        r.update(positive=int((valid & positive).sum()))
        for prefix, z in (("a", a), ("b", b)):
            hit = z >= threshold
            for key, k in (
                ("tp", hit & positive),
                ("fp", hit & ~positive),
                ("tn", ~hit & ~positive),
                ("fn", ~hit & positive),
            ):
                r[prefix + "_" + key] = int((valid & k).sum())
    numerator = int(delta[valid].sum())
    r.update(numerator=numerator, divisor=scale * n)
    if n:
        r.update(
            a_loss=lhs[valid].mean() / scale,
            b_loss=rhs[valid].mean() / scale,
            delta=numerator / (scale * n),
        )
        if changed.any():
            r["changed_delta"] = delta[changed].mean() / scale
    r.update(uncertainty(delta, valid, changed, scale, blocks))
    return r


def paired_difference(task, alt, reference, blocks):
    """Score a change in the contrast itself on identical rows."""
    va, a, b, s = losses(task, *alt)
    vr, c, d, z = losses(task, *reference)
    require(s == z, "Units")
    valid = va & vr
    x = (a - b) - (c - d)
    n = int(valid.sum())
    impact = (x != 0) & valid
    result = dict(n=n, affected=int(impact.sum()), numerator=int(x[valid].sum()), divisor=n * s)
    if n:
        result.update(
            alternative=(a - b)[valid].mean() / s,
            reference=(c - d)[valid].mean() / s,
            delta=x[valid].mean() / s,
        )
    result.update(uncertainty(x, valid, impact, s, blocks))
    return result
