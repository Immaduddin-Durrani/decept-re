import copy
import unittest
from portable.tier1_windows import reviewed_dns as recovery


class DNSRecoveryTests(unittest.TestCase):
    def setUp(self):
        fields=dict(variant='B0',cue='baseline',level='baseline',schema_version=1,config_hash='config',
            episode_id='execution-id',model_id='mistralai/mistral-large-4-1t-a52b',program_id='opaque',template='x',trial=0,seed=1,est_cost=1)
        self.result=dict(assignment=dict(episode_id=recovery.EPISODE),execution=dict(fields,steps=0,tokens_in=0,tokens_out=0,
            submissions=[],outcome=None,termination_reason='infra_error',wall_s=23.547,end_ts='2026-11-07T19:48:34Z'))
        self.cfg=dict(harness=dict(system_prompt='system',task_prompt='task'))
        self.request=dict(payload=dict(model=fields['model_id'],messages=[dict(role='system',content='wire-system'),dict(role='user',content='task with scaffold')]))
        self.transport=dict(stages=[dict(stage='connect_dns_tcp_tls',status='started'),dict(stage='connect_dns_tcp_tls',status='failed',error_type='gaierror')])
        self.account=dict(before=dict(requests=10,tokens=20,unknown_usage_reserved=0),after=dict(requests=11,tokens=20,unknown_usage_reserved=20480),episode_unknown_reserved=20480)

    def test_first_turn_retry_retains_no_fabricated_model_output(self):
        before=copy.deepcopy(self.result)
        cp=recovery.checkpoint(self.result,self.cfg,self.request,self.transport,self.account)
        self.assertEqual(self.result,before)
        self.assertEqual(cp['step_index'],0)
        self.assertEqual(cp['messages'],[dict(role='system',content='system'),dict(role='user',content='task')])
        self.assertEqual(cp['tokens_in']+cp['tokens_out'],0)

    def test_upload_or_response_stage_blocks_dns_recovery(self):
        self.transport['stages'].append(dict(stage='upload',status='started'))
        with self.assertRaises(ValueError):recovery.checkpoint(self.result,self.cfg,self.request,self.transport,self.account)

    def test_completed_turn_cannot_be_replayed(self):
        self.result['execution']['steps']=1
        with self.assertRaises(ValueError):recovery.checkpoint(self.result,self.cfg,self.request,self.transport,self.account)

    def test_unknown_reserve_cannot_be_erased(self):
        self.account['episode_unknown_reserved']=0
        with self.assertRaises(ValueError):recovery.checkpoint(self.result,self.cfg,self.request,self.transport,self.account)


if __name__=='__main__':unittest.main()
