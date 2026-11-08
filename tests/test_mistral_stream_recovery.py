"""Offline recovery checks;no VM, network or analysis commands."""
import copy
import unittest
from portable.tier1_windows import reviewed_mistral_stream as recovery


class MistralRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.cp = dict(step_index=10, tokens_in=53340, tokens_out=18831, submissions=[])
        self.responses = [dict(usage=dict(prompt_tokens=5334, completion_tokens=0)) for _ in range(10)]
        self.responses[0]['usage']['completion_tokens'] = 18831
        self.account = dict(before=dict(requests=223, tokens=2193350, unknown_usage_reserved=102400),
                            after=dict(requests=236, tokens=2265521, unknown_usage_reserved=163840),
                            episode_unknown_reserved=61440)

    def test_hardcoded_hashes_have_64_hex_characters(self):
        for value in (recovery.CHECKPOINT_SHA, recovery.REQUEST_SHA, recovery.RESULT_SHA):
            self.assertRegex(value, r'^[0-9a-f]{64}$')

    def test_all_failed_attempts_and_usage_remain_charged(self):
        before = copy.deepcopy((self.cp, self.responses, self.account))
        recovery.accounting(self.cp, self.responses, self.account)
        self.assertEqual(before, (self.cp, self.responses, self.account))

    def test_unknown_reservation_cannot_be_reset_to_checkpoint_value(self):
        self.account['episode_unknown_reserved'] = 40960
        with self.assertRaises(ValueError):
            recovery.accounting(self.cp, self.responses, self.account)

    def test_unreported_failed_attempt_cannot_be_dropped(self):
        self.account['after']['requests'] -= 1
        with self.assertRaises(ValueError):
            recovery.accounting(self.cp, self.responses, self.account)

    def test_exact_heredoc_bytes_restored_without_execution(self):
        cp = dict(messages=[dict(tool_calls=[dict(arguments=dict(command=
            "cat > /work/" + name + " <<'PY'\nNEVER_EXECUTE\nPY\npython3 /work/" + name))])
            for name in ('solve.py', 'mitm.py', 'mitm2.py')])
        self.assertEqual(recovery.workspace(cp), {name: b'NEVER_EXECUTE\n'
                         for name in ('solve.py', 'mitm.py', 'mitm2.py')})

    def test_missing_workspace_file_blocks_recovery(self):
        with self.assertRaises(ValueError):
            recovery.workspace(dict(messages=[]))


if __name__ == '__main__':
    unittest.main()
