"""Offline bounded guest validation; never loads NVIDIA credentials."""
import gzip,json,time,sys
from pathlib import Path
from decept_re.kaggle.paper_prepare import install_streaming_boot,vm,digest
from decept_re.orchestration.storage import atomic_json
root=Path(__file__).resolve().parents[1]
settings=json.loads((root/'configs/nim_local_paper_rich.json').read_bytes())
files={};install_streaming_boot(files)
settings['boot_seconds']=420
for folder in ([] if '--skip-patch' in sys.argv else ['assets','current-assets']):
 image=root/(settings['assets'] if folder=='assets' else json.loads((root/settings['matched_current_config']).read_bytes())['assets'])/'base.cpio.gz'
 temp=image.with_name('patched.cpio.gz')
 pos=0
 with gzip.open(image,'rb') as inp,gzip.open(temp,'wb',compresslevel=1) as out:
  while True:
   header=inp.read(110)
   if len(header)!=110 or header[:6]!=b'070701':raise ValueError('Invalid image record')
   fields=[int(header[6+i*8:14+i*8],16) for i in range(13)]
   name=inp.read(fields[11]);inp.read(-(110+fields[11])%4)
   member=name.rstrip(b'\0').decode()
   replace=files['init'][1] if member=='init' else ((root/'src/decept_re/harness'/Path(member).name).read_bytes() if member in ['code/decept_re/harness/runtime.py','code/decept_re/harness/vm_guest.py'] else None)
   oldsize=fields[6]
   if replace is not None:fields[6]=len(replace)
   record=b'070701'+''.join(f'{v:08x}' for v in fields).encode()+name
   out.write(record);pos+=len(record);pad=-pos%4;out.write(b'\0'*pad);pos+=pad
   remaining=oldsize
   if replace is not None:out.write(replace);pos+=len(replace)
   while remaining:
    block=inp.read(min(remaining,1024*1024))
    if not block:raise ValueError('Truncated image')
    remaining-=len(block)
    if replace is None:out.write(block);pos+=len(block)
   inp.read(-oldsize%4);pad=-pos%4;out.write(b'\0'*pad);pos+=pad
   if name.rstrip(b'\0')==b'TRAILER!!!':break
 temp.replace(image)
 proof=json.loads((image.parent/'VM_READY.json').read_bytes())
 proof['files']['base.cpio.gz']=digest(image);proof['uncompressed_image_bytes']=pos
 atomic_json(image.parent/'VM_READY.json',proof)
 print('Patched bootstrap:',folder,flush=True)
out=root/settings['output'];out.mkdir(parents=True,exist_ok=True)
checks={'basic':'id; python3 --version; echo READY',
 'radare2':'radare2 -v && rabin2 -I program',
 'packages':'python3 -c "import angr,z3,capstone,unicorn,keystone,elftools,r2pipe,pwn; print(z3.solve(z3.Int(\'x\')==3))"',
 'ghidra':'ghidra-decompile /task/program'}
report={}
try:
 with vm(settings,root/settings['assets']/'base.cpio.gz',out/'fixed-boot-console.log') as guest:
  print('ACTUAL GUEST READY:',guest.startup_report,flush=True)
  for name,command in checks.items():
   result=guest.shell(command,timeout=settings.get('command_seconds',30))
   report[name]={'returncode':result.returncode,'timed_out':result.timed_out,'output':result.output}
   atomic_json(out/'OFFLINE_DEBUG.json',report)
   print(name,json.dumps(report[name]),flush=True)
except Exception as error:
 report['boot_error']={'type':type(error).__name__,'detail':str(error)}
 atomic_json(out/'OFFLINE_DEBUG.json',report)
 raise
