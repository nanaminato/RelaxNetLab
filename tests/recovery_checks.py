import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from recovery import decode, measure, analyze


class Recovery(unittest.TestCase):
    def test_marker(self):
        for n in range(4):
            colors = [0xffff00, 0xffffff if n & 1 else 0, 0xffffff if n & 2 else 0, 0xff00ff]
            self.assertEqual(decode(colors), n)
        self.assertIsNone(decode([0,0,0,0]))
        self.assertIsNone(decode([0xffff00,0xffffffff,0,0xff00ff]))

    def test_pause(self):
        samples = [(i, i//100 % 4) for i in range(0,2000,100)] + [(5400, 0)]
        run = dict(mode="lan-rdp", scenarioId="N11", status="completed", events=[
            dict(kind="stage", lossPercent=p, observedUtc=f"1970-01-01T00:00:0{s}+00:00")
            for p,s in [(0,0),(100,2),(0,5)]])
        self.assertEqual(analyze(samples,run), dict(firstChangeAfterRestoreMs=400,
                                                    maxChangeGapMs=3500, changesDuringBlock=0))
        for bad in [samples[:-1], samples[-1:], samples[:-1]+[(2200,None),samples[-1]]]:
            with self.assertRaises(ValueError):
                analyze(bad,run)
        run["status"]="failed"
        with self.assertRaises(ValueError):
            analyze(samples,run)

    def test_continuous(self):
        r = measure([(i,i//100%4) for i in range(0,5300,100)],2000,5000)
        self.assertEqual(r["changesDuringBlock"],30)
        self.assertEqual(r["maxChangeGapMs"],100)


unittest.main()
