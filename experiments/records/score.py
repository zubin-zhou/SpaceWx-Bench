"""External historical stress study. Trigger only after sealing candidates and choices."""

import argparse
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path
import numpy as np
from records import (
    HERE,
    START,
    FIRST,
    STOP,
    FULL,
    SPARSE,
    YEARS,
    RATES,
    check,
    credit,
    write,
    sha,
    load,
    manifest,
    rounded,
    source_data,
    parse,
    ISO,
)
import fields
import test_choices
from outages import one_run, additive, direct_damage, iid_interval
from ledger import boards, actual, missing, evidence, outcomes, frame

CHOICE = "730bc79800c98661f24dc511f3b05aca536cecc1723a4554916715126d1ab958"


def identity():
    check(sha((HERE / "choices.json").read_bytes()) == CHOICE, "earlier feedback seal")
    for f, h in load(HERE / "choices.json")["source"].items():
        check(sha((HERE / f).read_bytes()) == h, "decision code " + f)


def grouped(rows):
    groups = defaultdict(list)
    for u in rows:
        groups[u.day].append(u)
    return groups


def calendars(uses):
    keep = grouped(uses)
    for h in ("all", *sorted({u.h for u in uses})):
        for label, cond in [
            ("all", lambda d: True),
            ("weekday", lambda d: d.weekday() < 5),
            ("weekend", lambda d: d.weekday() >= 5),
        ]:
            v = [
                u
                for d, part in keep.items()
                if cond(d)
                for u in part
                if h == "all" or u.h == h
            ]
            if not v:
                continue
            use = [u for u in v if u.y is not None]
            new = [u for u in v if u.fresh and u.earlier]
            yield dict(
                lead=h,
                issuance=label,
                scheduled=len(v),
                days=len({u.day for u in v}),
                batches=len({u.day for u in v if u.fresh}),
                no_batch=sum(not u.fresh for u in v),
                no_prior=sum(not u.earlier for u in v),
                scored=len(use),
                paired=len(new),
                unchanged=sum(u.first == u.old for u in new),
                errors_prior=sum(abs(u.old - u.y) for u in use),
                errors_new=sum(abs(u.first - u.y) for u in use),
                errors_emergency=sum(abs(u.em - u.y) for u in use),
            )


def periods(universe, leads):
    used = [u for u in universe if u.h in leads]
    earlier = [u for u in used if u.day < FIRST]
    full = [u for u in used if u.day >= FIRST]
    yield "main", full
    yield "transition", earlier
    for y in YEARS:
        yield str(y), [u for u in full if u.day.year == y]
    for y in YEARS:
        yield "omit" + str(y), [u for u in full if u.day.year != y]
    yield "alternative", [replace(u, em=u.alternative) for u in full]
    yield (
        "complete",
        [
            u
            for day in grouped(full).values()
            if all(r.y is not None and r.fresh for r in day)
            for u in day
        ],
    )


def completions(uses):
    """Hold observed pairs on the entire evaluation roster. Do not condition on y."""
    retained = set()
    observed = {}
    for u in uses:
        for i, (d, v) in enumerate(u.candidates):
            if i < 2 or d < FIRST:
                retained.add((d, u.target))
            key = (d, u.target)
            check(observed.setdefault(key, v) == v, "one issue-target value")
    hidden = set(observed) - retained
    trials = {}
    for fill in ("older", "seasonal"):
        changes = {}
        out = []
        for u in uses:
            c = []
            older = u.em
            for d, v in reversed(u.candidates):
                if (d, u.target) in retained:
                    older = v
                    c.append((d, v))
                else:
                    k = (d, u.target)
                    val = older if fill == "older" else u.em
                    check(changes.setdefault(k, val) == val, "consistent completion")
                    c.append((d, val))
            row = replace(u, candidates=tuple(reversed(c)))
            check(
                row.candidates[:2] == u.candidates[:2] and row.old == u.old,
                "retained rows",
            )
            out.append(row)
        check(set(changes) == hidden, "coverage")
        trials[fill] = (
            out,
            len(observed),
            len(retained),
            sum(observed[k] != v for k, v in changes.items()),
        )
    return trials


