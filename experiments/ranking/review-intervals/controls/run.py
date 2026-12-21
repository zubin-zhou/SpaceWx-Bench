"""Compare three controls with the same observed errors as the joint decision rule."""

import argparse
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import sys
from types import SimpleNamespace

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from verify import rational_inputs, remaining  # noqa: E402

sys.path.insert(0, str(HERE.parent))
from score import direct  # noqa: E402
from cases import check, data, panels, proof, read, sha  # noqa: E402
import choose  # noqa: E402
from decision_intervals import EPS, certified, peak, controls as select  # noqa: E402
from audit_files import save, write, now  # noqa: E402

PLAN = "0f2477dc60e5dfdf8252da6bc46539b0b832b0ae1c7564daf2c6769713f9cf62"
RULES = ("length", "empirical", "width", "unresolved_width", "median_margin", "separate_length")


def partition(endpoints):
    """Independent check. Count guaranteed winners at midpoints between all crossings."""
    left, right = endpoints
    change = right - left
    cuts = (EPS - left[change != 0]) / change[change != 0]
    knots = np.unique(np.r_[0.0, cuts[(cuts > 0) & (cuts < 1)], 1.0])
    mid = (knots[:-1] + knots[1:]) * 0.5
    gaps = left + mid[:, None, None, None] * change
    strict = np.all((gaps > EPS) | np.eye(3, dtype=bool), axis=-1)
    return float(np.diff(knots) @ np.any(strict, axis=-1).sum(axis=1))


def independently_check(x, i, j, lengths, selected, weights, visible):
    """Use endpoint squared errors, not the analytic slope or length formulas."""

    def gap(y, p, w):
        loss = w[:, None, None] * (p - np.asarray(y).reshape((-1, 1, 1))) ** 2
        return loss[:, :, None, :] - loss[:, :, :, None]

    ids = np.r_[0:i, j : len(x.y)]
    base = gap(visible, x.p[ids], weights[ids]).sum(axis=0)
    pair = np.stack([gap(y, x.p[i:j], weights[i:j]) for y in x.limits])
    low = pair.min(axis=0)
    total = base + low.sum(axis=0)
    shapes = total + pair - low
    result = np.array([partition(shapes[:, h]) for h in range(j - i)])
    check(np.max(np.abs(lengths - result)) < 1e-9, "Separate integration changed")
    widths = weights[i:j] * np.ptp(x.p[i:j], axis=2).sum(axis=1)
    choice = int(peak(widths, peak(result), relative=True).argmax())
    check(choice == selected, "Different separate-length choice")


def register(x, days, old, counts):
    a, b, spread = x.inputs()
    check(
        np.array_equal(old[:, 0], x.t)
        and np.array_equal(old[:, 1], np.searchsorted(x.t, x.t + 24 * days) - np.arange(len(x.y))),
        "Different windows",
    )
    _, groups, sizes = np.unique(x.g, return_inverse=True, return_counts=True)
    weights = 1.0 / len(sizes) / sizes[groups]
    gaps = a + b * x.y[:, None, None, None]
    pre = np.zeros((len(x.y) + 1, 2, 3, 3))
    post = np.zeros_like(pre)
    pre[1:] = gaps.cumsum(axis=0)
    post[:-1] = gaps[::-1].cumsum(axis=0)[::-1]
    low = choose.limits_at_hidden(a, b, x.limits)
    plan = np.full((len(x.t), 4), -1, dtype="<i8")
    counts["windows"] += len(x.t)
    for i in np.flatnonzero(old[:, 2] == 0):
        j = i + old[i, 1]
        prior = pre[i] + post[j] + low[i:j].sum(axis=0)
        visible = np.concatenate((x.y[:i], x.y[j:]))
        picks, shares = select(prior, b[i:j], spread[i:j], x.limits, visible)
        plan[i] = picks
        counts["unresolved"] += 1
        if picks[0] == 1:
            counts["only_one"] += 1
            if picks[-1] != old[i, 5]:
                counts["one_policy_different_pick"] += 1
                check(shares.max() - shares[old[i, 5]] < 1.0e-10, "Unexpected one-policy difference")
        if x.phase == "00" or i % 127 == 0:
            m = np.ones(len(x.t), bool)
            m[i:j] = False
            for fill in (np.nan, 1.0e20):
                changed = x.y.copy()
                changed[~m] = fill
                alt = (a[m] + b[m] * changed[m, None, None, None]).sum(axis=0) + low[i:j].sum(axis=0)
                again, _ = select(alt, b[i:j], spread[i:j], x.limits, changed[m])
                check(picks == again, "Changed picks on withheld-label probe")
            counts["mask_probes"] += 1
        if x.phase == "00":
            independently_check(x, i, j, shares, picks[-1], weights, visible)
            counts["checked_midnight"] += 1
    return plan


