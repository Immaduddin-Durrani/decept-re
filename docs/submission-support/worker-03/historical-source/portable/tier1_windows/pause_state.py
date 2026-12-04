"""Verified full-state pause bundles. No pickle, shell replay or live launch here."""

from contextlib import contextmanager

import hashlib,json,shutil,time

from pathlib import Path



CUTOFF=900

# Explicit compatible full-state schema from982d414/dea4aec;receipts remain immutable.

COMPATIBLE_PAUSE_BINDINGS=('ac92ca7d3ddbc7449cda98fc79c91b66c6bf86b8d5d1a34f6a7587502a864cdb','6aa4b0626967ad4d8984cbc82ead914f237b22c21928a1f8119a752fff3c4a89','5e762e134223958ed9190d22a6e6e7b56a2be05128511e91ff15807f33e6cb54','867b590dc1a734f9be0c98c1f3b360ce923d621b251f485cb2f3bda13827e5f8','ab1edd9ed9729e15244a933d752d60df7c88fa5341f942e2bdadd2bce0ed3bb8','52754d9da1b3773eefd7591fb7d020d1fd11d6f7b7a88575aaa530fa5fff1a80',)

class Paused(BaseException):

    def __init__(self,path):self.path=str(path)



class Deferred(Paused):pass



def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def save(p,v):

    p=Path(p);p.parent.mkdir(parents=True,exist_ok=True)

    with p.open('x',encoding='utf-8') as f:json.dump(v,f,indent=2)

def checked(path):

    path=Path(path);value=json.loads(path.read_bytes())

    for name,digest in value['files'].items():

        p=path.parent/name

        if p.resolve().parent!=path.parent.resolve() or p.is_symlink() or sha(p)!=digest:raise ValueError('Pause bundle changed')

    return value



def park(manager,destination,metadata):

    started=time.monotonic()

    destination=Path(destination);destination.mkdir(exist_ok=False)

    if manager.active is not None:

        role=manager.active;cm,g=manager.sessions[role]

        if g.pending:raise RuntimeError('Cannot pause incomplete RPC')

        process=g.process;g.park()

        if process.poll() is None:raise RuntimeError('Parked VM still active')

        manager.c.live.clear();manager.active=None

    roles={};files={}

    for role,(cm,g) in manager.sessions.items():

        if g.pending or not g.saved:raise RuntimeError('Unverified pause snapshot')

        target=destination/(role+'.qcow2');shutil.copyfile(g.state_path,target)

        files[target.name]=sha(target)

        roles[role]=dict(saved_sequence=g.saved_sequence,saved_ready=g.saved_ready)

    if set(roles)!={'analysis','oracle'}:raise RuntimeError('Both isolated guests required')

    if 'prior_wall_s' in metadata:metadata['prior_wall_s']+=time.monotonic()-started

    receipt=destination/'PAUSE.json';save(receipt,dict(retention='protected planned-pause/deferred state;never garbage-collect while unfinished;retain checkpoint/accounting/source dependencies',version='full-state-pause-v1',roles=roles,files=files,**metadata))

    manager.completed_normally=True

    return receipt



@contextmanager

def restore_pair(c,ai,oi,name,deadline,receipt=None):

    import sequential_vm_restore_retry as runtime

    old=runtime.parkable_class

    if receipt:

        data=checked(receipt)

        def factory(parent,**kwargs):

            base=old(parent,**kwargs)

            class Restored(base):

                def __init__(self,*args,**kw):

                    super().__init__(*args,**kw)

                    role='analysis' if str(self.state_path).endswith('-analysis-state.qcow2') else 'oracle'

                    shutil.copyfile(Path(receipt).parent/(role+'.qcow2'),self.state_path)

                    self.saved=True;self.saved_sequence=data['roles'][role]['saved_sequence'];self.saved_ready=data['roles'][role]['saved_ready']

            return Restored

        runtime.parkable_class=factory

    try:

        with runtime.pair(c,ai,oi,name,deadline) as result:yield result

    finally:runtime.parkable_class=old





