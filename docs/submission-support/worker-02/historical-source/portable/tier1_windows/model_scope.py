"""Explicit,source-bound per-window model scope;ownership/scientific config never change."""
import os
from .common import HERE,load,sha

MUSE='meta/muse-glimmer-30b'
NONMUSE='worker02-nonmuse-v1'
MUSEONLY='worker02-muse-v1'
PROFILE=HERE/'MODEL_SCOPES.json'


def scope_id(value=None):
    name=value if value is not None else os.environ.get('TIER1_WINDOWS_MODEL_SCOPE','all')
    if name not in ('all',NONMUSE,MUSEONLY):raise ValueError('Unknown or unreviewed window model scope')
    return name


def identity(context,value=None):
    name=scope_id(value);cfg=context.configuration();all_ids=sorted(m['model_id'] for m in cfg['model_profiles'])
    if name=='all':return dict(scope_id='all',enabled_model_ids=all_ids,excluded_model_ids=[],excluded_unfinished_episode_ids=[],full_three_model_pass=True)
    p=load(PROFILE);profile=p[name]
    excluded=sorted(set(all_ids)-set(profile['enabled_model_ids']))
    if cfg['config_hash']!=profile['config_hash'] or not set(profile['enabled_model_ids'])<set(all_ids):
        raise ValueError('Qualification scope does not match frozen configuration')
    return dict(scope_id=name,profile_sha256=sha(PROFILE),enabled_model_ids=sorted(profile['enabled_model_ids']),
        excluded_model_ids=excluded,excluded_unfinished_episode_ids=profile['excluded_unfinished_episode_ids'],full_three_model_pass=False)


def profiles(context,value=None):
    enabled=set(identity(context,value)['enabled_model_ids'])
    return [m for m in context.configuration()['model_profiles'] if m['model_id'] in enabled]


def require_assignment_scope(context,assignment,ledger):
    info=identity(context)
    if info['scope_id']=='all':return info
    p=load(PROFILE)[info['scope_id']]
    if assignment['worker']!='worker-02' or assignment['total_owned']!=176 or assignment['assignment_sha256']!=p['assignment_sha256']:
        raise ValueError('Scoped window requires exact adopted Hamza176ownership')
    observed=sorted(e for e in assignment['owned_episode_ids'] if ledger['cells'][e]['model_id'] not in info['enabled_model_ids'] and ledger['cells'][e]['status']!='completed')
    if observed!=info['excluded_unfinished_episode_ids']:raise ValueError('Excluded model states changed;review scope,do not silently substitute IDs')
    return info
