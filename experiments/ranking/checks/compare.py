"""Compare later actions under a common frozen reference."""

import sys
from fractions import Fraction as F
from pathlib import Path

import audit as a


def compare(out):
    grid = a.ep / "results/grid"
    raw = list(a.rows(grid / "transfer.csv"))
    keys = ("clock", "rate", "segments")

    def key(r):
        return tuple(r[k] for k in keys)

    C = {
        (key(r), r["period"], r["policy"]): r
        for r in a.rows(grid / "curves.csv")
        if r["sample"] == "choice"
    }
    opts = ["direct", "previous", "chain"]
    results = {}
    for r in raw:

        def gain(p, method="shared", year="2026"):
            if p == "base":
                return F(0)
            z = C[key(r), year, p]
            return F(int(z[method + "_num"]), int(z["denominator"]))

        m = r["method"]
        t = F(r["threshold"])
        best = max(opts, key=lambda p: gain(p, m, "2025"))
        action = best if gain(best, m, "2025") > t else "base"
        assert action == r["choice"] and abs(float(gain(action)) - float(r["worst"])) < 1e-8
        rec = results.setdefault(key(r) + (t,), {})
        for label, p in [(m, action)] + [(s, s) for s in opts + ["base"]]:
            rec[label] = (p, gain(p), gain(p) > t)
    assert len(results) == 135
    ans = []
    for method in ["shared", "separate", "additive", "base", *opts]:
        v = [r[method] for r in results.values()]
        ans.append(
            dict(
                method=method,
                clears=sum(x[2] for x in v),
                negative=sum(x[1] < 0 for x in v),
                same_gate_as_shared=sum(r["shared"][2] == r[method][2] for r in results.values()),
                mean=float(sum(x[1] for x in v) / len(v)),
            )
        )
    a.table(out / "transfer.csv", ans)


if __name__ == "__main__":
    compare(Path(sys.argv[1]))
