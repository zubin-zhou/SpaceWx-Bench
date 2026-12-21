"""Submission boundary checks. Run with the Python standard library."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rules import HEADER, read, emit, schedule


class AnnualRules(unittest.TestCase):
    def setUp(self):
        self.scratch = TemporaryDirectory()
        self.file = Path(self.scratch.name) / "policy.csv"

    def tearDown(self):
        self.scratch.cleanup()

    def put(self, contents):
        with self.file.open("w", encoding="utf8", newline="") as f:
            w = csv.writer(f)
            w.writerow(HEADER)
            w.writerows(contents)

    def test_template(self):
        emit(self.file, 2026, "half")
        values = read(self.file, 2026)
        self.assertEqual(set(values), set(schedule(2026)))
        self.assertEqual(set(values.values()), {(0.5, 0.0)})
        self.assertEqual(len(values), 611)
        with self.assertRaises(ValueError):
            read(self.file, 2025)

    def test_omissions(self):
        self.put([])
        self.assertEqual(read(self.file, 2025), {})
        self.put([(2025, "Dst", "native", "2024-12-04T23:59:59Z", 0.3, 0.7)])
        self.assertEqual(read(self.file, 2025), {(2025, "Dst", "native"): (0.3, 0.7)})

    def test_decimal_limits(self):
        prefix = (2011, "Kp", "climate", "fixed")
        for left, right in [
            ("0.3", "0.70000000000000001"),
            ("1", "1e-300"),
            ("1.00000000000000001", "0"),
            ("1e-600", "0"),
            ("-1e-600", "0"),
            ("0", "0." + "0" * 68),
            ("0", "1_0e-1"),
            ("0", "９e-1"),
            ("0", "\t0.4"),
            ("0", "1,0"),
        ]:
            self.put([(*prefix, left, right)])
            with self.assertRaises(ValueError):
                read(self.file, 2025)
        self.put([(*prefix, "4e-10", ".9999999996")])
        self.assertEqual(read(self.file, 2025)[prefix[:3]], (4e-10, 0.9999999996))

    def test_malformed(self):
        r = [2001, "entry", "linear", "fixed", 0.2, 0.5]
        for i, err in enumerate(
            [
                [1979, 2027, "2001.0"],
                ["Ap", "DST", " Entry"],
                ["persistence", "lazy", "linear "],
                [
                    "2000-12-05T00:00:00Z",
                    "2001-01-01T00:00:00Z",
                    "1999-02-29T03:30:00Z",
                    "2000-12-03",
                    "",
                ],
                ["NaN", "inf", -0.1, 0.6, " 0.1"],
                ["-Inf", "", 1.00001],
            ]
        ):
            for value in err:
                q = r.copy()
                q[i] = value
                self.put([q])
                with self.assertRaises(ValueError):
                    read(self.file, 2025)
        for item in ([r, r], [r[:-1]], [r + ["truth"]]):
            self.put(item)
            with self.assertRaises(ValueError):
                read(self.file, 2025)


if __name__ == "__main__":
    unittest.main()
