"""Which one missing verification could certify a winner under each policy?

Two fixed policies, two or more entries, squared loss and a finite scalar
interval. An observed outcome is shared across all methods and policies.
The caller supplies one row per physical target, in time order.
"""

import math
import numpy as np

EPS = 1e-9


def require(ok, message):
    if not ok:
        raise ValueError(message)


def contributions(predictions, weights):
    """For nominee i against rival j use loss(j) - loss(i) = a + b*y."""
    left = predictions[:, :, :, None]
    right = predictions[:, :, None, :]
    delta = weights[:, None, None, None] * (right - left)
    return delta * (right + left), -2 * delta


def certified(adverse):
    """Index of the guaranteed winner in each policy, or -1."""
    k = adverse.shape[-1]
    mask = ((adverse > EPS) | np.eye(k, dtype=bool)).all(axis=-1)
    require(not (mask.sum(axis=-1) > 1).any(), "Conflicting guarantees")
    return np.where(mask.any(axis=-1), mask.argmax(axis=-1), -1)


def ranges(adverse, slope, limits):
    """Open thresholds in measurement units, then intersect with the closed box.

    adverse is the worst signed advantage before a reveal, shape (2,k,k)
    or (h,2,k,k). slope[h] is the coefficient of the candidate target.
    Return lower and upper strict cutoffs of shape (h,k,k), indexed by
    target and the two proposed winners. An interval can be empty. Only
    a threshold outside the box includes the corresponding physical endpoint.
    """
    lo, hi = limits
    # Positive coefficients have their adverse value at lo. Moving away
    # from that endpoint must raise the advantage strictly above EPS.
    with np.errstate(over="ignore", divide="ignore", invalid="ignore"):
        move = np.divide(EPS - adverse, slope, out=np.zeros_like(slope), where=slope != 0)
    left = np.max(np.where(slope > 0, lo + move, -np.inf), axis=-1)
    right = np.min(np.where(slope < 0, hi + move, np.inf), axis=-1)
    allowed = np.eye(slope.shape[-1], dtype=bool)
    veto = ((slope == 0) & (adverse <= EPS) & ~allowed).any(axis=-1)
    left[veto] = np.inf
    return (
        np.maximum(left[:, 0, :, None], left[:, 1, None, :]),
        np.minimum(right[:, 0, :, None], right[:, 1, None, :]),
    )


def masses(left, right, limits, visible_sorted):
    """Lebesgue fractions and counts of visible outcomes inside each union."""
    lo, hi = limits
    span = np.maximum(0.0, np.minimum(right, hi) - np.maximum(left, lo))
    length = span.sum(axis=(-1, -2)) / (hi - lo)
    require(np.all(length <= 1 + 1.0e-12), "Disjointness violation")
    counts = np.zeros(len(length), dtype=np.int64)
    use = np.nonzero(span > 0)
    if use[0].size and visible_sorted.size:
        # Open cutoffs. A box endpoint is included when the strict gap
        # passes there. The visible reference sample is inside the box.
        lower = np.searchsorted(visible_sorted, left[use], side="right")
        upper = np.searchsorted(visible_sorted, right[use], side="left")
        np.add.at(counts, use[0], upper - lower)
        require(np.all((counts >= 0) & (counts <= len(visible_sorted))), "Reference count changed")
    return np.minimum(length, 1.0), counts


def peak(x, allowed=None, relative=False):
    best = x.max() if allowed is None else x.max(where=allowed, initial=-np.inf)
    take = (best - x) <= 1.0e-12 * (best if relative else 1.0)
    if allowed is not None:
        take &= allowed
    return take


def pick(length, hits, spread):
    """Break ties by length, combined width and then earliest row."""
    width = spread.sum(axis=1)

    def selected(mask):
        return int(peak(width, mask, True).argmax())

    use = peak(length)
    # For the empirical comparison the denominator is constant in a window.
    alt = peak(length, hits == hits.max())
    return (
        selected(use),
        selected(alt),
        selected(None),
        int(peak(spread[:, 0], relative=True).argmax()),
        int(peak(spread[:, 1], relative=True).argmax()),
    )


def decision(adverse, slopes, limits, visible, spread):
    """The selector never takes a reading from a concealed position."""
    left, right = ranges(adverse, slopes, limits)
    length, hits = masses(left, right, limits, np.sort(visible))
    choices = pick(length, hits, spread)
    return left, right, length, hits, choices


def separate_lengths(adverse, slopes, limits):
    """Integrate guarantees for each policy independently on [0,1]."""
    span = slopes * (limits[1] - limits[0])
    cut = np.divide(EPS - adverse, span, where=span != 0, out=np.zeros_like(span))
    lower = np.max(np.where(span > 0, cut, 0.0), axis=-1)
    upper = np.min(np.where(span < 0, 1 + cut, 1.0), axis=-1)
    excluded = (span == 0) & (adverse <= EPS) & ~np.eye(slopes.shape[-1], dtype=bool)
    measure = np.where(excluded.any(axis=-1), 0.0, np.maximum(upper - lower, 0.0))
    total = measure.sum(axis=-1)
    require(np.all(total <= 1 + 1.0e-12), "Overlapping strict wins")
    return np.minimum(total, 1.0).sum(axis=1)