def measured(a):
    for x in panels(a):
        if x.phase != "pooled":
            for days in (7, 27):
                yield x.measure(), days, x.key(days)


def save_choices(a, old):
    counts = dict(
        windows=0,
        unresolved=0,
        checked_midnight=0,
        mask_probes=0,
        only_one=0,
        one_policy_different_pick=0,
    )
    choices = {key: register(x, d, old[key], counts) for x, d, key in measured(a)}
    check(counts["windows"] == 132914 and counts["checked_midnight"] == 443, "Population changed")
    path = a.out / "controls-local.npz"
    np.savez_compressed(path, **choices)
    seal = sha256()
    for key in sorted(choices):
        seal.update(key.encode("ascii") + b"\0" + choices[key].tobytes("C"))
    save(
        a.out / "choices.json",
        dict(
            plan=PLAN,
            run=a.proof,
            original=sha(a.decisions / "sealed.json"),
            file=sha(path),
            selections=seal.hexdigest(),
            counts=counts,
            finished=now(),
        ),
    )
    print("Sealed", counts["unresolved"], "unresolved windows", flush=True)


def arguments():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("stage", choices=["choose", "score"])
    p.add_argument("--run", type=Path, required=True)
    p.add_argument("--decisions", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--cache", type=Path)
    a = p.parse_args()
    a.cache = a.cache or a.run / "inputs"
    a.panel = a.run / "transfer"
    a.proof = proof(a.run)
    check(sha(HERE / "design.md") == PLAN, "Unexpected follow-up design")
    ref = data(HERE.parent / "reference.json")
    check(
        data(a.decisions / "sealed.json")["decisions"] == ref["decisions"],
        "Different original choices",
    )
    for name, h in ref["tables"].items():
        check(sha(a.decisions / name) == h, "Different original result")
    base = choose.load(SimpleNamespace(out=a.decisions, proof=a.proof))
    return a, base


def verify_medians(x, old, plan):
    """Check decisions after sealing. Reconstruct visible margins in integer arithmetic."""
    from math import lcm

    total, slope, delta, values, lo, hi = rational_inputs(x)
    den = max(float(n).as_integer_ratio()[1] for arr in (x.p, x.y) for n in arr.flat)
    sizes = np.unique(x.g, return_counts=True)[1]
    unit = lcm(*map(int, sizes)) * len(sizes) * den**2
    scale = 2 * (hi - lo)
    widths = x.inputs()[2].sum(axis=1)
    cases = 0
    for i in np.flatnonzero(old[:, 2] == 0):
        j = i + old[i, 1]
        candidates = range(i, j)
        # Cancellation of hidden values in remaining() is exact, before any selection check.
        lower = remaining(total, delta, candidates)
        y = sorted(values[:i] + values[j:])
        center = y[len(y) // 2] + y[(len(y) - 1) // 2]
        scores = []
        for h in candidates:
            gaps = [
                d * scale + max(0, s) * (center - 2 * lo) + max(0, -s) * (2 * hi - center)
                for d, s in zip(lower, slope[h])
            ]
            worst = [min(gaps[k : k + 2]) for k in range(0, 12, 2)]
            scores.append(min(max(worst[:3]), max(worst[3:])))
        cutoff = max(scores) - unit * scale
        tied = np.asarray([s >= cutoff for s in scores])
        pick = int(peak(widths[i:j], tied, relative=True).argmax())
        check(pick == plan[i, 2], "Changed integer median selection")
        cases += 1
    return cases


def outcome(x, old, plan):
    real, low = direct(x)
    total = real.sum(axis=0)
    actual = certified(total)
    check(np.all(actual >= 0), "Tied full ordering")
    diff = low - real
    walk = np.zeros((len(x.t) + 1, 2, 3, 3))
    walk[1:] = np.cumsum(diff, axis=0)
    starts = np.arange(len(x.t))
    prior = total + walk[starts + old[:, 1]] - walk[:-1]
    initial = certified(prior)
    check(np.all((initial < 0) | (initial == actual)), "Wrong initial winner")
    needs = (initial < 0).sum(axis=1)
    check(np.array_equal(needs == 0, old[:, 2].astype(bool)), "Wrong initial flags")
    todo = needs > 0
    check(
        np.array_equal(plan[todo, 0], needs[todo]) and (plan[~todo] == -1).all(), "Changed controls"
    )
    selected = np.column_stack((old[todo, 5:8], plan[todo, 1:]))
    check(((selected >= 0) & (selected < old[todo, 1, None])).all(), "Off-mask choice")
    keys = starts[todo, None] + selected
    after = certified(prior[todo, None] - diff[keys])
    check(((after < 0) | (after == actual)).all(), "Reveal implied a wrong winner")
    success = np.zeros((len(x.y), len(RULES)), dtype=bool)
    success[todo] = (after >= 0).all(axis=2)
    return needs, success


def report(x, days, old, plan, registered):
    needs, success = outcome(x, old, plan)
    for sample, mask in [("all", old[:, 1] > 0), ("disjoint", old[:, 4] == 1)]:
        prior = registered.pop((x.panel, x.phase, x.spec, days, sample))
        for count in (0, 1, 2):
            take = mask & ((needs == count) if count else (needs > 0))
            rates = success[take]
            row = dict(
                panel=x.panel,
                phase=x.phase,
                spec=x.spec,
                days=days,
                sample=sample,
                initially_unresolved_policies=count,
                unresolved=int(take.sum()),
            )
            for j, rule in enumerate(RULES):
                row[rule] = int(rates[:, j].sum())
                if j > 0:
                    row["length_over_" + rule] = int((rates[:, 0] & ~rates[:, j]).sum())
                    row[rule + "_over_length"] = int((~rates[:, 0] & rates[:, j]).sum())
            if count == 0:
                check(
                    all(
                        row[k] == int(prior[k])
                        for k in ("unresolved", "width", "length", "empirical")
                    ),
                    "Prior successes changed",
                )
            yield row


def aggregate(rows):
    groups = defaultdict(list)
    for r in rows:
        phase = r["phase"] if r["phase"] in ("grid", "00") else "others"
        for panel in (r["panel"], "D3") if phase != "grid" else (r["panel"],):
            for days in (r["days"], 0):
                groups[
                    panel, phase, r["spec"], days, r["sample"], r["initially_unresolved_policies"]
                ].append(r)
    return [
        dict(
            panel=p,
            phase=f,
            spec=scope,
            days=d,
            sample=s,
            initially_unresolved_policies=n,
            **{k: sum(r[k] for r in group) for k in list(group[0])[6:]},
        )
        for (p, f, scope, d, s, n), group in sorted(groups.items())
    ]


def evaluate(a, old):
    receipt = a.out / "choices.json"
    reg = data(receipt)
    src = a.out / "controls-local.npz"
    check(
        reg["plan"] == PLAN
        and reg["run"] == a.proof
        and reg["original"] == sha(a.decisions / "sealed.json")
        and reg["file"] == sha(src),
        "Changes since selection",
    )
    registered = {
        (r["panel"], r["phase"], r["spec"], int(r["days"]), r["sample"]): r
        for r in read(a.decisions / "by-phase.csv")
    }
    rows = []
    integer = 0
    with np.load(src, allow_pickle=False) as z:
        check(len(z.files) == 200, "Wrong mask count")
        for x, days, key in measured(a):
            if x.phase == "00":
                integer += verify_medians(x, old[key], z[key])
            rows.extend(report(x, days, old[key], z[key], registered))
    check(integer == 443 and len(rows) == 1200 and not registered, "Incomplete check")
    tables = {"summary.csv": aggregate(rows), "by-phase.csv": rows}
    for k, v in tables.items():
        write(a.out / k, v)
    hashes = {k: sha(a.out / k) for k in tables}
    ref = data(HERE / "reference.json")
    check(
        hashes == ref["tables"] and reg["selections"] == ref["selections"],
        "Changed reference results",
    )
    save(
        a.out / "checks.json",
        dict(
            status="passed",
            finished=now(),
            plan=PLAN,
            seal=sha(receipt),
            selections=reg["selections"],
            counts=reg["counts"],
            original_rows=400,
            integer_medians=integer,
            tables=hashes,
        ),
    )
    print("Verified all 400 prior rows and scored all controls.")


if __name__ == "__main__":
    args, base = arguments()
    if args.stage == "choose":
        args.out.mkdir(parents=True, exist_ok=False)
        save_choices(args, base)
    else:
        evaluate(args, base)