def query_stats(uses, b, ref, damage, d0):
    check(
        ref.ids == b.ids
        and ref.nominal == b.nominal
        and np.array_equal(b.permanent[:, 0], ref.permanent[:, 0])
        and np.array_equal(ref.transient, b.transient),
        "singleton responses",
    )
    delta = b.permanent - ref.permanent
    length = len(damage)
    err = [a - d for a, d in zip(damage, d0, strict=True)]
    pair = delta[:, 1]
    highest = max(map(abs, map(int, pair)))
    chosen = None
    if highest:
        j = int(np.argmax(np.abs(pair)))
        chosen = (b.ids[j - 1], b.ids[j])
        check(
            actual(uses, set(chosen))
            == -b.gain + direct_damage(b.permanent, (j - 1, j)),
            "pair completion",
        )
    a, budget = fields.threshold(b.gain, damage), fields.threshold(ref.gain, d0)
    return dict(
        all_pairs=(length - 1) * (length - 2) // 2,
        diff_pairs=int(np.count_nonzero(pair)),
        largest_pair_delta2=highest,
        example="/".join(map(str, chosen)) if highest else "",
        distinct_queries_coeff=int(np.count_nonzero(delta)),
        first=a,
        actual_first=budget,
        changed_budgets=sum((a < b.gain) != (d < b.gain) for a, d in zip(damage, d0)),
        max_abs_gap=rounded(max(map(abs, err)), 2 * b.count),
        first_max=next(i for i, k in enumerate(err) if abs(k) == max(map(abs, err))),
        differing_costs=sum(k != 0 for k in err),
    )


def entry_info(label, scope, u):
    return dict(panel=label, scope=scope, scheduled=len(u))


def test_field(data, output):
    for label, rows in zip(("fields", "field_grid", "field_curves"), data, strict=True):
        output[label].extend(rows)


