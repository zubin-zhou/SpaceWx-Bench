"""Exercise the distributed ZIP, its trace files and its failure modes without networking."""
import csv
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "kits/SpaceWx-Warnings.zip"


class WarningKit(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        with zipfile.ZipFile(ARCHIVE) as z:
            z.extractall(self.base)
        self.kit = self.base / "SpaceWx-Warnings"

    def execute(self, *args, success=True):
        p = subprocess.run(
            [sys.executable, "-IB", self.kit / "run.py", *args],
            cwd=self.base, text=True, capture_output=True, timeout=120,
        )
        self.assertEqual(p.returncode == 0, success, p.stdout + p.stderr)
        return p.stdout + p.stderr

    def test_flow(self):
        for src in sorted(self.kit.glob("*.py")):
            self.assertEqual(src.read_bytes(), (ROOT / "tools/warnings" / src.name).read_bytes())
        dest = self.base / "new results"
        self.execute("--out", dest)
        self.assertTrue((dest / "PASS.txt").is_file())
        with (dest / "alerts.csv").open() as f:
            june = [int(r["notice_h"]) for r in csv.DictReader(f)
                    if r["issued_utc"] == "2025-05-31T18" and r["model"] == "Risk"]
        self.assertEqual(june, [36, 6])
        with (dest / "table9.csv").open() as f:
            for row in csv.DictReader(f):
                value = (int(row["false_risk_h"]) - int(row["false_wind_h"])
                         + 48 * (int(row["wind"]) - int(row["risk"])))
                self.assertEqual(int(row["value_h"]), value)
        with (dest / "table10b.csv").open() as f:
            x, y, z = list(csv.DictReader(f))
        self.assertEqual(int(z["storm_false_h"]) - int(y["storm_false_h"]), 3)
        self.assertEqual(int(z["fusion_hits"]) - int(y["fusion_hits"]), 1)
        self.assertIn("already exists", self.execute("--out", dest, success=False))

    def test_corrupt_score(self):
        with (self.kit / "gains.csv").open("ab") as f:
            f.write(b"bad\n")
        self.assertIn("checksum", self.execute(success=False))
        self.assertFalse((self.base / "results").exists())

    def test_provider_files(self):
        cache = self.base / "cache"
        cache.mkdir()
        self.assertIn("Missing", self.execute("--omni", cache, success=False))
        path = cache / "omni2_2023.dat"
        path.write_bytes(b"wrong version")
        self.assertIn("Unexpected version", self.execute("--omni", cache, success=False))
        self.assertEqual(path.read_bytes(), b"wrong version")
        self.assertFalse((self.base / "results").exists())


if __name__ == "__main__":
    unittest.main()
