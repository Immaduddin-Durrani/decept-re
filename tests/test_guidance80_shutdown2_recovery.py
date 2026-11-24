"""Synthetic shared-pacing settlement; no model, VM or live ledger access."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from portable.tier1_windows import guidance80_shutdown2_recovery as recovery

class PacingSettlementTests(unittest.TestCase):
    def fixture(self,folder):
        prior={'in_flight':True,'completed_attempts':100,'attempt_started_epoch':1}
        recovery.save(folder/'PACING_BEFORE.json',prior)
        recovery.save(folder/'current.json',prior)
        recovery.save(folder/'PLAN.json',{'fixture':True})
        return prior
    def test_preserves_prior_and_charges_one_unknown_attempt(self):
        with TemporaryDirectory() as directory:
            folder=Path(directory);self.fixture(folder);original=(folder/'PACING_BEFORE.json').read_bytes()
            with patch.multiple(recovery,DEST=folder,PACING=folder/'current.json',PLAN=folder/'PLAN.json'),patch.object(recovery,'validate',return_value={}):
                recovery.settle_pacing();first=(folder/'current.json').read_bytes();recovery.settle_pacing()
            value=json.loads(first);self.assertFalse(value['in_flight']);self.assertEqual(value['completed_attempts'],101)
            self.assertEqual(value['reviewed_shutdown_settlement']['reserved_tokens'],20480)
            self.assertEqual(first,(folder/'current.json').read_bytes());self.assertEqual(original,(folder/'PACING_BEFORE.json').read_bytes())
    def test_changed_pacing_is_never_overwritten(self):
        with TemporaryDirectory() as directory:
            folder=Path(directory);self.fixture(folder);recovery.save(folder/'current.json',{'in_flight':True,'completed_attempts':102});original=(folder/'current.json').read_bytes()
            with patch.multiple(recovery,DEST=folder,PACING=folder/'current.json',PLAN=folder/'PLAN.json'),patch.object(recovery,'validate',return_value={}):
                with self.assertRaises(ValueError):recovery.settle_pacing()
            self.assertEqual(original,(folder/'current.json').read_bytes())

if __name__=='__main__':unittest.main()
