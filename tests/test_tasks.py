import csv
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import spacewx as wx


class IdentityTests(unittest.TestCase):
    def test_targets(self):
        self.assertEqual([wx.TASKS['D'+str(i)] for i in range(1,8)],
                         ['flare','radio_flux','wind_field','wind_speed','dst','kp_update','storm_risk'])
        self.assertEqual(wx.load_dataset('D1').test.task,'D1')
        self.assertEqual(len(wx.load_dataset('D1').test),4840)
        self.assertEqual(len(wx.load_dataset('D2').test),3012)
        self.assertRaises(ValueError,wx.replay,'R1','unused')

    def test_rescore(self):
        with TemporaryDirectory() as root:
            src=Path(root)/'forecast'
            dest=Path(root)/'rescore'
            wx.evaluate('D1',src,model='examples/physical.py')
            folder=src/'predictions'
            self.assertEqual(json.loads((folder/'seal.json').read_bytes())['task'],'D1')
            with (folder/'D1.csv').open() as f:
                self.assertEqual({r['task'] for r in csv.DictReader(f)},{'D1'})
            wx.evaluate('D1',dest,submission=folder)
            self.assertEqual((src/'physical.csv').read_bytes(),(dest/'physical.csv').read_bytes())
            self.assertRaises(ValueError,wx.evaluate,'D2',dest/'wrong',submission=folder)
            with (folder/'D1.csv').open('ab') as f:
                f.write(b'\n')
            self.assertRaises(ValueError,wx.evaluate,'D1',dest/'changed',submission=folder)
