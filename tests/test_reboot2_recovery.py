import copy
import json
import unittest
from portable.tier1_windows import reviewed_reboot2 as recovery


class Reboot2Tests(unittest.TestCase):
    def setUp(self):
        self.cp=dict(step_index=12,tokens_in=81715,tokens_out=36435,submissions=[],messages=[])
        self.responses=[dict(usage=dict(prompt_tokens=0,completion_tokens=0)) for _ in range(12)]
        self.responses[0]['usage']=dict(prompt_tokens=81715,completion_tokens=36435)
        self.responses.append(dict(usage=dict(prompt_tokens=10406,completion_tokens=2691),choices=[dict(
            finish_reason='stop',message=dict(content=json.dumps(dict(command='NEVER EXECUTE',reason='saved'))))]))

    def test_original_unchanged_and_pending_request_charged(self):
        original=copy.deepcopy(self.cp)
        result=recovery.derived(self.cp,self.responses)
        self.assertEqual(self.cp,original)
        self.assertEqual((result['step_index'],result['tokens_in'],result['tokens_out']),(13,92121,39126))
        self.assertIn('UNKNOWN',result['messages'][-1]['content'])
        self.assertIn('bucket',result['messages'][-1]['content'])

    def test_incomplete_or_reset_response_rejected(self):
        self.responses[-1]['choices'][0]['finish_reason']='length'
        with self.assertRaises(ValueError):recovery.derived(self.cp,self.responses)

    def test_only_original_source_bytes_extracted(self):
        messages=[]
        for name,tag,result in [('solve.c','CE',dict(returncode=127,timed_out=False)),
                                ('mtmm.py','PY',dict(returncode=-9,timed_out=True))]:
            messages.extend([dict(role='assistant',tool_calls=[dict(arguments=dict(command=
                f"cat > /work/{name} <<'{tag}'\nNEVER_EXECUTE\n{tag}\nrun-not-replayed"))]),
                dict(role='tool',content=json.dumps(result))])
        self.assertEqual(recovery.workspace(dict(messages=messages)),
                         {'solve.c':b'NEVER_EXECUTE\n','mtmm.py':b'NEVER_EXECUTE\n'})

    def test_missing_workspace_blocks(self):
        with self.assertRaises(ValueError):recovery.workspace(dict(messages=[]))

    def test_hash_constants_well_formed(self):
        for digest in (recovery.CP_SHA,recovery.RESPONSE_SHA):self.assertRegex(digest,r'^[0-9a-f]{64}$')


if __name__=='__main__':unittest.main()
