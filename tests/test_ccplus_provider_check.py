"""Only synthetic data. No live calls or study state."""
from tempfile import TemporaryDirectory
from pathlib import Path
import unittest
import json
import sys
from unittest.mock import patch
from tools import ccplus_provider_check as check


class Bootstrap(unittest.TestCase):
    def test_first_check_without_plan(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            models = ('SUP','MMX','LAG')
            check.record(root, models, 'a'*64,
                         lambda code: [dict(reported_models=[code], reported_versions=[]) for _ in range(2)],
                         lambda code, data: data['reported_models']==[code])
            raw = (root/'provider-observations.json').read_bytes()
            evidence = json.loads(raw)
            self.assertEqual(set(evidence['serving']),set(models))
            self.assertNotIn('passed',evidence)
            self.assertNotIn('qualification',evidence)

    def test_fail_closed(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for data in [[],[{},dict(x=1)],[dict(reported_models=[],reported_versions=[])],
                         [dict(reported_models=['x'],reported_versions=['1','2'])]]:
                with self.assertRaises(ValueError):
                    check.record(root, ['SUP','MMX','LAG'],'b'*64,lambda _:data, lambda *_:True)
            self.assertFalse((root/'provider-observations.json').exists())

    def test_entrypoint(self):
        with TemporaryDirectory() as folder, patch.object(check.runner,'RUNTIME_HOME',Path(folder)), \
                patch.object(check,'verify_bundle'), patch.object(check,'provider_check') as provider:
            with patch.object(sys,'argv',['check']):
                check.main()
                provider.assert_not_called()
            with patch.object(sys,'argv',['check','--check-provider']):
                check.main()
                provider.assert_called_once()

if __name__=='__main__':
    unittest.main()
