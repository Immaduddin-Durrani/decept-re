"""Offline standard-library checks;no imports of the VM/provider runtime."""
import copy
import json
import unittest
from types import ModuleType, SimpleNamespace
from unittest.mock import patch
from portable.tier1_windows import reviewed_interrupt as recovery
from portable.tier1_windows.reviewed_interrupt import checkpoint_after_unknown, UNKNOWN


class ColdRecoveryTests(unittest.TestCase):
    def test_reuse_rejects_unrelated_source_or_vm_changes(self):
        old = dict(qemu_sha256='same', config_hash='same', portable_code_sha256={
            'portable/tier1_windows/team_worker.py': 'old', 'transport': 'unchanged'})
        current = copy.deepcopy(old)
        current['portable_code_sha256']['portable/tier1_windows/team_worker.py'] = 'new'
        recovery.check_reuse_binding(old, current)
        current['portable_code_sha256']['transport'] = 'changed'
        with self.assertRaises(ValueError):
            recovery.check_reuse_binding(old, current)
        current = copy.deepcopy(old)
        current['qemu_sha256'] = 'changed'
        with self.assertRaises(ValueError):
            recovery.check_reuse_binding(old, current)

    def test_reviewed_sha256_constants_are_well_formed(self):
        for digest in (recovery.CHECKPOINT_SHA, recovery.RESPONSE_SHA, *recovery.COMPLETED_COMMANDS):
            self.assertRegex(digest, r'^[0-9a-f]{64}$')

    def setUp(self):
        self.cp = dict(step_index=7, tokens_in=38355, tokens_out=3582,
                       submissions=[], checkpoint_ts='original',
                       messages=[dict(role='system', content='unchanged')])
        self.responses = [dict(usage=dict(prompt_tokens=0, completion_tokens=0)) for _ in range(7)]
        self.responses[0]['usage'] = dict(prompt_tokens=38355, completion_tokens=3582)
        self.responses.append(dict(usage=dict(prompt_tokens=11211, completion_tokens=412),
            choices=[dict(finish_reason='stop', message=dict(content=json.dumps(
                dict(command='NEVER EXECUTE THIS COMMAND', reason='saved reason'))))]))

    def test_turn_and_tokens_retained_without_mutating_source(self):
        original = copy.deepcopy(self.cp)
        result = checkpoint_after_unknown(self.cp, self.responses)
        self.assertEqual(self.cp, original)
        self.assertEqual((result['step_index'], result['tokens_in'], result['tokens_out']), (8, 49566, 3994))
        self.assertEqual(result['checkpoint_ts'], 'original')
        self.assertEqual(result['submissions'], [])
        self.assertEqual(result['messages'][0], original['messages'][0])

    def test_real_response_retained_and_unknown_is_explicit(self):
        result = checkpoint_after_unknown(self.cp, self.responses)
        self.assertEqual(result['messages'][-2]['content'], self.responses[-1]['choices'][0]['message']['content'])
        self.assertEqual(result['messages'][-2]['tool_calls'][0]['arguments']['command'], 'NEVER EXECUTE THIS COMMAND')
        self.assertEqual(result['messages'][-1]['content'], UNKNOWN)
        self.assertIn('UNKNOWN', UNKNOWN)
        self.assertIn('NOT been replayed', UNKNOWN)

    def test_unaccounted_request_rejected(self):
        with self.assertRaises(ValueError):
            checkpoint_after_unknown(self.cp, self.responses[:-1])

    def test_incomplete_response_rejected(self):
        self.responses[-1]['choices'][0]['finish_reason'] = 'length'
        with self.assertRaises(ValueError):
            checkpoint_after_unknown(self.cp, self.responses)

    def test_mismatched_usage_rejected(self):
        self.responses[0]['usage']['prompt_tokens'] += 1
        with self.assertRaises(ValueError):
            checkpoint_after_unknown(self.cp, self.responses)

    def test_submissions_cannot_be_discarded(self):
        self.cp['submissions'] = [dict(answer='existing')]
        with self.assertRaises(ValueError):
            checkpoint_after_unknown(self.cp, self.responses)

    def test_only_reviewed_cell_changes_and_claim_is_one_shot(self):
        original_row = dict(status='claimed', run_folder='original')
        completed = dict(status='completed', solved=True)
        original = dict(cells={recovery.EPISODE: original_row, 'done': completed, 'other': dict(status='pending')})
        runner = SimpleNamespace(RUN='new-run', ledger_load=lambda rows: copy.deepcopy(original))
        scheduling = ModuleType('portable.tier1_windows.milestones')
        scheduling.ordered = lambda cells: list(cells)
        runtime = ModuleType('portable.tier1_windows.pause_runtime')
        def forbidden(*args, **kwargs):
            raise AssertionError('No assignment, VM or API may run in this offline test')
        runtime.run_assignment = forbidden
        schemas = ModuleType('decept_re.schemas')
        schemas.EpisodeCheckpoint = object
        plan = dict(completed_entries={'done': completed}, original_entry=original_row)
        created = []
        def one_shot(path, value):
            if created:
                raise FileExistsError('claim exists')
            created.append((path, value))
        modules = {'portable.tier1_windows.milestones': scheduling,
                   'portable.tier1_windows.pause_runtime': runtime,
                   'decept_re': ModuleType('decept_re'), 'decept_re.schemas': schemas}
        with patch.dict('sys.modules', modules), patch.object(recovery, 'validate', return_value=plan), \
             patch.object(recovery, 'sha', return_value='sealed'), patch.object(recovery, 'write', side_effect=one_shot):
            recovery.install(runner)
            changed = runner.ledger_load([])
            self.assertEqual(changed['cells']['done'], completed)
            self.assertEqual(changed['cells']['other'], original['cells']['other'])
            self.assertEqual(original['cells'][recovery.EPISODE]['status'], 'claimed')
            self.assertEqual(changed['cells'][recovery.EPISODE]['status'], 'pending_reviewed_continuation')
            with self.assertRaises(FileExistsError):
                runner.ledger_load([])


if __name__ == '__main__':
    unittest.main()
