"""Pure ordering: never changes ownership, assignment hashes or ledger state."""
import json
from pathlib import Path

def ordered(cells):
    schedule=json.loads(Path(__file__).with_name('MILESTONES.json').read_bytes())
    rank={p:i for i,p in enumerate(schedule['program_order'])}
    if len(rank)!=30 or any(c.program_id not in rank or c.config_hash!=schedule['config_hash'] for c in cells):
        raise ValueError('Milestone schedule differs from frozen study')
    prefix={eid:i for ids in schedule.get('preserved_prefix_episode_ids',{}).values() for i,eid in enumerate(ids)}
    return sorted(cells,key=lambda c:(0,prefix[c.episode_id]) if getattr(c,'episode_id',None) in prefix else (1,rank[c.program_id]))
