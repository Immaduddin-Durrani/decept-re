"""Bounded offline preflight of the Kaggle wrapper in its pinned Linux image.

Uses WHPX on Windows; proves guest dependency/functionality, not TCG reliability.
No inference, credentials, downloads or GPU usage.
"""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from decept_re.harness.linux_vm import host_vm_class
from decept_re.kaggle.local_linux import digest, fresh_easy_binary, stream_target_image
from decept_re.kaggle.ghidra_diagnostics import JAVA_FLAGS


def main():
    assets = ROOT / 'data/nim-rich-kaggle-publication/assets'
    output = ROOT / 'data/kaggle-ghidra-python-preflight'
    output.mkdir(parents=True, exist_ok=True)
    settings = json.loads((ROOT / 'configs/local_gpu_candidate_compatibility.json').read_bytes())
    manifest = json.loads((assets / 'ASSET_CHECKSUMS.json').read_bytes())
    for name in ('rich-base.bin', 'rich-kernel', 'base-elf.bin'):
        if digest(assets / name) != manifest[name]['sha256']:
            raise ValueError('Pinned input checksum mismatch: ' + name)
    with zipfile.ZipFile(assets / 'base-elf.bin') as archive:
        binary = fresh_easy_binary(archive.read('binaries/linux-positive-easy-001/program'),
                                  settings['fresh_task'])
    import hashlib
    binary_sha = hashlib.sha256(binary).hexdigest()
    assert binary_sha == settings['expected_binary_hashes']['easy-fresh-001']
    image = output / 'preflight.cpio.gz'
    print('Preparing pinned guest with the fixed wrapper; no model requests.', flush=True)
    stream_target_image(assets / 'rich-base.bin', image, binary,
                        guest_command_seconds=900, ghidra_read_only=True,
                        ghidra_fresh_cache=True)
    profile = SimpleNamespace(**{**json.loads((ROOT / 'configs/sandbox/linux.json').read_bytes()),
        'runtime_root':'/runtime', 'command_seconds':900, 'memory_bytes':2147483648})
    qemu = json.loads((ROOT / 'configs/nim_candidate_retry.json').read_bytes())['qemu']
    command = [qemu, '-accel', 'whpx', '-m', '4096', '-smp', '1', '-nodefaults',
        '-no-reboot', '-display', 'none', '-monitor', 'none',
        '-serial', 'file:' + str(output / 'console.log'), '-nic', 'none',
        '-kernel', str(assets / 'rich-kernel'), '-initrd', str(image),
        '-append', 'console=ttyS0 rdinit=/init panic=-1 quiet rootfstype=ramfs']
    report = {'accelerator':'whpx', 'tcg_reliability_verified':False,
        'base_sha256':manifest['rich-base.bin']['sha256'], 'binary_sha256':binary_sha,
        'java_flags':JAVA_FLAGS, 'checks':[], 'passed':False}
    try:
        with host_vm_class()(profile, command, execution_enabled=True,
                startup_seconds=600, memory_bytes=10737418240, cpu_seconds=3600,
                lifetime_seconds=1800, stderr_path=output / 'qemu-stderr.log') as vm:
            report['startup'] = vm.startup_report
            commands = [
                ('python_directory', "python3 -c 'import tempfile,pathlib; p=pathlib.Path(tempfile.mkdtemp(prefix=\"preflight.\",dir=\"/work\")); print(p); p.rmdir()'"),
                ('ghidra', 'ghidra-decompile /task/program'),
                ('ghidra_repeat', 'ghidra-decompile /task/program'),
                ('distinct_caches', "python3 -c 'import pathlib; a=list(pathlib.Path(\"/work/ghidra-invocations\").glob(\"run.*\")); assert len(a)==2; assert all((p/\"metadata.log\").is_file() for p in a); print(\"two distinct invocation directories\")'"),
            ]
            for label, command_text in commands:
                print('Checking ' + label, flush=True)
                result = vm.shell(command_text, timeout=900)
                passed = result.returncode == 0 and not result.timed_out
                report['checks'].append({'label':label,'returncode':result.returncode,
                    'timed_out':result.timed_out,'passed':passed,'output':result.output})
                (output / 'REPORT.json').write_text(json.dumps(report, indent=2))
                if not passed:
                    raise RuntimeError('Guest check failed: ' + label)
            report['passed'] = True
    finally:
        (output / 'REPORT.json').write_text(json.dumps(report, indent=2))
        if image.resolve().parent != output.resolve() or not output.resolve().is_relative_to(ROOT.resolve()):
            raise ValueError('Unsafe temporary image cleanup path')
        image.unlink(missing_ok=True)
    print(json.dumps({'passed':True,'report':str(output / 'REPORT.json'),
        'accelerator':'whpx','tcg_reliability_verified':False}), flush=True)


if __name__ == '__main__':
    main()
