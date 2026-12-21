"""Rebuild the warning results using only released counts."""

import sys, csv
from pathlib import Path
import numpy as np
from quiet import PAIRS, PERIODS, MODELS, table

here = Path(__file__).resolve().parent
sys.path.insert(0, str(here.parent / "checks/mask"))
from paired import draws, interval, fmt, STORM_SEED


def load(f):
    return list(csv.DictReader(f.open(encoding="utf8")))


def main(out):
    out.mkdir(parents=True)
    counts = load(here / "agg/blocks.csv")
    pairs = load(here / "agg/paired.csv")
    legacy = load(here.parent / "checks/mask/results/warnings.csv")
    before = load(here.parent / "episodes/results/storm/alerts.csv")
    rows = []
    comp = []
    samples = []
    for group, years in PERIODS.items():
        key = "1993-96" if years[0] == 1994 else "2022-25"
        for pop in ("all", "quiet24"):
            meta = dict(period=group, pop=pop)

            def keep(r):
                return int(r["year"]) in years and r["pop"] == pop

            by = {}
            for name in MODELS:
                sub = [r for r in counts if keep(r) and r["model"] == name]

                def total(k):
                    return sum(int(r[k]) for r in sub)

                hist = [h for h in range(6, 30) for _ in range(total("h%d" % h))]
                v = {
                    k: total(k)
                    for k in ("origins", "neg", "fp", "events", "possible18", "hits", "hits18")
                }
                assert len(hist) == v["hits"] and sum(x >= 18 for x in hist) == v["hits18"]
                rows.append(
                    dict(
                        **meta,
                        model=name,
                        **v,
                        missed=v["events"] - len(hist),
                        missed18=v["events"] - v["hits18"],
                        median_hit=np.median(hist) if hist else "",
                        fpr=fmt(100 * v["fp"] / v["neg"]),
                    )
                )
                by[name] = v
                if pop == "all" and name != "P":
                    (q,) = [r for r in legacy if r["period"] == key and r["view"] == name]
                    assert [v[k] for k in ("events", "hits18", "neg", "fp")] == [
                        int(q[k]) for k in ("all", "all18", "neg", "fp")
                    ]
            for pair in PAIRS:
                sub = [r for r in pairs if keep(r) and r["pair"] == pair]
                assert [(int(r["year"]), int(r["block"])) for r in sub] == [
                    (y, j) for y in years for j in range(14)
                ]
                z = np.array(
                    [[int(r[k]) for k in ("events", "added", "lost", "both")] for r in sub]
                )
                n, a, l, b = map(int, z.sum(0))
                assert by[pair[0]]["hits18"] == l + b and by[pair[1]]["hits18"] == a + b
                if pop == "all" and pair == "LH":
                    (q,) = [
                        r
                        for r in before
                        if r["period"] == key
                        and r["head"] == "O"
                        and r["base"] == "L"
                        and r["metric"] == "all18"
                    ]
                    assert [a, l] == [int(q[k]) for k in ("added", "lost")]
                comp.append(
                    dict(
                        **meta,
                        comparison=pair,
                        events=n,
                        added=a,
                        lost=l,
                        both=b,
                        neither=n - a - l - b,
                        pp=fmt(100 * (a - l) / n),
                        lo28="",
                        hi28="",
                        lo56="",
                        hi56="",
                    )
                )
                if a + l:
                    res = {}
                    for span in (28, 56):
                        weights = np.column_stack([draws(y, 14, span, STORM_SEED) for y in years])
                        ns, ad, lo, _ = (weights @ z).T
                        res[span] = np.divide(
                            100.0 * (ad - lo), ns, out=np.full(len(ns), np.nan), where=ns > 0
                        )
                    samples.append((len(comp) - 1, res))
    audits = []
    for span in (28, 56):
        limits, audit = interval([s[span] for _, s in samples], "warning18", span)
        audits.append(audit)
        for (i, _), (l, u) in zip(samples, limits):
            comp[i]["lo" + str(span)] = fmt(l)
            comp[i]["hi" + str(span)] = fmt(u)
    for name, data in [("alerts", rows), ("contrasts", comp), ("bands", audits)]:
        table(out / (name + ".csv"), data)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
