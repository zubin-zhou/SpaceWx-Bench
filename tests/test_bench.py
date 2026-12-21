"""Run python tests/test_bench.py with Python 3.11 and NumPy. No network or provider cache needed."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import wxbench as bench


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


class BenchTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="wx bench ")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-B", str(bench.ROOT / "wxbench.py"), *args],
                                capture_output=True, cwd=self.root, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode == 0, ok, result.stdout[-500:] + result.stderr[-500:])

    def test_proxy_inventory_is_offline(self):
        self.cli("proxy", "--source", "empty", "--audit", "missing.json", ok=False)
        audit = json.loads((self.root / "missing.json").read_bytes())
        self.assertEqual((audit["verified"], len(audit["files"])), (0, 154))
        self.assertTrue(all(a["status"] == "missing" for a in audit["files"]))
        self.assertFalse((self.root / "empty").exists())

    def test_proxy_snapshot_recovery(self):
        import io
        import hashlib
        raw = b"test\r\n"
        inventory = bench.proxy_inventory(bench.ROOT / "analysis/history/data/input_manifest.csv")
        annual, prefix, month = [dict(inventory[i], bytes=str(len(raw)), sha=hashlib.sha256(raw).hexdigest())
                                 for i in (0, 15, 16)]
        self.assertEqual(prefix["file"], "omni2_2026_Jan-Sep.dat")
        folder = self.root / "cache"
        folder.mkdir()
        conflict = folder / annual["file"]
        conflict.write_bytes(b"revised")
        audit = self.root / "audit.json"
        with patch.object(bench, "proxy_inventory", return_value=[annual, prefix, month]), \
                patch("urllib.request.urlopen") as fetch, patch("builtins.print"):
            fetch.side_effect = [io.BytesIO(raw + b"later"), io.BytesIO(b"changed")]
            with self.assertRaises(ValueError):
                bench.prepare_proxy(folder, True, audit)
            self.assertEqual(fetch.call_count, 2)
            self.assertEqual(fetch.call_args_list[0].args[0].get_header("Range"), "bytes=0-5")
            self.assertEqual(conflict.read_bytes(), b"revised")
            self.assertFalse((folder / month["file"]).exists())
            self.assertEqual((folder / prefix["file"]).read_bytes(), raw)
            statuses = [r["status"] for r in json.loads(audit.read_bytes())["files"]]
            self.assertEqual(statuses, ["different edition", "fetched", "failed"])
            conflict.write_bytes(raw)
            fetch.side_effect = [TimeoutError(), io.BytesIO(raw)]
            with self.assertRaises(ValueError):
                bench.prepare_proxy(folder, True, None)
            self.assertFalse((folder / month["file"]).exists())
            bench.prepare_proxy(folder, True, None)
            bench.prepare_proxy(folder, True, None)
            self.assertEqual(fetch.call_count, 4)
            self.assertIsNone(bench.proxy_problem(folder, month))
            (folder / month["file"]).write_bytes(b"corrupt")
            self.assertEqual(bench.proxy_problem(folder, month), "unreadable")
            with self.assertRaises(ValueError):
                bench.prepare_proxy(folder, True, audit)



    def test_inventory(self):
        self.cli("data", "--audit", "inputs.json")
        tasks = json.loads((self.root / "inputs.json").read_bytes())["tasks"]
        self.assertEqual([len(t["items"]) for t in tasks], [219, 16, 16])
        self.assertEqual(sum("url" in r for t in tasks for r in t["items"]), 249)
        self.assertEqual(sum("bundled" in r for t in tasks for r in t["items"]), 2)

    def test_cache_does_not_overwrite_or_request_conflicts(self):
        directory = self.root / "D2"
        directory.mkdir()
        for item in bench.inventory(["D2"], None)[0]["items"]:
            (directory / item["file"]).write_bytes(b"other edition")
        with patch("urllib.request.urlopen", side_effect=AssertionError("unexpected request")):
            with self.assertRaisesRegex(ValueError, "Inputs incomplete"):
                bench.data(["D2"], self.root, True, self.root / "audit.json")
        self.assertTrue(all(p.read_bytes() == b"other edition" for p in directory.iterdir()))
        self.assertEqual(json.loads((self.root / "audit.json").read_bytes())["acquisition"], [])

    def test_screened_export(self):
        self.cli("export", "--tasks", "D7", "--out", "arrays")
        fold = next(bench.splits("D7"))
        root = self.root / "arrays/D7/fixed"
        with np.load(root / "train.npz", allow_pickle=False) as tr:
            np.testing.assert_equal(tr["x"], fold.train.x)
            np.testing.assert_equal(tr["mask"], np.isfinite(tr["x"]))
            self.assertIn("training cells screened 15", fold.policy)
        with np.load(root / "test.npz", allow_pickle=False) as test:
            self.assertFalse(set(test.files) & {"weight", "y"})
            self.assertEqual(len(test["x"]), 9664)
        keys = read_rows(root / "calls.csv")
        self.assertEqual(len({r["call_id"] for r in keys}), 9664)
        self.assertFalse(any(r["prediction"] for r in keys))

    def test_score_round_trip(self):
        self.cli("run", "--out", "fit")
        path = "fit/run/D7/calls.csv"
        self.cli("score", "D7", "--csv", path, "--out", "scored")
        fit = read_rows(self.root / "fit/run/primary.csv")[0]
        replay = read_rows(self.root / "scored/primary.csv")[0]
        self.assertEqual(int(fit["verified"]), 4840)
        self.assertAlmostEqual(float(fit["score"]), 0.0444398772263, places=9)
        self.assertAlmostEqual(float(replay["score"]), float(fit["score"]), places=10)
        self.cli("run", "--out", "fit", ok=False)
        lines = (self.root / path).read_bytes().splitlines(keepends=True)
        (self.root / "bad.csv").write_bytes(b"".join(lines[:-1] + lines[1:2]))
        self.cli("score", "D7", "--csv", "bad.csv", "--out", "rejected", ok=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
