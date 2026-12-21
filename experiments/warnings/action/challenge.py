"""Small exact tests, negative inputs, temporal perturbations and an external adapter."""

import csv
import io
import subprocess
import sys
from datetime import date
from itertools import permutations, product
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from bundle import example, summary
from choose import d2_select, feedback, issued, load_years, prior
from common import ROOT, need, read, write
from fit import reports, sample
from links import couple
from participant import roster, score, submit


def oracle(x):
    n = len(x)
    z = [tuple(1 - i for i in row) for row in product((0, 1), repeat=n)]
    cols = list(zip(*x))
    masks = tuple(product(z, repeat=len(cols)))
    for k in range(n + 1):
        fixed = 10**12
        roster = 10**12
        separate = 10**12
        for plan in masks:
            if any(p.count(0) > k for p in plan):
                continue
            v = sum(a * f for c, mask in zip(cols, plan) for a, f in zip(c, mask))
            separate = min(separate, v)
            if sum(not all(row) for row in zip(*plan)) <= k:
                roster = min(roster, v)
            if len(set(plan)) == 1:
                fixed = min(fixed, v)
        yield fixed, roster, separate


def tests():
    n = 0

    def small(x):
        v = sum(map(sum, x))
        report, seq = summary(v, x)
        need(list(oracle(x)) == list(zip(*seq.values())), "Cartesian enumeration")
        need(report["mixed"] > 0 or report["gap"] == 0, "Aligned control")
        if len(x[0]) == 2:
            t = summary(v, couple(x))[1]["file"]
            a, b = zip(*x)
            p = [summary(v, list(zip(a, y)))[1]["file"] for y in permutations(b)]
            need(t == list(map(min, zip(*p))), "Anonymous coupling")

    for a in product((-1, 0, 1), repeat=6):
        small(list(zip(a[:3], a[3:])))
        small([a[:3], a[3:]])
        n += 2
    for x in [
        [(4,), (-2,), (5,)],
        [(4, -4), (0, 0)],
        [(-1, -3), (1, 5), (8, 7)],
        [(1, 1), (1, -1)],
        [(2, 0), (0, 1)],
        [(0, 0, 0)],
        [(2, 4, 5), (-2, -3, -1)],
    ]:
        small(x)
        n += 1
    req = lambda x: summary(sum(map(sum, x)), x)[1]
    need(
        req([(1, 1), (1, -1)])["file"][-1] == 0 and req([(1, 1), (1, -1)])["per_lead"][-1] == -1,
        "Unequal caps",
    )
    need(len(set(tuple(a) for a in req([(3, 2), (1, 1), (-1, -4)]).values())) == 1, "Aligned ranks")
    return n


def must_fail(fn, msg):
    try:
        fn()
    except (ValueError, csv.Error):
        return
    raise ValueError("Accepted an invalid " + msg)


def malformed():
    prefix = "file,exposed,near,far\n"
    ref = prefix + "d,1,2,-4\n"
    extra = [
        prefix,
        prefix + "q,1,,\n",
        ref + "d,0,1,0\n",
        prefix + "a,2,4,0\n",
        prefix + "a,1,3\n",
        prefix + "b,1,1,3,4\n",
        "file,exposed,x,x\np,1,1,2\n",
        prefix + "=x,1,0,1\n",
    ]
    extra += [
        prefix + "a,1,0," + s + "\n"
        for s in ["NaN", "-inf", "0.00000000001", " 2", "1e9", "-", "1/3", "0x20", "3."]
    ]
    for text in extra:
        must_fail(lambda: example(io.StringIO(text)), "ledger")
    for k in (-1, 2, 0.5, True):
        must_fail(lambda: example(io.StringIO(ref), k), "budget")
    result = example(io.StringIO(prefix + "a,0,2,\nb,1,-1,1\n"), 1)
    need(
        result["scheduled"] == 3 and result["files"] == 1 and result["file_erase"] is None,
        "Structural key",
    )
    return len(extra) + 4


