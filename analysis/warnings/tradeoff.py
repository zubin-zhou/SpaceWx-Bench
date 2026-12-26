"""Reconstruct the event and false-hour curves from daily counts and event notices."""
import argparse
import csv
import json
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
MODELS = ("Bulletin", "History")
RANGE = np.arange(25, 256)
MAIN = 127
REFERENCE = ("base", 2)
N_DRAWS = 3000


def rows(p):
    with p.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write(p, data):
    with p.open("x", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, list(data[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(data)


def expand(data, design, axis, value, caps):
    use = [r for r in data if (r["design"], int(r["lag"])) == design]
    keys = sorted({r[axis] for r in use})
    pos = {x: i for i, x in enumerate(keys)}
    index = {int(x): i for i, x in enumerate(caps)}
    result = np.full((2, len(caps), len(keys)), -1, int)
    for r in use:
        at = (MODELS.index(r["model"]), index[int(r["cap"])], pos[r[axis]])
        assert result[at] == -1
        result[at] = int(r[value])
    # Only changes from the preceding cap are stored after the first row.
    for i in range(1, len(caps)):
        result[:, i] = np.where(result[:, i] < 0, result[:, i - 1], result[:, i])
    assert (result >= 0).all() and (np.diff(result, axis=1) >= 0).all()
    return keys, result


def weights(days):
    """Circular 27-day blocks within each year, shared across all comparisons."""
    weights = []
    for year, n in ((2025, 332), (2026, 271)):
        subset = [np.datetime64(d, "D") for d in days if d[:4] == str(year)]
        assert len(subset) == n and (np.diff(subset).astype(int) == 1).all()
        rng = np.random.default_rng(20261219 + year)
        start = rng.integers(n, size=(N_DRAWS, (n + 26) // 27))
        ix = ((start[:, :, None] + np.arange(27)) % n).reshape(N_DRAWS, -1)[:, :n]
        weights.append(np.array([np.bincount(row, minlength=n) for row in ix]))
    return np.hstack(weights).astype(float)


def spans(caps, mask):
    ix = np.flatnonzero(mask)
    if not len(ix):
        return "none"
    parts = np.split(ix, np.flatnonzero(np.diff(ix) != 1) + 1)
    return ", ".join(str(caps[g[0]]) if len(g) == 1 else f"{caps[g[0]]}..{caps[g[-1]]}"
                     for g in parts)


def integer(x):
    return int(x) if float(x).is_integer() else round(float(x), 4)


def compute(records, output):
    nr, fr = [rows(records / (s + ".csv")) for s in ("notices", "daily")]
    designs = sorted({(r["design"], int(r["lag"])) for r in nr},
                     key=lambda x: (("base", "fixed", "adapted").index(x[0]), x[1]))
    assert designs[0] == REFERENCE
    curves, detail, events, bands = [], [], [], []
    for design in designs:
        caps = RANGE if design == REFERENCE else [MAIN]
        dates, F = expand(fr, design, "date", "hours", caps)
        onsets, Z = expand(nr, design, "onset", "notice", caps)
        assert len(onsets) == 104 and len(dates) == 603
        assert np.all((F % 3 == 0) & (F <= 24))
        assert np.isin(Z, [0, *range(12, 49, 3)]).all()
        if design == REFERENCE:
            calendar = (dates, onsets)
            W = weights(dates)
        assert (dates, onsets) == calendar
        day = np.array([dates.index(e[:10]) for e in onsets])
        H = (Z > 0).astype(int)
        delta_h = H[1] - H[0]
        delta_f = F[1] - F[0]
        samples = [delta_h @ W[:, day].T, delta_f @ W.T]
        dh, df = delta_h.sum(1), delta_f.sum(1)
        stats = {}
        for metric, d, boot in zip(["H", "F", "U48"], [dh, df, 48 * dh - df],
                                   [*samples, 48 * samples[0] - samples[1]]):
            lo, hi = np.quantile(boot, [.025, .975], axis=1)
            stats["d" + metric] = d
            stats[metric + "_lo"] = lo
            stats[metric + "_hi"] = hi
            if design == REFERENCE:
                err = np.max(abs(boot - d[:, None]), axis=0)
                radius = np.quantile(err, .95, method="higher")
                bands.append(dict(metric=metric, radius=int(radius), draws=N_DRAWS))
        b = dict(design=design[0], lag=design[1])
        for j, cap in enumerate(caps):
            tag = dict(**b, cap=cap)
            values = {}
            for i, short in enumerate(("B", "H")):
                for year in ("2025", "2026", "all"):
                    keep = np.array([year == "all" or y.startswith(year) for y in dates])
                    notice = Z[i, j, keep[day]]
                    info = dict(H=int((notice > 0).sum()), F=int(F[i, j, keep].sum()),
                                H24=int((notice >= 24).sum()), H48=int((notice >= 48).sum()))
                    detail.append(dict(**tag, year=year, model=MODELS[i], **info))
                    if year == "all":
                        values.update({short + "_" + k: v for k, v in info.items()})
            curves.append(dict(**tag, **values, gained=int((delta_h[j] == 1).sum()),
                               lost=int((delta_h[j] == -1).sum()),
                               **{k: integer(v[j]) for k, v in stats.items()}))
            if cap == MAIN:
                if design == REFERENCE:
                    orig = delta_h[j].copy()
                events.extend(dict(**b, onset=e, bulletin=Z[0, j, k], history=Z[1, j, k],
                                   original=orig[k], current=delta_h[j, k])
                              for k, e in enumerate(onsets))
        if design == REFERENCE:
            for label, mask in [
                ("more events", dh > 0), ("same events count", dh == 0),
                ("fewer events", dh < 0), ("more events at no extra false hours", (dh > 0) & (df <= 0)),
            ]:
                print(label, int(mask.sum()), spans(caps, mask))
    main = next(r for r in curves if r["cap"] == MAIN)
    assert [main[k] for k in ("B_H", "H_H", "B_F", "H_F", "H_lo", "H_hi", "F_lo", "F_hi",
                                "U48_lo", "U48_hi")] == [29, 30, 1077, 894, -7, 10, -360.075, 0, -108, 606]
    assert [(r["B_H"], r["H_H"], r["B_F"], r["H_F"]) for r in curves
            if r["design"] == "base" and r["cap"] in (25, 51, 127, 255)] == [
                (9, 5, 192, 93), (16, 11, 471, 282), (29, 30, 1077, 894), (46, 45, 2295, 1848)]
    for r in curves:
        if r["cap"] == MAIN:
            print("{design:7s} lag={lag}h  H={B_H}/{H_H}  F={B_F}/{H_F}  "
                  "dH={dH:+d} [{H_lo}, {H_hi}]".format(**r))
    print("95th percentile maximum absolute centered departures", bands)
    output.mkdir(parents=True, exist_ok=False)
    for name, table in zip(("comparisons", "windows", "events", "bands"),
                           (curves, detail, events, bands)):
        write(output / (name + ".csv"), table)
    # Embed the computed counts so the report also works on disconnected machines.
    payload = json.dumps(dict(curves=curves, events=events, radius=bands[0]["radius"]),
                         default=int, separators=(",", ":")).replace("<", "\\u003c")
    page = (HERE / "viewer.html").read_text(encoding="utf-8")
    (output / "report.html").write_bytes(page.replace("__RECORDS__", payload).encode("utf-8"))
    print("Open", output / "report.html")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--records", type=Path, help="Explicitly replay a separate annual-update sensitivity dataset")
    ap.add_argument("--out", type=Path, required=True, help="A new output directory")
    args = ap.parse_args()
    if not __debug__:
        ap.error("Use Python without -O")
    if args.records:
        print("Annual-update sensitivity only")
        compute(args.records, args.out)
    else:
        import sys
        sys.path.insert(0, str(HERE.parents[1]))
        from analysis.tools.frozen import tradeoff
        tradeoff(args.out)
