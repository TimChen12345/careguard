"""Synthetic regression checks, not real-world accuracy validation."""
import unittest
from analyse_turn_boundaries import detect


class BoundaryTests(unittest.TestCase):
    def setUp(self):
        self.t=[i/50 for i in range(401)]

    def signal(self, paused=False):
        return [[0.,60. if 2<=t<=5 and not (paused and 3<=t<=3.5) else 0.,0.] for t in self.t]

    def test_zero_has_no_candidate(self):
        self.assertIsNone(detect(self.t,[[0.,0.,0.] for _ in self.t])['primary'])

    def test_known_rotation_and_scale_invariance(self):
        signal=self.signal()
        a=detect(self.t,signal)['primary']
        b=detect(self.t,[[v*100 for v in r] for r in signal])['primary']
        self.assertLess(abs(a['start_s']-2),.4)
        self.assertLess(abs(a['end_s']-5),.4)
        self.assertEqual((a['start_s'],a['end_s']),(b['start_s'],b['end_s']))

    def test_pause_is_retained(self):
        r=detect(self.t,self.signal(True))
        self.assertEqual(len(r['episodes']),1)
        self.assertLess(r['primary']['start_s'],3)
        self.assertGreater(r['primary']['end_s'],3.5)


if __name__=='__main__':
    unittest.main()
