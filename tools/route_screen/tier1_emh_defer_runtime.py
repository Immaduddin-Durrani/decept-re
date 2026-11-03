"""Reviewed fresh guest for read-only4turn checkpoint;no analysis replay."""
def run_assignment(c,configuration,cell,*,recovery,base_run,**kwargs):
    from tier1_emh_defer_recovery import checkpoint_for
    from portable.tier1_windows.pause_state import binding,sha
    cp=checkpoint_for(cell,recovery)
    vm_identity={role:dict(settings=c.settings(role),qemu_sha256=sha(c.settings(role)['qemu'])) for role in ('analysis','oracle')}
    c.reviewed_recoveries={cell.episode_id:dict(binding=binding(),vm_identity=vm_identity,cell=cell.model_dump(mode='json'),configuration=__import__('tier1_emh_episode').configuration_for(next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id),cell).model_dump(mode='json'),checkpoint=cp.model_dump(mode='json'),prior_wall_s=recovery['prior_wall_s'],api_requests=recovery['prior_api_requests'],client=dict(scope_unknown_reserved=recovery['prior_unknown_reserved']),exposure=dict(reviewed_original_source=recovery['source_folder']))}
    return base_run(c,configuration,cell,**kwargs)
