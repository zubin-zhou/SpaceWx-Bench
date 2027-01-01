"""Matched training under whole-file interruptions, with no test outcomes."""

import sys
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "fair"))
from comparison import BANK, append, panel, need, np, write
from inputs import view, historical_labels, log_odds
from common import save

# Each phase has the same time origin for every lead, row and fallback.
DESIGNS = {"linear": (1, 0), "burst": (8, 2), "isolated": (4, 1), "mild": (40, 2)}
FOLDS = {"fixed": ["valid24", "year25", "year26", "later"], "rolling": ["year25", "later"]}


def weights(tr, period, width):
    """Exact empirical risk averaged over phases. Last column is frozen Base."""
    hours = np.char.rstrip(tr.slots, "Z").astype("datetime64[m]").astype("int64")
    need(np.all((hours - hours[0]) % 720 == 0), "not a half-day grid")
    index = (hours - hours[0]) // 720
    counts = np.zeros((len(tr.ids), 5))
    rows = np.arange(len(tr.ids))
    for phase in range(period):
        gone = np.r_[(index - phase) % period < width, False]
        j = np.argmin(np.column_stack([gone[tr.ids], np.zeros(len(rows), bool)]), axis=1)
        j = np.where(j < (tr.ids >= 0).sum(1), j, 4)
        counts[rows, j] += 1
    need(np.all(counts.sum(1) == period), "one option per row")
    return counts / period


def fit(train, labels, mass, cut):
    covered = train.ids[cut, 0] >= 0
    x = train.x[cut]
    a = x[covered, 0]
    mu, sd = a.mean(0), a.std(0)
    sd[sd < 1e-9] = 1

    def matrix(x):
        return np.column_stack([np.ones(len(x)), (x - mu) / sd])

    i, j = np.nonzero(mass[cut, :4])
    X, y, w = matrix(x[i, j]), labels[i], mass[cut, :4][i, j]
    need((train.ids[cut][i, j] >= 0).all(), "unavailable option")
    b = np.array([log_odds(labels[covered].mean()), 0.0, 0.0])
    penalty = np.diag([0.0, 1.0, 1.0])

    def sigmoid(z):
        return 1 / (1 + np.exp(-np.clip(z, -80, 80)))

    def loss(c):
        z = X @ c
        return w @ (np.logaddexp(0, z) - y * z) + 0.5 * c @ penalty @ c

    for steps in range(100):
        p = sigmoid(X @ b)
        gradient = X.T @ (w * (p - y)) + penalty @ b
        if max(abs(gradient)) < 1e-7:
            break
        step = np.linalg.solve((X.T * (w * p * (1 - p))) @ X + penalty, gradient)
        start = loss(b)
        for k in range(30):
            u = b - step * 2.0 ** (-k)
            if loss(u) <= start + 1e-12:
                b = u
                break
    need(max(abs(gradient)) < 1e-6, "fit failed")
    return lambda t: sigmoid(matrix(t) @ b), steps, len(i)


def forecasts(family, costs, fits):
    tr = view(family, "train")
    y = (historical_labels(tr) >= 15).astype(float)
    inputs = {p: view(family, p) for p in FOLDS[family]}
    result = {p: panel(BANK, family + "-" + p) for p in inputs}
    for p, d in result.items():
        v = inputs[p]
        need(
            np.array_equal(v.files, d.files)
            and np.array_equal(v.ids, d.ids)
            and np.array_equal(v.issue, d.issue),
            "matching query bank",
        )
    for method, (period, width) in DESIGNS.items():
        start = perf_counter()
        mass = weights(tr, period, width)
        arrays = {p: d.p[:, :, 5].copy() for p, d in result.items()}
        for i, h in enumerate((24, 48)):
            cut = slice(i * len(y), (i + 1) * len(y))
            pred, steps, n = fit(tr, y, mass, cut)
            fits.append(
                dict(
                    family=family,
                    model=method,
                    lead=h,
                    train=len(y),
                    phases=period,
                    width=width,
                    parameters=3,
                    distinct_rows=n,
                    backup_mass=round(float(mass[cut, 1:4].sum()), 6),
                    terminal_mass=round(float(mass[cut, 4].sum()), 6),
                )
            )
            for p, v in inputs.items():
                block = slice(i * len(v.target), (i + 1) * len(v.target))
                good = v.ids[block] >= 0
                arrays[p][block, :4][good] = pred(v.x[block][good])
        for p, d in result.items():
            if method == "linear":
                need(np.allclose(arrays[p], d.p[:, :, 0], rtol=0, atol=1e-7), "control refit")
            else:
                append(d, method, arrays[p])
        costs.append(
            dict(
                family=family,
                model=method,
                seconds=round(perf_counter() - start, 6),
                options=sum(int((v.ids >= 0).sum()) for v in inputs.values()),
            )
        )
    return result


def export(folder, family, models):
    """Emit the same ID/probability format as a third-party comparison."""
    from entrant import query_id, schedule

    for name in list(DESIGNS)[1:]:

        def rows():
            for panel_name in schedule(family):
                d = models[panel_name.split("-")[1]]
                m = d.models.index(name)
                for i, j in zip(*np.nonzero(d.ids >= 0)):
                    yield dict(id=query_id(panel_name, d, i, j), p=d.p[i, j, m])

        write(folder / (family + "-" + name + ".csv"), rows())
