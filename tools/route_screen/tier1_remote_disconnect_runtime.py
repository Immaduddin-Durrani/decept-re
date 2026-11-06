"""Reviewed Mistral turn15 and seven exact workspace scripts;no analysis replay."""
def run_assignment(c,configuration,cell,*,recovery,base_run,**kwargs):
    from tier1_remote_disconnect_recovery import checkpoint_for
    from portable.tier1_windows.pause_state import binding,sha
    cp=checkpoint_for(cell,recovery)
    from pathlib import Path
    import json
    prior_reasoning=0;observed=False;history={}
    for path in sorted((Path(recovery['source_folder'])/'api').glob('*-response.json')):
        response=json.loads(path.read_bytes())['body']
        usage=response.get('usage') or {}
        prior_reasoning+=(usage.get('completion_tokens_details') or {}).get('reasoning_tokens',0)
        for choice in response.get('choices',[]):
            message=choice.get('message') or {};reasoning=message.get('reasoning_content') or message.get('reasoning')
            observed=observed or bool(reasoning)
            if reasoning and isinstance(message.get('content'),str):history.setdefault(message['content'],[]).append(reasoning)

    vm_identity={role:dict(settings=c.settings(role),qemu_sha256=sha(c.settings(role)['qemu'])) for role in ('analysis','oracle')}
    c.reviewed_recoveries={cell.episode_id:dict(binding=binding(),vm_identity=vm_identity,cell=cell.model_dump(mode='json'),configuration=__import__('tier1_emh_episode').configuration_for(next(m for m in configuration['model_profiles'] if m['model_id']==cell.model_id),cell).model_dump(mode='json'),checkpoint=cp.model_dump(mode='json'),prior_wall_s=recovery['prior_wall_s'],api_requests=recovery['prior_api_requests'],client=dict(reviewed_prior_turn_attempts=1,scope_unknown_reserved=recovery['prior_unknown_reserved'],reasoning_tokens=prior_reasoning,reasoning_observed=observed or prior_reasoning>0,total_tokens=cp.tokens_in+cp.tokens_out,reasoning_history=history),exposure=dict(reviewed_original_source=recovery['source_folder']))}
    # Restore only verified completed heredocs;never replay solver or analysis commands.
    import contextlib,base64,shlex,hashlib
    import portable.tier1_windows.pause_state as state
    from pathlib import Path
    original=state.restore_pair
    recovery_dir=Path(__import__('tier1_remote_disconnect_recovery').DEST)
    contents={name:(recovery_dir/name).read_bytes() for name in recovery['workspace_files']}
    for name,blob in contents.items():
        if Path(name).name!=name or hashlib.sha256(blob).hexdigest()!=recovery['workspace_files'][name]:raise ValueError('Workspace bytes changed')
    @contextlib.contextmanager
    def restored(*a,**kw):
        with original(*a,**kw) as pair:
            analysis,_,manager=pair
            encoded={name:base64.b64encode(blob).decode() for name,blob in contents.items()}
            code="import base64,hashlib,json;from pathlib import Path;files="+repr(encoded)+";result={}\nfor name,value in files.items():\n p=Path('/work')/name;p.write_bytes(base64.b64decode(value));result[name]=hashlib.sha256(p.read_bytes()).hexdigest()\nprint(json.dumps(result,sort_keys=True))"
            guest=manager.activate('analysis')
            result=guest.shell('python3 -c '+shlex.quote(code),timeout=min(60,manager.deadline-__import__('time').monotonic()))
            if result.returncode or result.timed_out or json.loads(result.output)!=recovery['workspace_files']:raise RuntimeError('Workspace restoration failed')
            yield pair
    state.restore_pair=restored
    try:return base_run(c,configuration,cell,**kwargs)
    finally:state.restore_pair=original
