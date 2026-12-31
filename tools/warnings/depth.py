"""Storm depth comparison. Provider observations stay in a private user cache."""

import csv
import hashlib
from pathlib import Path
from urllib.request import urlopen
import numpy as np
from services import check, save

HERE = Path(__file__).resolve().parent
EPOCH = np.datetime64("2023-01-01T00")
NAMES = ["rolling", "before", "path", "at_low"]


def load_dst(cache, fetch):
    with (HERE / "providers.csv").open() as stream:
        specs = list(csv.DictReader(stream))
    series = []
    for row in specs:
        path = cache / row["file"]
        if not path.is_file():
            if not fetch:
                raise ValueError(
                    f"Missing {path}. Use --fetch-omni or provide the three pinned files."
                )
            print("Fetching", path.name, flush=True)
            with urlopen(row["url"], timeout=45) as response:
                payload = response.read()
            if hashlib.sha256(payload).hexdigest() != row["sha256"]:
                raise ValueError(
                    f"Provider file changed: {path.name}. Use the matching snapshot."
                )
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as stream:
                stream.write(payload)
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["sha256"]:
            raise ValueError(f"Unexpected version of {path.name}. No files were overwritten.")
        series.append(np.loadtxt(path, usecols=40))
    dst = np.concatenate(series)
    check(len(dst), 26304, "hourly records")
    return dst


def rescore(dst, models):
    issue = np.arange(0, len(dst) - 24, 3)
    check(len(issue), 8760, "issues")
    truth = dst[issue[:, None] + np.arange(3, 25, 3)]
    active = np.flatnonzero((np.arange(len(dst)) >= 24) & (dst <= -50))
    episodes = np.split(active, np.flatnonzero(np.diff(active) > 24) + 1)
    check(len(episodes), 83, "episodes")
    rows, years = [], []
    for number, e in enumerate(episodes, 1):
        if dst[e].min() > -100:
            continue
        begin, end = e[0], e[-1]
        year = int(str(EPOCH + np.timedelta64(int(begin), "h"))[:4])
        years.append(year)
        all_i = np.flatnonzero((issue + 24 >= begin) & (issue + 24 <= end))
        low_i = all_i[truth[all_i, -1].argmin()]
        low = truth[low_i, -1]
        last = np.searchsorted(issue, begin) - 1
        if issue[low_i] + 24 > issue[last] + 24 or truth[last].min() != low:
            continue
        before = all_i[issue[all_i] < begin]

        def errors(pred):
            return np.abs(
                np.array(
                    [
                        pred[all_i, -1].min(),
                        pred[before, -1].min(),
                        pred[last].min(),
                        pred[last, truth[last].argmin()],
                    ]
                )
                - low
            )

        gains = errors(models["ridge"]) - errors(models["chronos"])
        rows.append(dict(event=number, year=year, **dict(zip(NAMES, gains))))
    check(len(years), 24, "severe storms")
    check(len(rows), 22, "matched severe storms")
    return np.array([list(x.values()) for x in rows]), years


def bootstrap(records, years):
    rng = np.random.default_rng(3401)

    def indices(y):
        return np.hstack(
            [
                rng.choice(ids, (20000, len(ids)))
                for t in np.unique(y)
                for ids in [np.flatnonzero(y == t)]
            ]
        )

    # Preserve the two earlier 24-storm draws in the registered analysis stream.
    indices(years)
    indices(years)
    sample = indices(records[:, 1])
    score = records[:, 2:]
    low, high = np.quantile(score[sample].mean(1), [0.025, 0.975], axis=0)
    return np.stack((score.mean(0), low, high), axis=-1)


