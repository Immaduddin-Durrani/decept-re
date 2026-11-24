"""Shutdown continuation accounting; synthetic evidence, no model/VM calls."""
import json
import unittest
from portable.tier1_windows.guidance80_recovery import derive, UNKNOWN

class ShutdownRecoveryTests(unittest.TestCase):
    def fixture(self):
        cp=dict(step_index=13,tokens_in=130,tokens_out=26,submissions=[],messages=[])
        responses=[dict(usage={'prompt_tokens':10,'completion_tokens':2}) for _ in range(13)]
        responses.append(dict(usage={'prompt_tokens':20,'completion_tokens':4},choices=[dict(finish_reason='stop',message={'content':json.dumps({'command':'synthetic-command-never-executed','reason':'fixture'})})]))
        return cp,responses

    def test_consumed_response_is_charged_and_unknown_tool_not_replayed(self):
        cp,responses=self.fixture();value=derive(cp,responses)
        self.assertEqual((value['step_index'],value['tokens_in'],value['tokens_out']),(14,150,30))
        self.assertEqual(value['messages'][-1]['content'],UNKNOWN)
        self.assertEqual(cp['step_index'],13)
        self.assertEqual(cp['messages'],[])

    def test_usage_mismatch_rejected(self):
        cp,responses=self.fixture();responses[0]['usage']['prompt_tokens']=999
        with self.assertRaises(AssertionError):derive(cp,responses)

    def test_incomplete_response_rejected(self):
        cp,responses=self.fixture();responses[-1]['choices'][0]['finish_reason']='length'
        with self.assertRaises(AssertionError):derive(cp,responses)

if __name__=='__main__':unittest.main()
