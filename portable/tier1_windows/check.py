"""Offline portability checks, never a VM or provider call."""
import json
from .common import Context,bootstrap,load


def check(context):
    runtime=bootstrap();manifest=context.verify();cfg=context.configuration()
    from decept_re.study_v2 import StudyCell
    from tier1_emh_episode import configuration_for
    from budget_calibration_probe_v2 import probe_messages
    from nim_b0_client import conversation
    rows=[StudyCell.model_validate(r) for r in load(context.assets/'MANIFEST_V2.json')]
    assert len(rows)==900 and len({r.episode_id for r in rows})==900
    counts=[]
    for model in cfg['model_profiles']:
        cell=next(c for c in rows if c.model_id==model['model_id'])
        config=configuration_for(model,cell);counter=context.counter(model)
        assert config.harness.max_steps==24
        for history in (False,True):
            n=counter.count(conversation(probe_messages(history)),effort=model['effort'],template_kwargs=model['profile'].get('template_kwargs'))
            if n+8192+64>20480:raise ValueError('Probe prompt cannot fit frozen context')
            counts.append(dict(model=model['model_id'],history=history,tokens=n))
    report=dict(passed=True,config_hash=cfg['config_hash'],programs=30,episodes=900,turns=24,
        runtime=str(runtime),tokenizer_checks=counts,vm_launches=0,inference_requests=0,
        qualification_required='This offline check does not replace per-PC VM and live streaming qualification')
    print(json.dumps(report,indent=2));return report


if __name__=='__main__':check(Context.installed())