def binding():

    return hashlib.sha256(b''.join(Path(__file__).with_name(n).read_bytes().replace(b'\r\n',b'\n') for n in ('pause_state.py','pause_runtime.py'))).hexdigest()

GATE=Path(__file__).resolve().parents[2]/'data/PAUSE_VM_GATE.json'

def require_gate():

    d=json.loads(GATE.read_bytes())

    cleanup=Path(d['report']).parent/'FINAL_CLEANUP.json'

    if not cleanup.exists() or not json.loads(cleanup.read_bytes()).get('passed'):raise ValueError('Pause gate cleanup not verified')

    if d['binding'] not in (binding(), *COMPATIBLE_PAUSE_BINDINGS) or not d['passed'] or sha(d['report'])!=d['report_sha256'] or not 0<=time.time()-d['completed_epoch']<=86400:raise ValueError('Current user-run pause/resume VM qualification required')



def gate_pass(report):

    GATE.parent.mkdir(parents=True,exist_ok=True)

    GATE.write_text(json.dumps(dict(passed=True,binding=binding(),report=str(report),report_sha256=sha(report),completed_epoch=time.time()))+'\n')



def gate_command(manager,role,command):

    # Gate-only:VM activation has its own bounded deadline;60s is for the check.

    guest=manager.activate(role)

    return guest.shell(command,timeout=60)



@contextmanager

def qualifying_pair(c,ai,oi,name,deadline):

    from sequential_vm_restore_retry import pair

    receipt=None;boots={}

    try:

        with pair(c,ai,oi,name,deadline) as (analysis,oracle,manager):

            yield analysis,oracle,manager

            for role,proxy in [('analysis',analysis),('oracle',oracle)]:

                result=gate_command(manager,role,'cat /proc/sys/kernel/random/boot_id')

                if result.returncode or result.timed_out:raise RuntimeError('Pause gate boot receipt unavailable')

                boots[role]=result.output

            receipt=park(manager,c.out/'cross-window-gate',dict(gate=True))

            raise Paused(receipt)

    except Paused:

        if receipt is None:raise

    with restore_pair(c,ai,oi,name+'-new-window',deadline,receipt=receipt) as (analysis,oracle,manager):

        for role,proxy in [('analysis',analysis),('oracle',oracle)]:

            r=gate_command(manager,role,'cat /proc/sys/kernel/random/boot_id')

            if r.returncode or r.timed_out or r.output!=boots[role]:raise RuntimeError('Cross-window state rebooted or changed')

        for role,cmd in [('analysis','test "$(cat /work/swap-state-proof)" = analysis-only && test ! -e /work/private-oracle-proof'),('oracle','test "$(cat /work/private-oracle-proof)" = oracle-only && test ! -e /work/swap-state-proof')]:

            r=gate_command(manager,role,cmd)

            if r.returncode or r.timed_out:raise RuntimeError('Cross-window isolation or files differ')

    save(c.out/'PAUSE_VM_REPORT.json',dict(passed=True,full_state_pause_restore=True,zero_model_calls=True))

    gate_pass(c.out/'PAUSE_VM_REPORT.json')





def assert_disposable(path,ledger):

    """Shared cleanup guard; unfinished runs and all continuation bundles are protected."""

    path=Path(path).resolve()

    if any(part in ('paused-state','deferred-state') for part in path.parts):raise ValueError('Continuation bundle is protected')

    for row in ledger['cells'].values():

        if row.get('status')!='completed' and row.get('run_folder') and path.is_relative_to(Path(row['run_folder']).resolve()):raise ValueError('Unfinished run is protected')

        if row.get('pause_receipt') and path.is_relative_to(Path(row['pause_receipt']).resolve().parent):raise ValueError('Continuation receipt/state is protected')

