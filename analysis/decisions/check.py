"""Check event counts and timing with the standard library. Add --intervals for NumPy."""
from pathlib import Path
import argparse
import csv
import math
from collections import Counter
from statistics import mean

ROOT = Path(__file__).resolve().parent


def rows(name, **match):
    with (ROOT / (name + ".csv")).open(encoding="utf-8", newline="") as f:
        return [r for r in csv.DictReader(f) if all(r[k] == v for k, v in match.items())]


def total(rs, k):
    return sum(int(r[k]) for r in rs)


def check():
    notices = {}
    for service, expected in [("bulletin", (29, 1089, 13)), ("history", (38, 1077, 13)),
                              ("probability", (24, 984, 10)), ("both", (30, 936, 11))]:
        events = rows("storms", model=service)
        notices[service] = {r["onset"]: int(r["notice_h"]) for r in events}
        assert len(events) == len(notices[service]) == 104
        for yr, n in [("2025", 64), ("2026", 40)]:
            es = [r for r in events if r["onset"].startswith(yr)]
            ds = [r for r in rows("daily", model=service) if r["date"].startswith(yr)]
            window, = rows("windows", model=service, year=yr)
            assert len(es) == n and 2 * total(ds, "targets") == int(window["calls"])
            assert total(ds, "false_h") == int(window["false_h"])
            assert total(ds, "hits") == int(window["hits"])
            loss = sum(float(r["error_sum"]) for r in ds) / total(ds, "targets")
            assert math.isclose(loss, float(window["brier"]), abs_tol=1e-12)
            assert sum(int(r["notice_h"]) > 0 for r in es) == int(window["hits"])
            assert total(es, "alerts") == int(window["positive_alerts"])
            assert total(es, "bins") == int(window["positive_bins"])
        n = list(notices[service].values())
        hits = sum(x > 0 for x in n)
        false_h = total(rows("daily", model=service), "false_h")
        assert (hits, false_h, n.count(48)) == expected
        timely = total(events, "timely_bins")
        repeats = sum(max(0, int(r["timely_bins"])-1) for r in events)
        assert timely == hits + repeats
        if service in ("bulletin", "history"):
            assert timely == 63
        print(service, "timely intervals", timely, "repeats", repeats, "storms", hits,
              "false hours", false_h, "48 h notice", n.count(48))

    b, h = notices["bulletin"], notices["history"]
    assert set(b) == set(h)
    assert Counter((b[t] > 0, h[t] > 0) for t in b) == {(0, 0): 63, (0, 1): 12, (1, 0): 3, (1, 1): 26}
    assert sum(h[t] == 48 and b[t] < 48 for t in b) == 3
    print("Gained 12, lost 3, shared 26. Net +9. Three full-notice hits changed in each direction.")
    for model in ("persistence", "relax6", "ridge", "LightGBM", "direct", "resid", "offsetQuiet"):
        rs = rows("timing", model=model)
        assert len({r["key"] for r in rs}) == len(rs) == 24
        assert all(int(r["pre"]) > 0 for r in rs)
        vals = [mean(abs(float(r[k])) for r in rs) for k in ("amp", "delay", "fixed", "early")]
        s, = rows("dst", model=model)
        assert abs(vals[0] - float(s["minimum"])) < 1e-9
        print(model, "depth / timing / observed minimum / pre-onset",
              " ".join(f"{x:.2f}" for x in vals))
    for m, pair in [("Q_B", (29, 1089)), ("Q_R", (38, 1077)), ("A_B", (22, 846)), ("A_R", (16, 387))]:
        row, = rows("policies", model=m, policy="equal", cap="5", year="all")
        assert (int(row["hits"]), int(row["false_h"])) == pair
    print("Matched validation use. See README.md for source-level reproduction.")


def intervals():
    import numpy as np
    samples = 0
    n = 0
    for year in (2025, 2026):
        a, b = [[r for r in rows("daily", model=k) if r["date"].startswith(str(year))]
                for k in ("history", "bulletin")]
        assert [r["date"] for r in a] == [r["date"] for r in b]
        diff = np.array([[float(x[k])-float(y[k]) for k in ("hits", "false_h", "error_sum")]
                         for x, y in zip(a, b)])
        n += total(a, "targets")
        rng = np.random.default_rng(20261219 + year)
        size = len(diff)
        starts = rng.integers(size, size=(3000, (size+26)//27))
        ix = ((starts[:, :, None] + np.arange(27)) % size).reshape(3000, -1)[:, :size]
        samples = samples + diff[ix].sum(1)
    hit, false_h, err = samples.T
    blocks = np.quantile([hit, false_h, 48*hit-false_h, err/n], [.025, .975], axis=1).T
    assert n == 4824
    np.testing.assert_allclose(blocks[:3], [[1, 17], [-210, 192], [90, 819]])
    np.testing.assert_allclose(blocks[3], [-0.0000394288090244, 0.001255939335], atol=1e-10)
    print("95% paired intervals for hits, false hours, U48 and Brier", blocks.tolist())
    d, r = [rows("timing", model=m) for m in ("direct", "resid")]
    assert [x["key"] for x in d] == [x["key"] for x in r]
    diff = np.array([float(x["amp"])-float(y["amp"]) for x, y in zip(d, r)])
    rng = np.random.default_rng(571)
    groups = [np.flatnonzero([x["key"].startswith(str(y)) for x in d]) for y in (2023, 2024, 2025)]
    ix = np.hstack([rng.choice(g, (20000, len(g))) for g in groups])
    ci = np.quantile(diff[ix].mean(1), [.025, .975])
    np.testing.assert_allclose(ci, [7.5492302246, 26.1333974603], atol=1e-8)
    print("Depth improvement in nT", diff.mean(), ci)


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O to enable checks.")
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--intervals", action="store_true")
    options = p.parse_args()
    check()
    if options.intervals:
        intervals()
