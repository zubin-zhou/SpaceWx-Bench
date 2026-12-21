"""Synthetic edge cases. Run from the repository root."""

import unittest
import numpy as np

from audit import classify, summary


def hour(points, v=None, n=None, f=None):
    start = np.datetime64("2024-01-01T00:00:00", "ns")
    times = start + np.array(points, dtype="timedelta64[s]")

    def col(a, fill):
        return np.array(a if a is not None else [fill] * len(points))

    return classify(times, col(v, 400.0), col(n, 5.0), col(f, 0), start)


class TestSPC(unittest.TestCase):
    def test_endpoints(self):
        result = hour([-1, 0, 899, 900, 1800, 2700, 3599, 3600])
        self.assertEqual(result["quarters"], [2, 1, 1, 2])
        self.assertEqual(result["proxy_kms"], 400)

    def test_no_records(self):
        self.assertEqual(hour([-50, 3600])["status"], "no_record")

    def test_only_nominal(self):
        self.assertEqual(hour([3, 200, 900, 1011], f=[-128, -1, 1, 2])["status"], "no_nominal")

    def test_rejection(self):
        x = hour(
            [1, 3, 5, 7, 9, 11],
            v=[float("nan"), -1.0e31, 500, 500, 1001, 124],
            n=[9, 9, 0.009, 9501, 5, 5],
        )
        self.assertEqual(x["status"], "physical")

    def test_inclusive(self):
        x = hour([0, 900, 1800, 2700], v=[125, 1000, 125, 1000], n=[0.01, 9500, 0.01, 9500])
        self.assertEqual(x["proxy_kms"], 562.5)

    def test_partial(self):
        x = hour([4, 7, 14, 17])
        self.assertEqual(x["status"], "partial")
        self.assertIsNone(x["proxy_kms"])

    def test_repetition(self):
        x = hour([0, 0, 900, 1800, 2700], v=[200, 200, 400, 400, 400])
        self.assertEqual((x["records"], x["unique"], x["proxy_kms"]), (5, 4, 350))

    def test_conflict(self):
        with self.assertRaises(ValueError):
            hour([0, 0], f=[1, 0])

    def test_control_screen(self):
        c = dict(mission="psp", role="control", status="all_quarters", qualified=4, abs_error_kms=1)
        r = dict(mission="psp", role="target", status="all_quarters", qualified=5)
        self.assertFalse(summary([c] * 29 + [r])["sensitivity_allowed"])
        self.assertFalse(summary([c] * 30)["sensitivity_allowed"])
        bad = {**c, "abs_error_kms": 5.1}
        self.assertTrue(summary([c] * 27 + [bad] * 3 + [r])["sensitivity_allowed"])
        self.assertFalse(summary([c] * 26 + [bad] * 4 + [r])["sensitivity_allowed"])


if __name__ == "__main__":
    unittest.main()
