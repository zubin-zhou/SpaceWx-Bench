"""Unit checks for the orbit-mix calculation. Run with python -B check.py."""

from fractions import Fraction as F
from itertools import product
import unittest

import run


class OrbitTests(unittest.TestCase):
    def test_masses(self):
        c, m = run.count_vectors(3)
        self.assertEqual(sorted(m), [1] * 3 + [3] * 6 + [6])
        self.assertEqual(len(set(map(tuple, c))), 10)

    def test_invalid_size(self):
        for n in [0, 1, 12]:
            with self.assertRaises(ValueError):
                run.count_vectors(n)

    def test_tolerance_is_strict(self):
        # A tie at a threshold must remain unsettled, also after rounding.
        c, m = run.count_vectors(2)
        e = run.EXACT_TOL
        b = [[e, e, -e, -e], [e + F(1, 10**30), e + F(1, 10**30), -e * 3, -e * 3]]
        counts, exact = run.enumerate_patterns(b, c, m)
        self.assertGreater(exact, 0)
        self.assertEqual(counts["??"], 1)
        self.assertEqual(counts["BA"], 3)

    def test_same_draw_for_both_policies(self):
        c, m = run.count_vectors(3)
        rows = [[F(x), F(x + 1), F(-x - 1), F(-x)] for x in (2, 0, -4)]
        table, _ = run.enumerate_patterns(rows, c, m)
        expected = dict.fromkeys(run.PATTERNS, 0)
        for ids in product(range(3), repeat=3):
            z = [sum(rows[i][j] for i in ids) / 3 for j in range(4)]
            expected[run.signs(z)] += 1
        self.assertEqual(table, expected)
        self.assertFalse(table["AA"] or table["BB"])

    def test_losing_sign(self):
        self.assertAlmostEqual(run.distance([F(7), F(-1)]), (3 - run.TOL) / 8, places=10)
        self.assertAlmostEqual(
            run.distance([F(8), F(6), F(-1)]), 1 / 3 + (4 / 3 - run.TOL) / 7, places=10
        )
        self.assertIsNone(run.distance([F(1), F(7)]))

    def test_unsettled_and_one_fixed(self):
        v = [[F(-6), F(-5), F(-2), F(4)], [F(-3), F(-2), F(-2), F(0)]]
        self.assertEqual(run.radius(v, "A?"), ["all", "0.000000000", "0.000000000"])

    def test_mse_vs_average_rmse(self):
        # A has the lower mean root error yet the larger mean squared error.
        data = [(0, 6), (10, 6)]
        self.assertLess(sum(a - b for a, b in data), 0)
        rows = [
            run.endpoints(
                {r + "_" + k: str(n) for r in run.RULES for k, n in zip(("a", "b"), v)}, True
            )
            for v in data
        ]
        self.assertEqual(run.signs([sum(c) / 2 for c in zip(*rows)]), "BB")


if __name__ == "__main__":
    unittest.main()
