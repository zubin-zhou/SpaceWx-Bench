"""Unit tests for a possible one-target verification."""

import unittest
import numpy as np
import cases
from decision_intervals import review, ranges, masses, EPS
from verify import restrictions


def example(predictions, outcomes, weights=None):
    v = np.array(predictions, float)
    if v.ndim == 2:
        v = np.repeat(v[:, None, :], 2, axis=1)
    return review(["A", "B"], v, outcomes, weights or [1.0] * len(v), (0.0, 10.0))


class TestDecision(unittest.TestCase):
    def test_controls_no_observations(self):
        r = example([[0.0, 10.0]], [np.nan])
        self.assertNotIn("median_margin", r["suggested"])
        self.assertNotIn("empirical", r["suggested"])
        self.assertTrue(all(r["could_settle"].values()))
        self.assertEqual(r["suggested"]["separate_length"], 0)

    def test_suggested_but_uninformative(self):
        f = [[[400, 400], [400, 800]], [[350, 450], [350, 450]], [[400, 400], [400, 1000]]]
        r = review(["A", "B"], f, [np.nan, np.nan, 200], [1] * 3, [125, 1000])
        for key in ("length", "empirical", "median_margin", "separate_length", "unresolved_width"):
            self.assertEqual(r["suggested"][key], 1)
            self.assertTrue(r["could_settle"][key])
        self.assertFalse(r["could_settle"]["width"])

    def test_median_choice_against_direct_losses(self):
        rng = np.random.default_rng(731)
        checked = 0
        for k in (2, 3, 4, 5):
            for _ in range(80):
                forecasts = rng.uniform(0, 10, (6, 2, k))
                visible = rng.uniform(0, 10, 4)
                r = review(list("ABCDE"[:k]), forecasts, [np.nan, np.nan, *visible], [1] * 6, (0, 10))
                if r["status"] != "possible_with_one":
                    continue
                margins = []
                for h in (0, 1):
                    worst = []
                    for other in (0.0, 10.0):
                        target = np.r_[np.median(visible), other, visible]
                        if h:
                            target = target[[1, 0, 2, 3, 4, 5]]
                        mse = ((forecasts - target[:, None, None]) ** 2).mean(axis=0)
                        g = mse[:, None, :] - mse[:, :, None]
                        g[:, np.arange(k), np.arange(k)] = np.inf
                        worst.append(g)
                    margin = np.min(worst, axis=0).min(axis=2).max(axis=1).min()
                    margins.append(margin)
                if abs(margins[0] - margins[1]) <= EPS:
                    continue
                self.assertEqual(int(np.argmax(margins)), r["suggested"]["median_margin"])
                for key, pick in r["suggested"].items():
                    self.assertEqual(
                        pick in {q["target"] for q in r["candidates"]}, r["could_settle"][key]
                    )
                checked += 1
        self.assertGreater(checked, 50)

    def test_disconnected(self):
        out = example([[0.0, 10.0]], [np.nan])
        self.assertEqual(out["status"], "possible_with_one")
        a, b = out["candidates"][0]["intervals"]
        self.assertTrue(a["include_lower"] and b["include_upper"])
        self.assertTrue(a["upper"] < 5.0 < b["lower"])
        self.assertFalse(a["include_upper"] or b["include_lower"])
        self.assertEqual([a["winners"], b["winners"]], [["A", "A"], ["B", "B"]])

    def test_different_winners(self):
        result = example([[[0.0, 10.0], [10.0, 0.0]]], [np.nan])
        self.assertEqual(result["candidates"][0]["intervals"][0]["winners"], ["A", "B"])

    def test_distinct_cuts(self):
        result = example([[[0.0, 8.0], [2.0, 10.0]]], [np.nan])
        self.assertEqual(len(result["candidates"][0]["intervals"]), 3)

    def test_empty(self):
        r = example([[0.0, 10.0], [0.0, 10.0]], [np.nan, np.nan])
        self.assertEqual(r["status"], "impossible_with_one")
        self.assertFalse(r["suggested"])

    def test_already(self):
        r = example([[0.0, 10.0], [0.0, 10.0]], [1.0, np.nan], [4, 1])
        self.assertEqual(r["guaranteed"], ["A", "A"])
        self.assertEqual(r["status"], "already_certified")

    def test_duplicate_forecasts(self):
        self.assertEqual(example([[1.0, 1.0]], [np.nan])["status"], "impossible_with_one")
        self.assertEqual(example([[1.0, 1.0]], [1.0])["status"], "no_unknowns")

    def test_duplicate_keys(self):
        with self.assertRaises(ValueError):
            review(["A", "B"], np.zeros((2, 2, 2)), [np.nan, np.nan], [1, 1], (0.0, 1.0), [3, 3])

    def test_limits(self):
        for bad in [-1.0, 11.0, np.inf]:
            with self.assertRaises(ValueError):
                example([[1.0, 2.0]], [bad])
        with self.assertRaises(ValueError):
            example([[1.0, 2.0]], [1.0], [0.0])

    def test_strict_at_endpoint(self):
        # MSE gap equals EPS exactly at the low endpoint, so it is excluded.
        bad = np.zeros((2, 2, 2))
        bad[:, 0, 1] = EPS
        bad[:, 1, 0] = -2.0 - EPS
        derivative = np.zeros((1, 2, 2, 2))
        derivative[:, :, 0, 1] = 2.0
        derivative[:, :, 1, 0] = -2.0
        low, high = ranges(bad, derivative, (0.0, 1.0))
        length, count = masses(low, high, (0.0, 1.0), np.array([0.0, 0.5, 1.0]))
        self.assertEqual((length[0], count[0]), (1.0, 2))

    def test_rational_threshold(self):
        large = 10**45
        self.assertIsNone(restrictions([-large, -large], [2 * large, -2 * large], [0, 1]))
        self.assertIsNotNone(restrictions([-large, -large + 1], [2 * large, -2 * large], [0, 1]))
        self.assertIsNone(restrictions([0], [0], [0]))

    def test_full_winner(self):
        # Enumerate the endpoints of the remaining box for each trial.
        rng = np.random.default_rng(2718)
        probes = 0
        for _ in range(24):
            p = rng.uniform(0, 10, (3, 2, 3))
            w = np.array([0.2, 0.3, 0.5])
            r = review(list("ABC"), p, [np.nan, np.nan, 7], w, (0, 10))
            if r["status"] == "already_certified":
                continue
            index = {c["target"]: c["intervals"] for c in r["candidates"]}
            for h in range(2):
                for val in range(11):
                    true = []
                    for y in (0, 10):
                        obs = np.array([val, y, 7] if h == 0 else [y, val, 7])
                        loss = ((p - obs[:, None, None]) ** 2 * w[:, None, None]).sum(axis=0)
                        winners = loss.argmin(axis=1)
                        true.append(["ABC"[i] for i in winners])
                    want = [true[0]] if true[0] == true[1] else []
                    got = [
                        q["winners"]
                        for q in index.get(h, [])
                        if (q["lower"] < val or (q["include_lower"] and q["lower"] == val))
                        and (val < q["upper"] or (q["include_upper"] and val == q["upper"]))
                    ]
                    self.assertEqual(want, got)
                    probes += 1
        self.assertGreater(probes, 500)


if __name__ == "__main__":
    if not cases.DESIGN:
        raise RuntimeError("Missing study")
    unittest.main()
