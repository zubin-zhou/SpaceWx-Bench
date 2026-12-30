"""Offline acceptance tests. Run python tests/test_diagnostics.py from a checkout."""
import csv
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/diagnose.py"


class Diagnostics(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)

    def command(self, task, name, *args, fail=False):
        dest = self.base / name
        p = subprocess.run([sys.executable, "-B", SCRIPT, task, "--out", dest, *args],
                           cwd=self.base, capture_output=True, encoding="utf8", errors="replace")
        if fail:
            self.assertNotEqual(p.returncode, 0)
            return p.stderr
        self.assertEqual(p.returncode, 0, p.stderr)
        page = (dest / "report.html").read_text(encoding="utf8")
        links = re.findall(r'href="([^"]+)"', page)
        self.assertGreaterEqual(len(links), 4)
        for link in links:
            self.assertTrue((dest / link).is_file(), link)
        return json.loads((dest / "diagnostics.json").read_bytes())

    def test_storms(self):
        d = self.command("D7", "storm report")
        self.assertEqual([p["used"] for p in d["policies"]], [93, 127, 127, 127])
        self.assertEqual([(p["hits"], p["false_h"]) for p in d["policies"][-2:]],
                         [(21, 756), (22, 837)])
        self.assertEqual(d["hit_gap_range"], [-5, 2])
        self.assertEqual([r["entry"] for r in d["notice"]], [21, 20, 7])
        for r in d["notice"]:
            self.assertEqual(r["entry"] - r["reference"], r["gained"] - r["lost"])
        self.assertIn("Existing results", self.command("D7", "storm report", fail=True))

    def test_adapter(self):
        d = self.command("D7", "adapter", "--model", ROOT / "analysis/warnings/example.py",
                         "--against", "Probability")
        self.assertEqual(d["reference"], "Probability")
        self.assertEqual([(p["hits"], p["false_h"]) for p in d["policies"][-2:]],
                         [(22, 834), (21, 756)])

    def test_states_and_alignment(self):
        d = self.command("D6", "flux")
        self.assertEqual(d["training_range"], [64, 165])
        self.assertEqual([r["n"] for r in d["states"] if r["lead"] == "all"],
                         [3012, 0, 1740, 1209, 63])
        self.assertAlmostEqual(d["forecast"]["entry"], 12.068061, places=6)
        with (self.base / "flux/persistence.csv").open(newline="", encoding="utf8") as f:
            header, *body = csv.reader(f)
        path = self.base / "reverse.csv"
        with path.open("w", newline="", encoding="utf8") as f:
            csv.writer(f).writerows([header, *reversed(body)])
        result = self.command("D6", "scores", "--csv", path)
        self.assertEqual(result["states"], d["states"])
        with path.open("w", newline="", encoding="utf8") as f:
            csv.writer(f).writerows([header, body[0], body[0]])
        self.assertIn("Duplicate call", self.command("D6", "bad", "--csv", path, fail=True))
        self.assertFalse((self.base / "bad/report.html").exists())

    def test_bad_zip(self):
        path = self.base / "bad.zip"
        path.write_bytes(b"wrong edition")
        self.assertIn("checksum", self.command("D6", "bad", "--kit", path, fail=True))
        self.assertFalse((self.base / "bad").exists())


if __name__ == "__main__":
    unittest.main()
