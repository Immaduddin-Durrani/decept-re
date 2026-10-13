"""Build a setup-only, no-provider diagnostic notebook from the pinned payload."""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
original = json.loads((ROOT / 'notebooks/decept_re_nim_rich_validation.ipynb').read_text())
payload = {}
for cell in original['cells']:
    if cell['cell_type'] != 'code':
        continue
    for node in ast.parse(''.join(cell['source'])).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and target.id in (
                    'SOURCE_B64', 'SOURCE_SHA', 'BOOTSTRAP_B64', 'BOOTSTRAP_SHA', 'ASSET_MANIFEST'
                ):
                    payload[target.id] = ast.literal_eval(node.value)
assert len(payload) == 5
cells = []
def add(kind, source):
    entry = {'cell_type': kind, 'metadata': {}, 'source': source.splitlines(keepends=True)}
    if kind == 'code':
        entry.update(execution_count=None, outputs=[])
        compile(source, '<diagnostic-cell>', 'exec')
    cells.append(entry)

add('markdown', '''# Kaggle Java/Ghidra isolation diagnostics
Attach **zalzalakhan/decept-re-rich-validation-assets-v1**. Internet ON for setup; accelerator None.
No NVIDIA secret is needed and no inference or experiment batch is launched.
Run cells individually. Start with baseline; change only PROFILE in the probe cell and rerun probes.
This notebook tests the existing JDK 25 image. JDK 21 comparison needs a separately prepared,
checksum-pinned guest image; it is not silently downloaded into or substituted for this image.
Keep the VM open for diagnostics within this session; close it using the final cell when done.
Guest has no NIC. Cache contains diagnostic checks only, never model answers.
''')
add('code', '\n'.join(f'{k} = {v!r}' for k, v in payload.items()) + '''
import base64, hashlib, json
source = base64.b64decode(SOURCE_B64, validate=True)
bootstrap = base64.b64decode(BOOTSTRAP_B64, validate=True)
assert hashlib.sha256(source).hexdigest() == SOURCE_SHA
assert hashlib.sha256(bootstrap).hexdigest() == BOOTSTRAP_SHA
# Retain verified setup, but explicitly disable the experiment launch.
needle = b'code = validate(config)'
assert bootstrap.count(needle) == 1
bootstrap = bootstrap.replace(needle, b'code = 0  # setup only; no provider calls')
namespace = {'__name__': 'java_diagnostic_setup'}
exec(compile(bootstrap, '<setup-only>', 'exec'), namespace)
namespace['run'](source, ASSET_MANIFEST, requests_available=1)
print('SETUP COMPLETE. No model calls made. Run the boot cell next.', flush=True)
''')
add('code', '''import os, platform, subprocess, sys, time, zipfile
from pathlib import Path
from types import SimpleNamespace
ROOT = Path('/kaggle/working/rich-validation-repo')
sys.path.insert(0, str(ROOT / 'src'))
from decept_re.kaggle.local_linux import digest, fresh_easy_binary, stream_target_image
from decept_re.harness.linux_vm import LinuxVmSandbox
settings = json.loads((ROOT / 'configs/validated_kaggle_runtime.json').read_text())
OUT = ROOT / 'data/java-ghidra-diagnostics-v1'
OUT.mkdir(parents=True, exist_ok=True)
def save(name, value):
    path = OUT / name
    temporary = path.with_suffix(path.suffix + '.tmp')
    temporary.write_text(json.dumps(value, indent=2, default=str))
    temporary.replace(path)
host = {'platform': platform.platform(), 'cpu_count': os.cpu_count(),
        'qemu': subprocess.check_output([settings['qemu'], '--version'], text=True)}
for name in ('/etc/os-release', '/proc/meminfo', '/sys/fs/cgroup/memory.max',
             '/sys/fs/cgroup/memory.events', '/sys/fs/cgroup/cpu.max'):
    p = Path(name)
    if p.exists(): host[name] = p.read_text()[:4000]
save('HOST.json', host)
print(json.dumps(host, indent=2), flush=True)
if globals().get('guest') is not None:
    raise RuntimeError('A diagnostic VM is already open. Use it or run cleanup first.')
assets = Path(settings['assets'])
proof = json.loads((assets / 'VM_READY.json').read_text())
for name, expected in proof['files'].items():
    assert digest(assets / name) == expected, 'Asset checksum mismatch'
with zipfile.ZipFile(settings['archive']) as archive:
    binary = archive.read('binaries/linux-positive-easy-001/program')
binary = fresh_easy_binary(binary, settings['fresh_tasks'][0])
assert hashlib.sha256(binary).hexdigest() == settings['expected_binary_hashes'][settings['fresh_tasks'][0]['program_id']]
key = {'base': proof['files'], 'binary': hashlib.sha256(binary).hexdigest(),
       'command_seconds': 900, 'readonly': True}
image = OUT / 'diagnostic.cpio.gz'
receipt = OUT / 'IMAGE.json'
if image.exists() and receipt.exists() and json.loads(receipt.read_text()).get('key') == key and digest(image) == json.loads(receipt.read_text())['sha256']:
    print('Reusing verified prepared image.', flush=True)
else:
    print('Preparing image once. Input dataset stays read-only.', flush=True)
    stream_target_image(assets / 'base.cpio.gz', image, binary,
                        guest_command_seconds=900, ghidra_read_only=True)
    save('IMAGE.json', {'key': key, 'sha256': digest(image)})
profile_data = json.loads((ROOT / 'configs/sandbox/linux.json').read_text())
profile = SimpleNamespace(**{**profile_data, 'runtime_root': '/runtime',
    'command_seconds': 900, 'memory_bytes': settings['command_memory_bytes']})
command = [settings['qemu'], '-accel', settings['accelerator'], '-m', '4096',
    '-smp', '1', '-nodefaults', '-no-reboot', '-display', 'none', '-monitor', 'none',
    '-serial', 'file:' + str(OUT / 'CONSOLE.log'), '-nic', 'none',
    '-kernel', str(assets / 'kernel'), '-initrd', str(image),
    '-append', 'console=ttyS0 rdinit=/init panic=-1 quiet rootfstype=ramfs']
guest = LinuxVmSandbox(profile, command, execution_enabled=True, startup_seconds=600,
    memory_bytes=settings['process_memory_bytes'], cpu_seconds=3600,
    lifetime_seconds=3600, stderr_path=OUT / 'QEMU_ERROR.log', progress=True)
try:
    guest.__enter__()
    save('STARTUP.json', guest.startup_report)
    isolation = json.loads(guest.request('probe_report', {}, 30).output)
    save('ISOLATION.json', isolation)
    assert isolation['status'] == 'passed'
    print('VM READY. Reuse this boot for the next diagnostic cells. Maximum VM lifetime: 60 minutes.', flush=True)
except Exception as error:
    save('STARTUP_FAILURE.json', {'error': str(error), 'details': getattr(error, 'diagnostics', None)})
    if guest.process is not None and guest.process.poll() is None:
        guest.__exit__(None, None, None)
    guest = None
    raise
''')
add('code', r'''import shlex
# Change ONE profile at a time. Baseline reproduces the existing JVM flags.
PROFILE = 'baseline'  # baseline | stack1m | interpreted
baseline = ('-Xshare:off -Xms16m -Xmx512m -XX:+UseSerialGC '
    '-XX:-UseCompressedOops -XX:-UseCompressedClassPointers '
    '-XX:ReservedCodeCacheSize=32m -XX:MaxMetaspaceSize=256m -XX:ThreadStackSize=256')
variants = {'baseline': baseline,
    'stack1m': baseline.replace('-XX:ThreadStackSize=256', '-XX:ThreadStackSize=1024'),
    'interpreted': baseline + ' -Xint'}
FLAGS = variants[PROFILE]
def probe(name, command, timeout=900, required=None, repeat=False):
    if guest is None or guest.process.poll() is not None:
        raise RuntimeError('Boot the diagnostic VM first.')
    fingerprint = hashlib.sha256(json.dumps({'image': json.loads((OUT/'IMAGE.json').read_text()),
        'command': command, 'timeout': timeout, 'required': required,
        'host_qemu': host['qemu'], 'command_limits': profile_data,
        'effective_memory_bytes': profile.memory_bytes}, sort_keys=True).encode()).hexdigest()
    path = OUT / (name + '.json')
    if path.exists() and not repeat:
        previous = json.loads(path.read_text())
        if previous.get('fingerprint') == fingerprint and previous.get('passed'):
            print('REUSED PASS:', name, flush=True)
            return previous
    # Gather diagnostics in the SAME command: /tmp disappears between commands.
    wrapped = ('(\n' + command + '\n)\nstatus=$?\n'
        'printf "\\nDIAGNOSTIC_COMMAND_EXIT=%s\\n" "$status"\n'
        'if [ "$status" -ne 0 ]; then\n'
        'for f in /work/hs_err_pid*.log /work/ghidra-analysis.log; do\n'
        'if [ -f "$f" ]; then printf "\\n=== %s ===\\n" "$f"; tail -c 16000 "$f"; fi\n'
        'done\nfi\nexit "$status"')
    print('START:', name, 'allowance:', timeout, 'seconds', flush=True)
    begin = time.monotonic()
    result = guest.shell(wrapped, timeout=timeout)
    record = {'fingerprint': fingerprint, 'profile': PROFILE, 'flags': FLAGS,
        'duration_s': round(time.monotonic()-begin, 2), 'returncode': result.returncode,
        'timed_out': result.timed_out, 'output': result.output,
        'passed': result.returncode == 0 and not result.timed_out and
                  (required is None or required in result.output)}
    save(name + '.json', record)
    print('END:', name, {k: record[k] for k in ('passed','duration_s','returncode','timed_out')}, flush=True)
    print(result.output[-10000:], flush=True)
    if not record['passed']:
        raise RuntimeError('Probe failed. Diagnostics saved; do not launch a batch.')
    return record
env = 'export JAVA_HOME=/opt/jdk; export JAVA_TOOL_OPTIONS=' + shlex.quote(FLAGS) + '; '
probe('guest-inventory', 'uname -a; cat /etc/os-release; ulimit -a; cat /proc/meminfo | head -8', timeout=60)
probe(PROFILE+'-java', env + '/opt/jdk/bin/java -version && /opt/jdk/bin/javac -version', timeout=120)
hello = 'public class Hello { public static void main(String[] a) { System.out.println("JAVA_COMPILE_RUN_OK"); } }'
cmd = env + 'printf %s ' + shlex.quote(hello) + ' > /work/Hello.java; '
cmd += '/opt/jdk/bin/javac /work/Hello.java && /opt/jdk/bin/java -cp /work Hello'
for repeat in range(1,4):
    probe(PROFILE+f'-compile-{repeat}', cmd, timeout=180, required='JAVA_COMPILE_RUN_OK')
''')
add('markdown', '''Run the following cell only after Java/compiler checks pass. It imports the ELF with
analysis disabled and tests a tiny Ghidra Java script. This separates script loading from decompilation.
Expect several minutes under TCG. The `interpreted` profile is diagnostic and can be considerably slower.
''')
add('code', '''tiny = 'import ghidra.app.script.GhidraScript; public class Tiny extends GhidraScript { public void run() { println("GHIDRA_SCRIPT_LOAD_OK"); } }'
cmd = env + 'printf %s ' + shlex.quote(tiny) + ' > /work/Tiny.java; '
cmd += ('/opt/ghidra/support/analyzeHeadless /work/tiny-project probe '
    '-import /task/program -readOnly -noanalysis -scriptPath /work '
    '-postScript Tiny.java > /work/ghidra-analysis.log 2>&1; '
    'rc=$?; tail -c 10000 /work/ghidra-analysis.log; exit "$rc"')
probe(PROFILE+'-script-load', cmd, required='GHIDRA_SCRIPT_LOAD_OK')
''')
add('markdown', '''Optional: only after script loading passes, test full decompilation twice.
Each call may take 8–15 minutes. The VM lifetime includes time spent between cells.
If the VM expires, run cleanup, boot again, then rerun the profile-selection cell (saved passes are reused).
''')
add('code', '''cmd = env + ('rm -f /work/ghidra-decompiled.c; '
    '/opt/ghidra/support/analyzeHeadless /work/full-project probe '
    '-import /task/program -readOnly -scriptPath /harness -postScript Decompile.java '
    '> /work/ghidra-analysis.log 2>&1; '
    'rc=$?; tail -c 8000 /work/ghidra-analysis.log; '
    'if [ -f /work/ghidra-decompiled.c ]; then tail -n 1 /work/ghidra-decompiled.c; fi; exit "$rc"')
for repeat in range(1,3):
    probe(PROFILE+f'-decompile-{repeat}', cmd, required='GHIDRA_DECOMPILE_COMPLETE functions=')
''')
add('code', '''# Close the VM and download diagnostics. No source/images/credentials in ZIP.
if globals().get('guest') is not None:
    guest.__exit__(None, None, None)
    guest = None
destination = Path('/kaggle/working/java-ghidra-diagnostics.zip')
with zipfile.ZipFile(destination, 'w', compression=zipfile.ZIP_DEFLATED) as archive:
    for path in OUT.iterdir():
        if path.is_file() and path.suffix in ('.json', '.log'):
            archive.write(path, path.name)
print('Download:', destination)
''')
destination = ROOT / 'notebooks/kaggle_java_ghidra_diagnostics.ipynb'
destination.write_text(json.dumps({'cells': cells, 'metadata': {
    'kernelspec': {'display_name': 'Python 3', 'language': 'python', 'name': 'python3'},
    'language_info': {'name': 'python'}}, 'nbformat': 4, 'nbformat_minor': 5}, indent=1))
print(destination)
