"""Recheck the earlier Dst score by visible state. One family per population."""

from alerts import load, here, draws, interval, fmt, STORM_SEED, np, table, sys, Path


def compute(out):
    src = here.parent / "checks/mask"
    original = load(src / "results/primary.csv")
    data = load(src / "data/blocks.csv")
    results = []
    for group, states in [("all", [0, 1, 2]), ("quiet24", [0]), ("last_quiet", [0, 1])]:
        for span in (28, 56):
            meta = []
            values = []
            for start, period in [(1993, "1993-96"), (2022, "2022-25")]:
                years = list(range(start, start + 4))
                w = np.column_stack([draws(y, 14, span, STORM_SEED) for y in years])
                for event in ("entry", "presence", "ahead"):
                    x = np.zeros((56, 5))
                    for r in data:
                        year = int(r["year"])
                        if year in years and r["event"] == event and int(r["state"]) in states:
                            x[(year - start) * 14 + int(r["block"])] += [
                                float(r[k]) for k in ("n", "pos", "S", "M", "L")
                            ]
                    n, pos, s, m, l = (w @ x).T
                    for pair, g in [("SM", s - m), ("ML", m - l)]:
                        values.append(g * 1000 / n)
                        meta.append(
                            dict(
                                period=period,
                                event=event,
                                contrast=pair,
                                pop=group,
                                span=span,
                                n=int(n[0]),
                                positives=int(pos[0]),
                            )
                        )
            lim, _ = interval(values, group, span)
            for r, v, (l, h) in zip(meta, values, lim):
                r.update(delta=fmt(v[0]), lower=fmt(l), upper=fmt(h))
                if group == "all":
                    (q,) = [
                        t
                        for t in original
                        if all(t[k] == r[k] for k in ("period", "event", "contrast"))
                    ]
                    assert [q[k] for k in ("delta", "lo" + str(span), "hi" + str(span))] == [
                        r["delta"],
                        r["lower"],
                        r["upper"],
                    ]
                results.append(r)
    table(out / "subsets.csv", results)


if __name__ == "__main__":
    compute(Path(sys.argv[1]))