def temporal(data, folder):
    import numpy as np

    ax, n, a = load_years(data)
    base = list(d2_select((ax, n, a)))
    trials = 0
    for y in (1981, 1997, 2010, 2025, 2026):
        q = 1975
        costs = a.copy()
        # The validation window must not touch the buffer or later years.
        costs[y - 1 - q :] = np.linspace(1, 10000, costs.shape[2] * costs.shape[3]).reshape(
            1, 1, *costs.shape[2:4], 1
        )
        counts = n.copy()
        counts[y - 1 - q :] = 3
        want = [r for r in base if r["year"] == y]
        got = [r for r in d2_select((ax, counts, costs)) if r["year"] == y]
        need(want == got, "D2 poison")
        trials += len(got)
    # Mutate out-of-clock observations and forecast fields including a
    # same-day late report, an older late copy and future reports.
    count = 0
    for k, groups in issued(folder).items():
        raw = reports(data, k)
        for i, (day, group) in enumerate(groups.items()):
            if i % 29 and not any(r["pair"] == "0" for r in group.values()):
                continue
            cut = day + "T23:00:00Z"
            poison = {
                d: (v if v[0] <= cut else (v[0], 999999, [999999] * 3, "future"))
                for d, v in raw.items()
            }
            for h, r in group.items():
                t = date.fromisoformat(r["target"])
                need(sample(raw, t, h) == sample(poison, t, h), "Future predictor used")
                count += 1
        for sense in ("DSD", "RSGA"):
            truth = feedback(data, k, sense)
            for y in sorted(set(r["target"][:4] for g in groups.values() for r in g.values())):
                cut = f"{int(y) - 1}-12-05T00:00:00Z"
                cleaned = {d: v for d, v in truth.items() if v[1] < cut}
                subset = {d: g for d, g in groups.items() if d < cut[:10]}
                need(prior(groups, truth, cut) == prior(subset, cleaned, cut), "Future feedback")
                count += 1
    return trials, count


def entry(data, out):
    out.mkdir(parents=True, exist_ok=False)
    inputs = out / "issued.csv"
    write(inputs, roster(data))
    reports = {}
    for mode in ("capped", "reference", "midpoint"):
        path = out / (mode + ".csv")
        subprocess.run(
            [
                sys.executable,
                "-IBS",
                str(ROOT / "my_rule.py"),
                str(inputs),
                str(path),
                "--method",
                mode,
            ],
            check=True,
        )
        result = score(data, path, out / mode, 10)
        reports[mode] = result
        if mode == "reference":
            need(
                result["nominal"] == 0
                and result["file_erase"] == 0
                and result["file_reverse"] is None,
                "tie",
            )
        if mode == "midpoint":
            need(result["file_erase"] == 74 and result["per_lead_erase"] == 65, "fixed midpoint")
    actual = list(read(out / "capped.csv"))
    j = next(i for i, r in enumerate(actual) if not r["document"])
    attacks = [
        actual + [actual[0]],
        actual[:-1],
        actual[:j] + [dict(actual[j], estimate="2.75")] + actual[j + 1 :],
    ]
    attacks += [
        [dict(actual[0], **{k: v})] + actual[1:]
        for k, v in [
            ("estimate", "NaN"),
            ("estimate", "-25"),
            ("estimate", "2e2"),
            ("estimate", "12.00000000001"),
            ("document", "abc"),
            ("target_utc", "2023-01-01"),
            ("lead", "100"),
            ("eligible_utc", "2099"),
            ("decision_utc", "2099"),
            ("forecast", "999"),
            ("observation", "8888"),
            ("backup", "3333"),
        ]
    ]
    for lines in attacks:
        # Simulate invalid inputs in memory. Never create contaminated panels.
        text = io.StringIO()
        writer = csv.DictWriter(text, fieldnames=tuple(lines[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(lines)

        class Artifact:
            def open(self, **kwargs):
                return io.StringIO(text.getvalue())

        must_fail(lambda: submit(data, Artifact()), "participant")
    return dict(
        methods=len(reports),
        invalid_submissions=len(attacks),
        capped=reports["capped"]["file_erase"],
        reference=reports["reference"]["file_erase"],
        midpoint=reports["midpoint"]["file_erase"],
    )


def run(data, forecasts, out):
    d2, d6 = temporal(data, forecasts)
    return dict(
        exact_toys=tests(),
        invalid_curves=malformed(),
        poison_d2=d2,
        poison_d6=d6,
        adapter=entry(data, out),
    )
