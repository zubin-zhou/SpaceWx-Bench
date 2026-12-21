"""Brute-force checks on short paths, aggregate endpoints and invalid inputs."""

import itertools
import unittest

import numpy as np
import coherence as solver


class Coherence(unittest.TestCase):
    def test_short_paths(self):
        rng = np.random.default_rng(567)
        for steps in (1, 2, 3, 4):
            paths = np.array(list(itertools.product(range(28), repeat=steps)))
            raw = solver.AP[paths].sum(1)
            labels = (raw + steps // 2) // steps
            calendars = np.unique(labels)
            cases = rng.choice(calendars, 18, replace=False)
            terms = rng.integers(-1000, 1001, size=(len(cases), steps, 28))
            # Half-up rounding for all path lengths, allowing a shorter toy day.
            half = steps // 2
            low = (cases * steps - half).clip(0)
            high = (cases * steps + steps - 1 - half).clip(max=400 * steps)
            first, last, x, z = solver.extrema(terms, low, high)
            for j, k in enumerate(cases):
                all_valid = paths[labels == k]
                scores = terms[j, np.arange(steps), all_valid].sum(1)
                self.assertEqual(int(first[j]), int(scores.min()))
                self.assertEqual(int(last[j]), int(scores.max()))
                self.assertTrue((x[j] == all_valid).all(1).any())
                self.assertTrue((z[j] == all_valid).all(1).any())

    def test_table_endpoints(self):
        y = [0, 1, 2, 3, 4, 5, 6, 7]
        # The next-lower ap value below 400 is 300.
        best = solver.analyze([(400, y), (0, y), (10, y)])
        self.assertEqual(best[0]["paths"], 1)
        self.assertEqual(best[0]["lo"], 8 * 27 - sum(y))
        self.assertEqual(best[0]["alarm_lo"], 8)
        self.assertEqual(best[1]["paths"], 17)
        self.assertEqual(best[1]["alarm_hi"], 0)
        self.assertEqual(best[2]["paths"], 214690304)
        self.assertEqual(best[2]["alarm_hi"], 1)

    def test_impossible(self):
        for a in (-1, 401, 399, True, 12.1):
            with self.assertRaises(ValueError):
                solver.analyze([(a, [5] * 8)])
        for v in ([3] * 7, [-1] * 8, [28] * 8, [1.2] * 8):
            with self.assertRaises(ValueError):
                solver.analyze([(12, v)])

    def test_invariants(self):
        n = 0
        for a in range(401):
            lo, hi = solver.allowed(a)
            s = solver.counts(8)[lo : hi + 1].sum()
            if s:
                g, p = solver.geometry(a)
                self.assertEqual(g["paths"], s)
                self.assertTrue(p.any())
                n += s
        self.assertEqual(n, 28**8)


if __name__ == "__main__":
    unittest.main()
