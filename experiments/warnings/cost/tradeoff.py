"""Conditional on fixed forecasts, compute exact break-even weights, with witnesses."""

from fractions import Fraction
from robust import need, write, DESIGNS
from response import indices, curve, contrast, total, Problem


def scale(p, k):
    return Problem(p.reports, p.gain * k, {t: v * k for t, v in p.terms.items()})


def threshold(cal, benefit, cost):
    """Find the first x >= 0 where min_S benefit(S)-x*cost(S) <= 0."""
    gap, ids = cal.optimum(benefit)
    if gap <= 0:
        return "no strict lead", Fraction(0), ids
    limit, ids = cal.optimum(cost, True)
    if limit <= 0:
        return "unbounded", None, ids
    while True:
        # Each ratio is achieved. A strict improvement must have positive cost.
        x = Fraction(benefit.value(ids), cost.value(ids))
        signed = contrast(scale(benefit, x.denominator), scale(cost, x.numerator))
        v, trial = cal.optimum(signed)
        if v == 0:
            return "tie", x, ids
        need(v < 0 and cost.value(trial) > 0, "ratio step")
        ids = trial


def decision(left, a, right, b):
    need(left.cal.key == right.cal.key and left.names == right.names, "decision cohorts")
    h, g, f = [contrast(left.obj[a][key], right.obj[b][key]) for key in ("all", "strong", "false")]
    for bonus in [None, Fraction(0), Fraction(1, 4), Fraction(1, 2), Fraction(1)]:
        if bonus is None:
            benefit, cost = h, scale(g, -1)
        else:
            den = bonus.denominator
            benefit = scale(total(left.cal, [scale(h, den), scale(g, bonus.numerator)]), 24)
            cost = scale(f, den)
        status, x, ids = threshold(left.cal, benefit, cost)
        r, s = left.replay(tuple(ids))[a], right.replay(tuple(ids))[b]
        delta = [r[k] - s[k] for k in ["all", "strong", "false"]]
        need(delta == [p.value(ids) for p in (h, g, f)], "joint cost")
        if status == "tie":
            need(benefit.value(ids) == x * cost.value(ids), "tie check")
        yield dict(
            panel=left.st.d.name,
            other_panel=right.st.d.name,
            first=a,
            second=b,
            variable="strong_bonus" if bonus is None else "cost_per_24h",
            fixed_bonus=str(bonus) if bonus is not None else "",
            status=status,
            threshold=str(x) if x is not None else "",
            hits=delta[0],
            strong=delta[1],
            hours=delta[2],
            ids=indices(ids),
        )


def diagnose(ev, data):
    for m in list(DESIGNS)[1:]:
        for t, peak, obj in zip(ev.names, ev.peak, ev.terms):
            p = contrast(obj[m], obj["linear"])
            if p.gain == 0 and not p.terms:
                lo = hi = 0
                ids = other = []
            else:
                lo, ids = ev.cal.optimum(p)
                hi, other = ev.cal.optimum(p, True)
            for v, ii in [(lo, ids), (hi, other)]:
                r = ev.replay(tuple(ii))
                need(int(t in r[m]["leads"]) - int(t in r["linear"]["leads"]) == v, "event replay")
            data["identity"].append(
                dict(
                    panel=ev.st.d.name,
                    event=t,
                    peak_thirds=int(peak),
                    model=m,
                    minimum=lo,
                    maximum=hi,
                    min_ids=indices(ids),
                    max_ids=indices(other),
                )
            )
    for a, b in [("linear", "fallback"), ("residual", "linear")]:
        data["cost"].extend(decision(ev, a, ev, b))


def compare_updates(old, new, out):
    need(old.cal.key == new.cal.key and old.names == new.names, "aligned windows")
    rows = []
    for n in old.st.d.models:
        for key in ["all", "strong", "false"]:
            p = contrast(new.obj[n][key], old.obj[n][key])
            for high in [False, True]:
                for k, (v, ids) in curve(old.cal, p, high).items():
                    a, b = new.replay(ids)[n], old.replay(ids)[n]
                    need(a[key] - b[key] == v, "transfer replay")
                    rows.append(
                        dict(
                            updated_minus_fixed=n,
                            cap=k,
                            objective=key,
                            side="max" if high else "min",
                            value=v,
                            hits=a["all"] - b["all"],
                            strong=a["strong"] - b["strong"],
                            false_h=a["false"] - b["false"],
                            ids=indices(ids),
                        )
                    )
    write(out / "updated.csv", rows)
    write(out / "update_cost.csv", decision(old, "linear", new, "linear"))
