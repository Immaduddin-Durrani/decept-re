import unittest
from unittest.mock import patch

from supervisor import Monitor, pressure, simulate


class Tests(unittest.TestCase):
    def test_recovery(self):
        r = simulate(jobs=12, failures={1: 1, 2: 4}, seconds=.1, backoff=.03,
                     sample_interval=.1, log=lambda line: None)
        self.assertEqual(r.peak, 10)
        self.assertEqual(r.held, {2})
        self.assertEqual(r.completed, set(range(1, 13)) - {2})
        self.assertEqual(r.attempts[1], 2)
        self.assertEqual(r.attempts[2], 4)
        self.assertTrue(all(r.attempts[i] == 1 for i in range(3, 13)))
        self.assertGreater(r.samples, 1)

    def test_limits(self):
        self.assertTrue(pressure(False, 85, 10))
        self.assertTrue(pressure(False, 50, .5))
        self.assertTrue(pressure(True, 82, 10))
        self.assertFalse(pressure(True, 80, 2))
        with self.assertRaises(ValueError):
            simulate(workers=11)

    @patch.object(Monitor, 'sample', return_value=(10, 90, 10))
    def test_block(self, sample):
        r = simulate(sample_interval=.02, max_pause=.06, log=lambda line: None)
        self.assertTrue(r.stopped)
        self.assertFalse(r.attempts)

    @patch.object(Monitor, 'sample')
    def test_resume(self, sample):
        sample.side_effect = [(10, 86, 10), (10, 82, 10)] + [(10, 70, 10)] * 500
        r = simulate(jobs=1, sample_interval=.02, seconds=.05, log=lambda line: None)
        self.assertEqual(r.pauses, 1)
        self.assertEqual(r.completed, {1})
