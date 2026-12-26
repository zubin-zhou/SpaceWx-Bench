"""Run python tests/test_bench.py with Python 3.11 and NumPy. No network or provider cache needed."""
import csv
from collections import Counter
from datetime import datetime, timedelta
from math import comb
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


def two_run_counts(blocks, cap):
    """Count outage sets independently of the paired optimization code."""
    counts = Counter({(0, 0): 1})
    for length in blocks:
        # Positive run lengths and separating gaps within one uninterrupted block.
        choices = {(0, 0): 1}
        for lost in range(1, min(length, cap) + 1):
            for runs in range(1, min(2, lost, length - lost + 1) + 1):
                choices[lost, runs] = comb(lost - 1, runs - 1) * comb(length - lost + 1, runs)
        merged = Counter()
        for (b, h), subtotal in counts.items():
            for (lost, runs), ways in choices.items():
                if b + lost <= cap and h + runs <= 2:
                    merged[b + lost, h + runs] += subtotal * ways
        counts = merged
    return counts[cap, 2], sum(counts.values())


class BenchTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="wx bench ")
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)

    def cli(self, *args, ok=True):
        result = subprocess.run([sys.executable, "-B", str(bench.ROOT / "wxbench.py"), *args],
                                capture_output=True, cwd=self.root, encoding="utf-8", errors="replace")
        self.assertEqual(result.returncode == 0, ok, result.stdout[-500:] + result.stderr[-500:])

    def test_replay_preparation_from_checkout(self):
        # Exercise the public subprocess from outside the repository.
        cases = {"R1": (29868, 12, {"2025": 662, "2026": 542}),
                 "R3": (8869, 12, {"2025": 661, "2026": 545}),
                 "R2": (5886, 24, {"test": 981})}
        expected = {"2025": ([21, 310, 186, 118, 27], 5182409, 94797086),
                    "2026": ([212, 25, 305], 3128346, 45189129)}
        for task, (queries, hours, windows) in cases.items():
            with self.subTest(task=task):
                out = self.root / ("paired inputs " + task)
                subprocess.run(
                    [sys.executable, "-B", str(bench.ROOT / "experiments/certify/run.py"),
                     "prepare", task, "--out", str(out)],
                    cwd=self.root, check=True,
                )
                self.assertEqual(len(read_rows(out / "queries.csv")), queries)
                for year, n in windows.items():
                    rows = read_rows(out / f"files-{year}.csv")
                    self.assertEqual(len(rows), n)
                    slots = [datetime.fromisoformat(row["slot"]) for row in rows]
                    breaks = [i for i in range(1, n)
                              if slots[i] - slots[i-1] != timedelta(hours=hours)]
                    self.assertEqual(breaks, [i for i, row in enumerate(rows)
                                              if int(row["break_before"])])
                    if task == "R1":
                        lengths, full, total = expected[year]
                        blocks = [b-a for a, b in zip([0]+breaks, breaks+[n])]
                        self.assertEqual(blocks, lengths)
                        self.assertEqual(two_run_counts(blocks, n // 20), (full, total))

    def test_run_counts_at_a_gap(self):
        # Three files in a row allow one way to lose two in separate runs.
        # A gap before the last file makes both pairs containing it separate.
        self.assertEqual(two_run_counts([3], 2), (1, 7))
        self.assertEqual(two_run_counts([2, 1], 2), (2, 7))

    def test_proxy_inventory_is_offline(self):
        self.cli("proxy", "--source", "empty", "--audit", "missing.json", ok=False)
        audit = json.loads((self.root / "missing.json").read_bytes())
        self.assertEqual((audit["verified"], len(audit["files"])), (0, 108))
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
                patch("urllib.request.urlopen") as fetch, patch("builtins.print"), patch("time.sleep"):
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
            fetch.side_effect = [TimeoutError(), TimeoutError(), TimeoutError(), io.BytesIO(raw)]
            with self.assertRaises(ValueError):
                bench.prepare_proxy(folder, True, None)
            self.assertFalse((folder / month["file"]).exists())
            bench.prepare_proxy(folder, True, None)
            bench.prepare_proxy(folder, True, None)
            self.assertEqual(fetch.call_count, 6)
            self.assertIsNone(bench.proxy_problem(folder, month))
            (folder / month["file"]).write_bytes(b"corrupt")
            self.assertEqual(bench.proxy_problem(folder, month), "unreadable")
            with self.assertRaises(ValueError):
                bench.prepare_proxy(folder, True, audit)



    def test_d2_reuse_is_offline_and_independent(self):
        import hashlib
        folder, source = self.root / "private", self.root / "D2"
        source.mkdir()
        inventory = bench.proxy_inventory(bench.ROOT / "analysis/history/data/input_manifest.csv")
        expected = json.loads((bench.ROOT / "spacewx/data/pins.json").read_bytes())["omni"]
        self.assertEqual(sum(expected.get(r["file"]) == r["sha"] for r in inventory), 15)
        raw = b"sample\r\n"
        items = [dict(r, bytes=str(len(raw)), sha=hashlib.sha256(raw).hexdigest()) for r in inventory[:2]]
        first, second = [r["file"] for r in items]
        (source / first).write_bytes(raw)
        (source / second).write_bytes(b"wrong")
        with patch.object(bench, "proxy_inventory", return_value=items), \
                patch("urllib.request.urlopen", side_effect=AssertionError), patch("builtins.print"):
            with self.assertRaises(ValueError):
                bench.prepare_proxy(folder, False, self.root / "audit.json", self.root, 3)
            self.assertFalse((folder / second).exists())
            self.assertEqual((folder / first).read_bytes(), raw)
            (source / first).write_bytes(b"changed after copy")
            (source / second).write_bytes(raw)
            bench.prepare_proxy(folder, False, None, self.root, 2)
            self.assertEqual((folder / first).read_bytes(), raw)
            self.assertEqual((folder / second).read_bytes(), raw)
            self.assertEqual([r["status"] for r in json.loads((self.root / "audit.json").read_bytes())["files"]],
                             ["reused", "missing"])

    def test_loader(self):
        try:
            import torch
        except ImportError:
            self.skipTest("PyTorch optional")
        fold = next(bench.splits("D7"))
        tr = next(iter(fold.train.loader(batch_size=32, shuffle=True, seed=17)))
        self.assertEqual(set(tr), {"x", "mask", "index", "weight", "y"})
        self.assertTrue(torch.isfinite(tr["x"]).all())
        with self.assertRaises((ValueError, AssertionError, RuntimeError)):
            fold.test.loader(shuffle=True)
        indices = []
        for batch in fold.test.loader(batch_size=512):
            self.assertEqual(set(batch), {"x", "mask", "index"})
            indices.extend(batch["index"].tolist())
        self.assertEqual(indices, list(range(9664)))

    def test_offline_bundle_and_reuse(self):
        cache = self.root / "private cache"
        with patch("urllib.request.urlopen", side_effect=AssertionError("offline")), patch("builtins.print"):
            for i in range(2):
                audit = self.root / f"local{i}.json"
                bench.offline(cache, audit)
                report = json.loads(audit.read_bytes())
                self.assertEqual([x["counts"].get("ok", 0) for x in report["tasks"]], [219, 0, 10])
                self.assertEqual(len(report["missing"]), 115)
                self.assertEqual(sum(len(x["used_by"]) == 2 for x in report["missing"]), 15)
                self.assertFalse(report["conflicts"])
            self.assertEqual((self.root / "local0.json").read_bytes(), audit.read_bytes())
            wind = next((cache / "D1/wind").glob("*.asc"))
            wind.write_bytes(b"other version")
            with self.assertRaisesRegex(ValueError, "Conflicting"):
                bench.offline(cache, None)
            self.assertEqual(wind.read_bytes(), b"other version")

    def test_paper_ids(self):
        import runpy
        entry = runpy.run_path(str(bench.ROOT / "experiments/value/entry.py"))["fit"]
        self.assertEqual(entry("R2", [], [])({"current": "120", "forecast": "100"}), 115)
        self.assertEqual(entry("R3", [], [])(dict.fromkeys(["value_" + str(i) for i in range(4)], ".5")), .5)
        registry = json.loads((bench.ROOT / "docs/access.json").read_bytes())
        self.assertEqual({x["task"]: x["view"] for x in registry if x["task"] in ("D7", "D6", "D5")},
                         {"D7": "R1", "D6": "R2", "D5": "R3"})
        self.cli("catalog")
        bad = self.root / "bad.zip"
        bad.write_bytes(b"unverified")
        self.cli("images", "check", "--kit", str(bad), ok=False)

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
        self.assertAlmostEqual(float(fit["score"]), 0.04443270806688, places=9)
        self.assertAlmostEqual(float(replay["score"]), float(fit["score"]), places=10)
        self.cli("run", "--out", "fit", ok=False)
        lines = (self.root / path).read_bytes().splitlines(keepends=True)
        (self.root / "bad.csv").write_bytes(b"".join(lines[:-1] + lines[1:2]))
        self.cli("score", "D7", "--csv", "bad.csv", "--out", "rejected", ok=False)


if __name__ == "__main__":
    unittest.main(verbosity=2)