def render(out, rows, pred, observed):
    # Editable vector plot, in nanoteslas. No renderer or font downloads required.
    data = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="1100" height="346" viewBox="0 0 1100 346">',
        '<rect width="1100" height="346" fill="#fff"/>',
        '<g font-family="Arial, sans-serif" fill="#142f42">',
    ]

    def line(x, y, u, v, color="#c6d4dc", width=1):
        data.append(f'<path d="M{x},{y} L{u},{v}" stroke="{color}" stroke-width="{width}"/>')

    def tag(x, y, text, anchor="start", size=15, bold=400):
        data.append(
            f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{bold}" text-anchor="{anchor}">{text}</text>'
        )

    teal, blue = "#087867", "#185d9c"
    tag(24, 32, "A    May 2024 storm", size=21, bold=700)
    tag(460, 32, "B    Reduction in depth MAE relative to ridge", size=21, bold=700)
    line(432, 18, 432, 319)
    tag(24, 60, "24-hour Chronos-2 forecasts  ·  03:00 UTC")
    tag(460, 60, "22 storms  ·  paired 95% intervals  ·  nT")
    for d in (0, -100, -200, -300, -400):
        yy = 102 - d * 0.36
        line(78, yy, 393, yy)
        tag(70, yy + 5, d, "end", 13)
    for i, x in enumerate((147, 319)):
        for value, color, dx in [(pred[i], blue, -9)] + (
            [] if observed is None else [(observed[i], teal, 9)]
        ):
            yy = 102 - value * 0.36
            if dx < 0:
                data.append(
                    f'<rect x="{x + dx - 5}" y="{yy - 5}" width="10" height="10" fill="{color}"/>'
                )
            else:
                data.append(f'<circle cx="{x + dx}" cy="{yy}" r="5" fill="{color}"/>')
            tag(x + dx * 2, yy + 5, f"{value:+.0f}", "end" if dx < 0 else "start", 15, 700)
        tag(x, 279, f"Issued {i + 10} May", "middle", 14)
        tag(x, 299, f"Valid {i + 11} May", "middle", 14)
    tag(
        24,
        330,
        "Squares = forecasts. Circles = observed Dst."
        if observed is not None
        else "Forecasts only. Add --omni for observed Dst.",
        size=14,
    )

    def xx(z):
        return 751 + 3.27 * z

    for j in (0, 20, 40, 60, 80):
        line(xx(j), 80, xx(j), 264, "#637984" if not j else "#e6edf1")
        tag(xx(j), 286, j, "middle", 14)
    labels = [
        "All rolling forecasts",
        "Issued before onset",
        "Last pre-onset path",
        "Same path at the low",
    ]
    for i, (mid, low, high) in enumerate(rows):
        y = 103 + 45 * i
        tag(460, y + 5, labels[i])
        line(xx(low), y, xx(high), y, blue, 3)
        for x in (low, high):
            line(xx(x), y - 6, xx(x), y + 6, blue, 2)
        data.append(f'<circle cx="{xx(mid)}" cy="{y}" r="6" fill="{blue}"/>')
        tag(1073, y + 5, f"{mid:.2f}", "end", 16, 700)
    tag(
        460,
        330,
        "Positive values favor Chronos-2. Error bars resample storms within years.",
        size=14,
    )
    (out / "depth.svg").write_text("\n".join(data + ["</g></svg>"]) + "\n", encoding="utf-8")


def depth(out, cache=None, fetch=False):
    forecasts = dict(np.load(HERE / "forecast.npz", allow_pickle=False))
    check(sorted(forecasts), ["chronos", "ridge"], "forecast models")
    for v in forecasts.values():
        check(v.shape, (8760, 8), "forecast dimensions")
    stored = np.loadtxt(HERE / "gains.csv", skiprows=1, delimiter=",")
    years = np.repeat([2023, 2024, 2025], [5, 12, 7])
    observed = None
    issues = [np.datetime64(f"2024-05-{d}T03") for d in [10, 11]]
    index = np.array([(t - EPOCH) // np.timedelta64(3, "h") for t in issues], dtype=int)
    pred = forecasts["chronos"][index, -1].astype(float)
    check(np.round(pred), [11, -366], "May forecasts")
    if cache is not None:
        dst = load_dst(cache, fetch)
        records, years = rescore(dst, forecasts)
        np.testing.assert_allclose(records, stored, rtol=0, atol=1e-8)
        observed = dst[3 * index + 24]
        errors = np.abs(pred - observed[0])
        check(np.round(errors), [406, 29], "distance to May 11 low")
        print(
            "May storm  distance to the May 11 low (nT):", np.round(errors).astype(int).tolist()
        )
    else:
        records = stored
    result = bootstrap(records, years)
    np.testing.assert_allclose(
        result,
        [
            [50.597566, 26.885486, 76.594430],
            [6.506308, 2.178692, 11.114482],
            [1.572362, -3.201716, 6.291537],
            [1.237862, -4.470968, 7.062392],
        ],
        rtol=0,
        atol=1e-6,
    )
    out.mkdir(parents=True, exist_ok=False)
    if cache is not None:
        save(
            out,
            "rescored",
            [
                dict(event=int(row[0]), year=int(row[1]), **dict(zip(NAMES, row[2:])))
                for row in records
            ],
        )
    save(
        out,
        "may_forecasts",
        [
            dict(
                issued_utc=str(t),
                valid_utc=str(t + np.timedelta64(24, "h")),
                chronos_nT=round(value, 6),
            )
            for t, value in zip(issues, pred)
        ],
    )
    save(
        out,
        "depth",
        [
            dict(
                score=k, storms=len(records), gain=round(m, 6), lo=round(lower, 6), hi=round(h, 6)
            )
            for k, (m, lower, h) in zip(NAMES, result)
        ],
    )
    render(out, result, pred, observed)
    print(
        "Depth      gains (nT)",
        result[:, 0].round(2).tolist(),
        "from local OMNI2" if cache is not None else "from event scores (offline)",
        flush=True,
    )
