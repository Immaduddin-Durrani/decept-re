"""Offline checks: no provider, guest, tool execution, or scientific results."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from portable.tier1_windows import reviewed_force_stop as recovery


class ForceStopTests(unittest.TestCase):
    def test_real_evidence_reconciles_without_runtime(self):
        cp, ledger, row, completed = recovery.inspect()
        self.assertEqual(cp['step_index'],9)
        self.assertIn(row['status'],('claimed','pending_reviewed_continuation','interrupted_unknown'))
        self.assertEqual(len(completed),152)

    def test_unaccounted_request_rejected(self):
        original=Path.glob
        def changed(path, pattern):
            values=list(original(path,pattern))
            if path == recovery.SOURCE/'api' and pattern == '*-request.json':
                values.append(path/'011-unreviewed-request.json')
            return iter(values)
        with patch.object(Path,'glob',changed):
            with self.assertRaisesRegex(ValueError,'Request/response'):
                recovery.inspect()

    def test_changed_provider_usage_rejected(self):
        original=recovery.body
        def changed(path):
            result=copy.deepcopy(original(path))
            result['usage']['completion_tokens']+=1
            return result
        with patch.object(recovery,'body',changed):
            with self.assertRaisesRegex(ValueError,'usage'):
                recovery.inspect()

    def test_unreviewed_workspace_rejected(self):
        original=recovery.load
        def changed(path):
            result=original(path)
            if path == recovery.SOURCE/'CHECKPOINT.json':
                result=copy.deepcopy(result)
                result['messages'].append({'tool_calls':[{'arguments':{'command':'echo x > /work/new'}}]})
            return result
        with patch.object(recovery,'load',changed):
            with self.assertRaisesRegex(ValueError,'Workspace'):
                recovery.inspect()

    def test_sealed_evidence_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            evidence=root/'evidence';evidence.write_text('original')
            plan=root/'PLAN.json'
            plan.write_text(json.dumps(dict(episode_id=recovery.EPISODE,start_step=9,
                prior_api_requests=10,prior_unknown_reserved=20480,
                source_sha256={str(evidence):recovery.sha(evidence)})))
            plan.with_suffix('.sha256').write_text(recovery.sha(plan))
            with patch.object(recovery,'PLAN',plan):
                recovery.validate()
                evidence.write_text('changed')
                with self.assertRaisesRegex(ValueError,'Sealed source/evidence'):
                    recovery.validate()


if __name__=='__main__':
    unittest.main()
