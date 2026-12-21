"""Adversarial small populations and mask-isolation checks, standard library."""

from collections import Counter
from itertools import combinations, combinations_with_replacement, product
import json
from pathlib import Path
from random import Random
import sys
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import bound
import budget
import cases
import followup
import example
import proof
import submit


def population(records, start):
    items = []
    for i, row in enumerate(records):
        a, b = zip(*row, strict=True)
        items.append(proof.Record(str(i), (min(a), min(b)), (max(a), max(b))))
    return proof.Panel("fixture", ("A", "B"), (1, 1), start, tuple(items))


def direction(x):
    return (x > 0) - (x < 0)


def possibilities(options, start):
    # Retain correlation between both contributions of the same key.
    out = []
    for assignment in product(*options):
        result = tuple(start[j] + sum(v[j] for v in assignment) for j in (0, 1))
        out.append((assignment, result, tuple(map(direction, result))))
    return out


def all_subsets(items):
    for n in range(len(items) + 1):
        yield from combinations(items, n)


def brute(all_values, known):
    certificate = [None, None, None]
    for sub in all_subsets(range(len(known))):
        matches = [s for values, _, s in all_values if all(values[i] == known[i] for i in sub)]
        for i in (0, 1):
            if certificate[i] is None and len({m[i] for m in matches}) == 1:
                certificate[i] = len(sub)
        if len(set(matches)) == 1:
            certificate[2] = len(sub)
            return certificate
    raise RuntimeError("Expected proof at full population")


def fail(*a, **kw):
    raise AssertionError("Read outside masked view")


