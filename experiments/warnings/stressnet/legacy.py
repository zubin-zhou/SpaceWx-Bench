"""Put the previously selected network checkpoints directly into the original paired evaluator."""

from run import *
from spacewx.paired.engine import Panel as Original, combine
from spacewx.paired.models import KP, RADIO, issue
from types import SimpleNamespace

sys.path.insert(0, str(HERE.parent / "neural"))
from predict import pretrained


def attach(k, t, clock):
    names, slots, rows = issue(k, t, clock)
    x = []
    counts = []
    for _, _, h, ids, states, pred in rows:
        for v in states:
            if k == "D6":
                x.append([v["current"], v["forecast"], float(v["prior"] or "nan"), np.nan, h])
            else:
                x.append([v["native"], v["kp_thirds"], h])
        counts.append(len(states))
    x = np.array(x, dtype=float)
    for seed in SEEDS:
        v = pretrained(k, seed=seed)(SimpleNamespace(x=x, mask=np.isfinite(x)))
        check(np.isfinite(v).all(), "Nonfinite")
        start = 0
        for r, n in zip(rows, counts, strict=True):
            p = r[-1]
            terminal = 100.0 if k == "D6" else p["cal"][-1]
            p[str(seed)] = v[start : start + n].tolist() + [terminal]
            start += n
        check(start == len(v), "Option count")
    return Original(k, (names, slots, rows))


def study(out):
    out.mkdir(parents=True)
    scores = []
    for t, clock in [(t, c) for t in ("2025", "2026") for c in ("header", "wmo", "modified")] + [
        ("N24", "triples")
    ]:
        k = "D6" if t == "N24" else "KP"
        d = attach(k, t, clock)
        cap = len(d.names) * 5 // 100
        for ref in RADIO if k == "D6" else KP:
            parts = [d.problem(ref, str(seed))[0] for seed in SEEDS]
            p = combine(parts, [1] * 3)
            lo = bounds(p, [cap])
            hi = bounds(negative(p), [cap])
            den = 3 * d.den
            for lim in (1, 2, "free"):
                low, a = lo[cap, lim]
                neg, b = hi[cap, lim]
                for mask in (a, b):
                    check(len(mask) <= cap and (lim == "free" or runs(mask) <= lim), "Bad outage")
                    for seed, q in zip(SEEDS, parts, strict=True):
                        d.replay(ref, str(seed), mask, q.value(mask))
                scores.append(
                    dict(
                        task=k,
                        period=t,
                        clock=clock,
                        opponent=ref,
                        reports=len(d.names),
                        cap=cap,
                        runs=lim,
                        nominal=p.gain / den,
                        low=low / den,
                        high=-neg / den,
                        status=status(p.gain, low, -neg),
                        low_files="|".join(d.names[i] for i in a),
                        high_files="|".join(d.names[i] for i in b),
                    )
                )
        print(k, t, clock, flush=True)
    write(out / "original.csv", scores)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out", type=Path, required=True)
    study(p.parse_args().out)
