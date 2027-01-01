import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
from spacewx import physical as wx
from spacewx import registry


class PhysicalTests(unittest.TestCase):
    def test_mapping(self):
        old = 'D5 D6 D1 D3 D2 D4 D7 R3 R2 R1'.split()
        new = 'D1 D2 D3 D4 D5 D6 D7 D1-R D2-R D7-R'.split()
        for before, after in zip(old, new, strict=True):
            self.assertEqual(wx.TASKS[after].legacy, before)
            self.assertEqual(registry.convert(before, source='legacy', target='physical'), after)
        self.assertEqual(wx.hf_config('D3-2025', legacy=True), 'D1-2025')
        self.assertEqual(wx.hf_config('D1-R', legacy=True), 'R3')
        self.assertEqual(wx.hf_config('D1-R'), 'D1-R')
        self.assertEqual(wx.hf_config('D3-2025'), 'D3-2025')
        self.assertRaises(ValueError, wx.hf_config, 'D5')
        self.assertRaises(ValueError, wx.open_task, 'D7-R')
        self.assertRaises(ValueError, wx.replay, 'R1', 'unused')

    def test_partition(self):
        fold = wx.open_task('D1')
        self.assertEqual(fold.audit()['task'], 'D1')
        self.assertEqual(fold.raw.task, 'D5')
        self.assertEqual(len(fold.test), 4840)
        row = next(fold.test.index_rows())
        self.assertEqual(row['task'], 'D1')
        self.assertEqual(row['sample_id'], fold.raw.test.sample_id[0])
        self.assertEqual(row['scheme'], 'physical')

    def test_sealed_scores(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            scores = wx.evaluate('D2', root/'fit', model=wx.EXAMPLE)
            predictions = root/'fit/predictions'
            again = wx.evaluate('D2',root/'check',submission=predictions)
            self.assertEqual(scores.read_bytes(), again.read_bytes())
            self.assertIn('D2,D6,',scores.read_text())
            self.assertRaises(ValueError, wx.evaluate, 'D1',root/'bad',submission=predictions)
            self.assertRaises(ValueError, wx.joint, root/'bad',storm=root/'fit',flare=root/'fit')
