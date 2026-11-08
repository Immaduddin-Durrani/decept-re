import copy
import json
import unittest
from portable.tier1_windows.reviewed_reboot import derived, UNKNOWN


class RebootRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.cp=dict(step_index=2,tokens_in=2966,tokens_out=107,submissions=[],messages=[])
        self.responses=[dict(usage=dict(prompt_tokens=1240,completion_tokens=51)),
                        dict(usage=dict(prompt_tokens=1726,completion_tokens=56)),
                        dict(usage=dict(prompt_tokens=5859,completion_tokens=1514),
                             choices=[dict(finish_reason='stop',message=dict(content=json.dumps(
                                 dict(command='NEVER EXECUTE',reason='retained response'))))])]

    def test_preserves_source_and_charges_completed_pending_response(self):
        before=copy.deepcopy(self.cp)
        cp=derived(self.cp,self.responses)
        self.assertEqual(self.cp,before)
        self.assertEqual((cp['step_index'],cp['tokens_in'],cp['tokens_out']),(3,8825,1621))
        self.assertEqual(cp['messages'][-1]['content'],UNKNOWN)
        self.assertEqual(cp['messages'][-2]['tool_calls'][0]['arguments']['command'],'NEVER EXECUTE')

    def test_incomplete_response_cannot_be_consumed(self):
        self.responses[-1]['choices'][0]['finish_reason']='length'
        with self.assertRaises(ValueError):derived(self.cp,self.responses)

    def test_usage_reset_rejected(self):
        self.cp['tokens_in']=0
        with self.assertRaises(ValueError):derived(self.cp,self.responses)


if __name__=='__main__':unittest.main()
