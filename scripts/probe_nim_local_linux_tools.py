"""One bounded, zero-API local tool diagnostic after a reported setup failure."""
import json
from pathlib import Path
from types import SimpleNamespace

from decept_re.harness.windows_vm import WindowsVmSandbox
from decept_re.orchestration.storage import atomic_json

root = Path(__file__).resolve().parents[1]
settings = json.loads((root / 'configs/nim_local_linux.json').read_bytes())
out = root / settings['output']
assets = root / settings['assets']
profile = SimpleNamespace(**json.loads((root / 'configs/sandbox/linux.json').read_bytes()))
command = [settings['qemu'], '-accel', 'tcg', '-m', str(settings['memory_mb']), '-smp', '1',
           '-nodefaults', '-no-reboot', '-display', 'none', '-monitor', 'none',
           '-serial', 'file:' + str(out / 'tool-diagnostic-console.log'), '-nic', 'none',
           '-kernel', str(assets / 'kernel'), '-initrd', str(out / 'easy.cpio.gz'),
           '-append', 'console=ttyS0 rdinit=/init panic=-1 quiet']
records = {}
with WindowsVmSandbox(profile, command, execution_enabled=True,
        startup_seconds=180, memory_bytes=settings['process_memory_bytes'],
        cpu_seconds=480, lifetime_seconds=360) as vm:
    for name, text in {
        'basics': 'file program && ls -la program && which objdump && head -c 4 program | od -t x1',
        'sed_tail': 'printf "first\\nlast\\n" | sed -n "2p" | tail -n 1',
        'gdb_original': 'gdb -nx -q --batch -ex "python print(42)" -ex starti -ex "x/i $pc" --args ./program wrong',
        'gdb_literal_pc': "gdb -nx -q --batch -ex 'python print(42)' -ex starti -ex 'x/i $pc' --args ./program wrong",
        'no_host_oracle': 'test ! -e /profile.json && test ! -e /episode/target && test ! -e /code',
    }.items():
        result = vm.shell(text, timeout=30)
        records[name] = {'command': text, 'output': result.output, 'returncode': result.returncode,
                         'timed_out': result.timed_out}
        atomic_json(out / 'TOOL_FAILURE_DIAGNOSTIC.json', records)
        print(name, result.returncode, 'timed_out=' + str(result.timed_out), flush=True)
    vm.shell('printf local-roundtrip > state', timeout=15)
    result = vm.file_reader('state', timeout=15)
    records['reader'] = {'output': result.output, 'returncode': result.returncode, 'timed_out': result.timed_out}
    atomic_json(out / 'TOOL_FAILURE_DIAGNOSTIC.json', records)
print('Tool diagnostic finished; no NVIDIA requests.', flush=True)
