"""Paired calendar block intervals for arrays of signed daily MAE contrasts."""

from functools import lru_cache
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from panel import np, TIME, YEARMAP, fmt, available, count, CALENDARS, FOCUS, require

SEEDS = {28: 121401, 56: 121402}
DRAWS = 10000


@lru_cache(48)
def experiment(label, width):
    members = CALENDARS[label]
    years = YEARMAP[members]
    offsets = []
    draws = []
    for year in sorted(set(years)):
        n = count(years == year)
        cuts = np.arange(0, n, width)
        offsets.extend(cuts + count(years < year))
        length = len(cuts)
        gen = np.random.default_rng([SEEDS[width], int(year)])
        sampled = gen.integers(length, size=(DRAWS, length))
        bins = np.bincount(
            (sampled + np.arange(DRAWS)[:, None] * length).ravel(), minlength=DRAWS * length
        )
        draws.append(bins.reshape(DRAWS, length))
    weights = np.concatenate(draws, axis=1).astype(float)
    require(np.all(weights.sum(axis=1) == len(offsets)), "Block draws")
    return np.array(offsets), weights


def spread(y, years, days):
    ok = available(y)
    used = count(ok)
    total = float(np.nansum(y))
    remove = []
    for year in sorted(set(years)):
        outside = ok & (years != year)
        if np.any(outside):
            remove.append(float(np.mean(y[outside])))
    when = ""
    revised = None
    if used > 1:
        change = np.abs(y - total / used)
        # Resolve mathematical ties before numerical roundoff can choose a date.
        index = int(np.flatnonzero(change >= np.nanmax(change) - 1e-12)[0])
        when = days[index]
        revised = (total - y[index]) / (used - 1)
    return dict(
        omit_year_min=fmt(min(remove)) if remove else "",
        omit_year_max=fmt(max(remove)) if remove else "",
        drop_date=when,
        drop_estimate=fmt(revised),
    )


def limits(values):
    low = (len(values) - 1) * 0.025
    high = (len(values) - 1) * 0.975
    indices = [int(low), int(np.ceil(low)), int(high), int(np.ceil(high))]
    grid = np.partition(values, indices)

    def interpolate(q):
        return grid[int(q)] + (q - int(q)) * (grid[int(np.ceil(q))] - grid[int(q)])

    return fmt(interpolate(low)), fmt(interpolate(high))


def attach(label, entries, delta):
    region = CALENDARS[label]
    days = TIME[region]
    years = YEARMAP[region]
    sizes = tuple(SEEDS) if label == FOCUS else (28,)
    for start in range(0, len(entries), 96):
        stack = entries[start : start + 96]
        yn = np.column_stack(delta[start : start + len(stack)])
        require(yn.shape == (len(days), len(stack)), "Local period shape")
        for j, item in enumerate(stack):
            item.update(dict(omit_year_min="", omit_year_max="", drop_date="", drop_estimate=""))
            if label == FOCUS:
                item.update(spread(yn[:, j], years, days))
        for width in SEEDS:
            names = [s + str(width) for s in ("blocks", "occupied", "valid", "low", "high")]
            if width not in sizes:
                for item in stack:
                    item.update(dict.fromkeys(names, ""))
                continue
            starts, weights = experiment(label, width)
            counts = np.add.reduceat(available(yn).astype(float), starts, axis=0)
            sums = np.add.reduceat(np.nan_to_num(yn), starts, axis=0)
            numerator = weights @ sums
            denominator = weights @ counts
            for j, item in enumerate(stack):
                pop = counts[:, j] > 0
                nonempty = denominator[:, j] > 0
                lower = upper = ""
                if (
                    count(pop) >= 2
                    and np.ptp(sums[pop, j] / counts[pop, j]) > 1e-12
                    and count(nonempty) > 0
                ):
                    values = numerator[nonempty, j] / denominator[nonempty, j]
                    lower, upper = limits(values)
                out = (len(starts), count(pop), count(nonempty), lower, upper)
                item.update(zip(names, out, strict=True))


class Contrasts:
    def __init__(self, label, obs):
        self.label = label
        self.y = obs
        self.active = CALENDARS[label]
        self.rows = []
        self.data = []
        self.identity = set()

    def record(
        self, study, later, earlier, sample, one, two, valid, delta, loss_a=None, loss_b=None
    ):
        key = (study, later, earlier, sample, one, two)
        require(key not in self.identity, ("Duplicate comparison", key))
        self.identity.add(key)
        scope = self.active & valid
        index = scope & available(self.y) & available(delta)
        numbers = delta[index]
        n = len(numbers)
        item = dict(
            era=self.label,
            study=study,
            lead=later,
            prior=earlier,
            sample=sample,
            first=one,
            second=two,
            eligible=count(scope),
            paired=n,
            mae_first=fmt(np.mean(loss_a[index])) if n and loss_a is not None else "",
            mae_second=fmt(np.mean(loss_b[index])) if n and loss_b is not None else "",
            delta=fmt(np.mean(numbers)) if n else "",
            lower=count(numbers < 0),
            same=count(numbers == 0),
            higher=count(numbers > 0),
        )
        self.data.append(np.where(index[self.active], delta[self.active], np.nan))
        self.rows.append(item)

    def add(self, study, lead, sample, one, two, a, b, sub, prior=""):
        la, lb = np.abs(a - self.y), np.abs(b - self.y)
        self.record(study, lead, prior, sample, one, two, sub, la - lb, la, lb)

    def finish(self):
        attach(self.label, self.rows, self.data)
        return self.rows