class Inspection(unittest.TestCase):
    def test_exact_population(self):
        states = [
            ((0, 0),),
            ((0, 2),),
            ((0, 0), (2, 0)),
            ((0, -3), (0, 1)),
            ((-2, -2), (1, 1)),
            ((-1, 2), (1, -1), (0, 0)),
        ]
        tested = 0
        for n in range(4):
            for options in combinations_with_replacement(states, n):
                for start in [(0, 0), (1, -1), (-1, 1), (2, 3), (-2, -3)]:
                    pop = population(options, start)
                    lo = {r.key: r.low for r in pop.records}
                    hi = {r.key: r.high for r in pop.records}
                    universe = possibilities(options, start)
                    for assignment, total, _ in universe:
                        ans = {str(i): v for i, v in enumerate(assignment)}
                        expected = brute(universe, assignment)
                        full, proofs = proof.certificates(pop, ans)
                        self.assertEqual(total, tuple(full))
                        self.assertEqual(expected, [len(r["keys"]) for r in proofs])
                        items, needs = bound.requirements(start, lo, hi, ans)
                        bound.rule_out(items, needs, expected, Counter())
                        seq = proof.priority(pop, "normalized")
                        queried = []

                        def look(k):
                            queried.append(k)
                            return ans[k]

                        result = proof.first_proof(pop, seq, look)
                        self.assertEqual(queried, seq[: result["joint"]])
                        self.assertGreaterEqual(result["joint"], expected[2])
                        tested += 1
        self.assertGreater(tested, 2000)

    def test_potential_gains(self):
        # In a clock panel each response is zero or the signed vector.
        vec = [(-3, -2), (0, 0), (1, -3), (-1, 3), (2, 2), (0, -2), (2, 0)]
        for effects in combinations_with_replacement(vec, 3):
            options = [((0, 0), d) for d in effects]
            for start in [(1, -1), (0, 0), (-2, -1)]:
                p = population(options, start)
                pub = p.public()
                pub["name"] = "time_total/fixture"
                spec = budget.characterize(pub)
                self.assertLessEqual(spec["marginal"], spec["shared"])
                self.assertLessEqual(spec["shared"], spec["joint"])
                for assignment in product(*options):
                    ans = {str(i): a for i, a in enumerate(assignment)}
                    truth, cert = proof.certificates(p, ans)
                    s = "".join(proof.signs(truth + truth))
                    self.assertLessEqual(spec["by_direction"][s]["joint"], len(cert[2]["keys"]))
                    reads = []

                    def lookup(k):
                        reads.append(k)
                        return ans[k]

                    queries, before, box = followup.policy(p, lookup)
                    self.assertEqual(queries, reads)
                    self.assertEqual(proof.signs(box), proof.signs(truth + truth))
                    if queries:
                        self.assertIn("?", proof.signs(before))

    def test_discrete_lower_bound(self):
        gen = Random(5913)
        count = Counter()
        for _ in range(400):
            n = gen.randrange(1, 11)
            items = [(gen.randrange(13), gen.randrange(19), str(j)) for j in range(n)]
            k = gen.randrange(n + 1)
            totals = [(sum(r[0] for r in s), sum(r[1] for r in s)) for s in combinations(items, k)]
            x, y = gen.choice(totals)
            for d, e in ((0, 0), (1, 1), (-2, 2), (2, -2)):
                a, b = x + d, y + e
                expected = any(u >= a and v >= b for u, v in totals)
                self.assertEqual(expected, bound.decide(items, k, a, b, count))
        self.assertGreater(count["integer"], 0)

    def test_adversaries(self):
        p = population([((0, 0), (1, -1)), ((-1, 2), (4, 7)), ((0, 0),)], (0, 0))
        valid = {"view": cases.digest(p.public()), "order": ["1", "0"]}
        self.assertEqual(submit.validate(p, valid), valid["order"])
        for illegal in [
            ["0", "0"],
            ["0"],
            ["0", "1", "2"],
            ["1", "x"],
            "01",
            [False, "1"],
            {"0": 1, "1": 1},
        ]:
            with self.assertRaises(ValueError):
                submit.validate(p, dict(valid, order=illegal))
        for invalid in [dict(valid, view="a"), dict(valid, note="extra"), None, []]:
            with self.assertRaises(ValueError):
                submit.validate(p, invalid)
        with self.assertRaises(ValueError):
            json.loads('{"a":1,"a":2}', object_pairs_hook=submit.unique)
        with self.assertRaises(ValueError):
            proof.priority(p, "other")
        with self.assertRaises(ValueError):
            proof.Panel("dup", ("A", "B"), (1, 1), (0, 0), p.records * 2)
        with self.assertRaises(ValueError):
            p.bounds({"unknown": (0, 0)})
        for reply in [(0,), (True, 0), (0, 0, 1), (8, 8), (0.0, 0)]:
            with self.assertRaises(ValueError):
                proof.first_proof(p, valid["order"], lambda k: reply)
        with self.assertRaises(ValueError):
            bound.rule_out([(1, 1, "k")], [1, 1], [1, 1, 2], Counter())

    def test_views(self):
        normal = {}
        for name in cases.names():
            p = cases.view(name)
            normal[name] = cases.digest(p.public())
            self.assertEqual(example.order(p.public()), proof.priority(p, "normalized"))
        # Mutating all recorded seconds must preserve each timing view.
        original = cases.prior.source

        def amended():
            for r in original():
                for field in ("stamp_utc", "issued_utc"):
                    if r[field]:
                        r[field] = r[field][:17] + ("00Z" if r[field][17:19] != "00" else "59Z")
                yield r

        def clear():
            for f in (cases.times, cases.coarse, cases.forecasts, cases.issued, cases.labels):
                f.cache_clear()

        try:
            clear()
            with patch.object(cases.prior, "source", amended), patch.object(cases, "times", fail):
                for name in normal:
                    if name.startswith("time_"):
                        self.assertEqual(cases.digest(cases.view(name).public()), normal[name])
            clear()
            with (
                patch.object(cases.prior, "losses", fail),
                patch.object(cases, "labels", fail),
                patch.object(cases.prior.b, "table", fail),
            ):
                for name in normal:
                    if not name.startswith("time_"):
                        self.assertEqual(cases.digest(cases.view(name).public()), normal[name])
        finally:
            clear()


if __name__ == "__main__":
    unittest.main(verbosity=2)