def run_case(label, scope, uses, tables, partial, base=None):
    b = boards(uses, (13,))[13]
    n = len(b.ids)
    check(b.count > 0 and b.gain == int(b.transient.sum()), "total")
    if scope == "main":
        test_field(fields.gb(label, uses, b), tables)
    c = b.permanent
    single = additive(c[:, 0])
    if scope != "transition":
        check(
            np.array_equal(c[:, 0], b.transient.sum(1)) and b.instant() == single,
            "same one-file impact",
        )
    alt = scope in ("older", "seasonal")
    variants = {"P": b}
    if not alt:
        variants.update(T=b, shared=boards(uses, (13,), True)[13])
    all_curves = {}
    for contract, snapshot in variants.items():
        header = dict(panel=label, scope=scope, contract=contract)
        coeff = snapshot.permanent
        reference = snapshot.ref
        if contract == "T":
            coeff = b.transient.sum(1)[:, None]
            damage = b.instant()
            order = sorted(range(n), key=lambda i: (-int(coeff[i, 0]), i))

            def witness(k, order=order, coeff=coeff):
                return tuple(sorted(i for i in order[:k] if coeff[i, 0] > 0))
        else:
            answer = snapshot.robust(trace=True)
            damage = answer.damage
            witness = answer.witness
        all_curves[contract] = damage
        block = one_run(coeff)
        first = fields.threshold(b.gain, damage)
        missing_bound = missing(uses, contract)
        tight = missing(uses, contract, partial)
        untouched = missing_bound["radius2"]
        check(all(v >= m for v, m in zip(damage, block)), "contiguous relaxation")
        check(damage[0] == 0 and snapshot.gain == b.gain, "base loss")
        gap = [v - a for a, v in zip(single, damage)]
        costs = sorted(
            set(
                [n * p // 100 for p in RATES]
                + [k for k in (first, (first - 1) if first else None) if k is not None]
            )
        )
        tables["stress"].append(
            dict(
                **header,
                days=len({u.day for u in uses}),
                batches=n,
                scheduled=len(uses),
                scored=b.count,
                prior=rounded(reference, b.count * 2),
                new=rounded(b.nominal, b.count * 2),
                gain=rounded(b.gain, b.count * 2),
                initial2=b.gain,
                first=first,
                share=rounded(first, n) if first is not None else "",
                first_run=fields.threshold(b.gain, block),
                nonzero_singles=int(np.count_nonzero(coeff[:, 0])),
                interaction_pairs=int(np.count_nonzero(coeff[:, 1]))
                if coeff.shape[1] > 1
                else 0,
                pos_pairs=int((coeff[:, 1] > 0).sum()) if coeff.shape[1] > 1 else 0,
                max_order=max(
                    (j + 1 for j in range(coeff.shape[1]) if coeff[:, j].any()),
                    default=0,
                ),
                max_under2=max(gap) if contract == "P" else None,
                min_under2=min(gap) if contract == "P" else None,
            )
        )
        tables["missing"].append(
            dict(
                **header,
                scored=b.count,
                scheduled=len(uses),
                initial2=b.gain,
                **missing_bound,
                partial_min2=tight["min_gain2"],
                partial_max2=tight["max_gain2"],
                first_not_safe=fields.threshold(b.gain - untouched, damage),
                first_sure=fields.threshold(b.gain + untouched, damage),
            )
        )
        for p in RATES:
            k = p * n // 100
            ix, den = iid_interval(coeff, p)
            remaining = b.gain - damage[k]
            tables["grid"].append(
                dict(
                    **header,
                    percent=p,
                    k=k,
                    remaining2=remaining,
                    mean=rounded(remaining, 2 * b.count),
                    block=rounded(b.gain - block[k], 2 * b.count),
                    iid=rounded(b.gain * den - ix, den * 2 * b.count),
                    lower=rounded(remaining - untouched, 2 * len(uses)),
                    upper=rounded(remaining + untouched, 2 * len(uses)),
                )
            )
        for k in costs:
            pos = witness(k)
            lost = {b.ids[j] for j in pos}
            check(
                len(lost) == len(pos) <= k and direct_damage(coeff, pos) == damage[k],
                "backtrack",
            )
            check(
                actual(uses, lost, contract=contract) == damage[k] - b.gain,
                "forecast replay",
            )
            tables["sets"].append(
                dict(
                    **header,
                    k=k,
                    used=len(lost),
                    gain2=b.gain - damage[k],
                    lost="/".join(map(str, sorted(lost))),
                )
            )
        for k in range(n + 1):
            tables["curves"].append(
                dict(**header, k=k, damage2=damage[k], block2=block[k])
            )
        if contract != "T":
            for i, d in enumerate(b.ids):
                tables["coefficients"].append(
                    dict(
                        **header,
                        end=d,
                        **{"r" + str(j + 1): int(v) for j, v in enumerate(coeff[i])},
                    )
                )
    if alt:
        a, original, observed, retained, changed = base
        stats = query_stats(uses, b, a, all_curves["P"], original)
        tables["completions"].append(
            dict(
                panel=label,
                fill=scope,
                reached=observed,
                paired=retained,
                changed_values=changed,
                **stats,
            )
        )
    else:
        dayp = all_curves["P"]
        dayt = all_curves["T"]
        linked = fields.threshold(b.gain, dayt)
        perm = fields.threshold(b.gain, dayp)
        common = fields.threshold(b.gain, all_curves["shared"])
        if scope == "main" or scope in ("transition", *map(str, YEARS)):
            for tile in calendars(uses):
                tables["calendar"].append(dict(panel=label, scope=scope, **tile))
        tables["comparisons"].append(
            dict(
                panel=label,
                scope=scope,
                files=n,
                uses=b.count,
                nominal=rounded(b.gain, 2 * b.count),
                T=linked,
                P=perm,
                shared=common,
                k_different=sum(
                    (a < b.gain) != (z < b.gain) for a, z in zip(dayp, dayt)
                ),
                coarse=sum(
                    (dayp[k] < b.gain) != (dayt[k] < b.gain)
                    for k in [p * n // 100 for p in RATES]
                ),
                earliest=next(
                    (
                        k
                        for k in range(n + 1)
                        if (dayp[k] < b.gain) != (dayt[k] < b.gain)
                    ),
                    None,
                ),
                same_singles=int(np.array_equal(c[:, 0], b.transient.sum(1))),
                distinct_pairs=int(np.count_nonzero(c[:, 1]))
                if scope != "transition"
                else None,
                largest_pair2=int(np.abs(c[:, 1]).max())
                if scope != "transition"
                else None,
            )
        )
    return b, all_curves["P"]


def score(folder, choices, root):
    identity()
    root.mkdir(exist_ok=False, parents=True)
    credit(root)
    rows = evidence(folder)
    y = outcomes()
    write(root / "periods.csv", y)
    test_choices.run(rows, y, choices, root)
    partial = Counter()
    for x in parse(source_data(["INDO.csv"])["INDO.csv"]):
        t = ISO(x["settlementDate"])
        partial[t] = max(partial[t], int(x["demand"]))
    universe = frame(rows, y, START, STOP)
    store = defaultdict(list)
    for solar in fields.solar():
        test_field(solar, store)
    for label, leads in [("GB12", FULL), ("GB3", SPARSE)]:
        for scope, uses in periods(universe, leads):
            b, main = run_case(label, scope, uses, store, partial)
            if scope == "main":
                for kind, (data, reach, retained, changed) in completions(uses).items():
                    run_case(
                        label,
                        kind,
                        data,
                        store,
                        partial,
                        (b, main, reach, retained, changed),
                    )
    for k, list_of_rows in store.items():
        write(root / (k + ".csv"), list_of_rows)
    return manifest(root)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    for k in ["issued", "choices", "out"]:
        p.add_argument(k, type=Path)
    o = p.parse_args()
    print(len(score(o.issued, o.choices, o.out)))