def controls(adverse, b, spread, limits, visible):
    """No concealed reading is an input to the selector."""
    unresolved = certified(adverse) < 0
    count = int(unresolved.sum())
    require(count > 0 and np.isfinite(visible).all(), "Invalid control inputs")
    width = spread.sum(axis=1)
    missing = spread[:, unresolved].sum(axis=1)

    def resolve(tied):
        return int(peak(width, tied, relative=True).argmax())

    median_pick = None
    if len(visible):
        typical = np.median(visible)
        lo, hi = limits
        with np.errstate(over="raise", invalid="raise"):
            after = adverse + b * np.where(b >= 0, typical - lo, typical - hi)
        idx = np.arange(b.shape[-1])
        after[:, :, idx, idx] = np.inf
        margin = after.min(axis=3).max(axis=2).min(axis=1)
        median_pick = resolve(margin.max() - margin <= EPS)
    lengths = separate_lengths(adverse, b, limits)
    return (
        count,
        resolve(peak(missing, relative=True)),
        median_pick,
        resolve(peak(lengths)),
    ), lengths


def intervals_for(left, right, limits, names):
    lo, hi = limits
    return [
        dict(
            winners=[names[i], names[j]],
            lower=float(max(lo, left[i, j])),
            upper=float(min(hi, right[i, j])),
            include_lower=bool(left[i, j] < lo),
            include_upper=bool(right[i, j] > hi),
        )
        for i, j in zip(*np.nonzero(np.maximum(lo, left) < np.minimum(hi, right)))
    ]


def review(names, forecasts, truth, weights, limits, targets=None):
    """Return the conditional winner sets for all currently unverified targets.

    Give completed predictions of shape n x 2 x k. Use NaN for missing
    labels, one row per distinct physical target. Ties use input order.
    The empirical diagnostic uses unweighted visible readings. It is not
    a forecast probability or a claim of recoverability.
    """
    names = list(names)
    k = len(names)
    require(
        k >= 2
        and all(isinstance(s, str) and s and s.strip() == s for s in names)
        and len(set(names)) == k,
        "Provide distinct named entries",
    )
    p, y, w = [np.asarray(a, dtype=float) for a in (forecasts, truth, weights)]
    require(
        y.ndim == 1 and y.shape == w.shape and p.shape == (len(y), 2, k),
        "Expected targets, weights and n x 2 x k completed predictions",
    )
    keys = list(range(len(y))) if targets is None else list(targets)
    require(
        len(keys) == len(y)
        and all(isinstance(t, (str, int, np.integer)) and str(t).strip() for t in keys)
        and len(set(map(str, keys))) == len(keys),
        "Use one row per unique physical target",
    )
    lo, hi = map(float, limits)
    require(math.isfinite(hi - lo) and lo < hi, "Need a finite interval of positive length")
    wsum = w.sum()
    require(np.isfinite(w).all() and np.all(w >= 0) and 0 < wsum < np.inf, "Invalid weights")
    require(
        np.isfinite(p).all() and not np.isinf(y).any(), "Check predictions and verification flags"
    )
    missing = np.isnan(y)
    known = y[~missing]
    require(np.all((known >= lo) & (known <= hi)), "Visible readings outside assumed range")
    w = w / wsum
    with np.errstate(over="raise", invalid="raise"):
        a, b = contributions(p, w)
        lower = a + b * np.where(
            missing[:, None, None, None], np.where(b > 0, lo, hi), y[:, None, None, None]
        )
    adverse = lower.sum(axis=0)
    require(np.isfinite(adverse).all(), "Unstable scale for squared errors")
    before = certified(adverse)
    both = (before >= 0).all()
    ids = [int(t) if isinstance(t, np.integer) else t for m, t in zip(missing, keys) if m]
    report = dict(
        tolerance_mse=EPS,
        limits=[lo, hi],
        unknown=len(ids),
        guaranteed=[None if i < 0 else names[i] for i in before],
        status="already_certified" if both else "no_unknowns",
        suggested={},
        could_settle={},
        candidates=[],
    )
    if both or not ids:
        return report
    # Summed pairwise absolute coefficients implement the width tie-break
    # for any k. For k=3 this is proportional to weighted forecast range.
    spread = np.abs(b[missing]).sum(axis=(-1, -2))
    left, right, length, hits, chosen = decision(adverse, b[missing], (lo, hi), known, spread)
    if length.max() <= 0:
        report["status"] = "impossible_with_one"
        return report
    report["status"] = "possible_with_one"
    rules = ("length", "empirical", "width", "first_policy_width", "second_policy_width")
    (_, reduced, median, separate), _ = controls(adverse, b[missing], spread, (lo, hi), known)
    picks = dict(zip(rules, chosen))
    picks.update(unresolved_width=reduced, separate_length=separate)
    if median is not None:
        picks["median_margin"] = median
    else:
        # With no visible values there is no empirical reference measure.
        picks.pop("empirical")
    report["suggested"] = {name: ids[i] for name, i in picks.items()}
    report["could_settle"] = {name: bool(length[i] > 0) for name, i in picks.items()}
    for h, t in enumerate(ids):
        if length[h] <= 0:
            continue
        report["candidates"].append(
            dict(
                target=t,
                length_fraction=float(length[h]),
                visible_count=int(hits[h]),
                visible_total=len(known),
                intervals=intervals_for(left[h], right[h], (lo, hi), names),
            )
        )
    return report
