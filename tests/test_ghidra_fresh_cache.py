"""Exercise invocation isolation and bounded failure-only wrapper behavior."""
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest

from decept_re.kaggle.ghidra_diagnostics import WRAPPER, FAILURE_PROBE


@pytest.mark.parametrize('failed', [False, True])
def test_wrapper_uses_distinct_caches_and_retains_each_log(tmp_path, failed):
    bash = shutil.which('bash') if os.name != 'nt' else 'D:/Git/bin/bash.exe'
    if not bash or not Path(bash).is_file():
        pytest.skip('Bash unavailable for offline wrapper exercise')
    work = tmp_path/'work'
    work.mkdir()
    tools = tmp_path/'tools'
    tools.mkdir()
    work_arg = work.as_posix()
    fake = tools/'ghidra-headless'
    fake.write_text('#!/bin/bash\nprintf "fake Ghidra invocation\\n"\n'
        + ('echo "simulated compiler failure"; exit 7\n' if failed else
           'printf "/* GHIDRA_DECOMPILE_COMPLETE functions=9 */\\n" > "' + work_arg + '/ghidra-decompiled.c"\n'))
    fake.chmod(0o755)
    python = tools/'python3'
    python.write_text('#!/bin/bash\n'
        'if [ "$1" = "-c" ]; then\n'
        + '  "' + Path(sys.executable).as_posix() + '" "$@"\n'
        + 'else\ncat >/dev/null\nprintf "bounded failure probe executed\\n"\nfi\n')
    python.chmod(0o755)
    # The isolated image has no mktemp. Fail loudly if the wrapper regresses.
    forbidden = tools/'mktemp'
    forbidden.write_text('#!/bin/bash\necho "mktemp unavailable in guest" >&2\nexit 127\n')
    forbidden.chmod(0o755)
    wrapper = tmp_path/'wrapper.sh'
    wrapper.write_bytes(WRAPPER.replace(b'/work', work_arg.encode()))
    env = {**os.environ, 'JAVA_TOOL_OPTIONS':'-Xshare:off -Xmx512m',
           'PATH':tools.as_posix()+(':' if os.name != 'nt' else os.pathsep)+os.environ['PATH']}
    # MSYS bash accepts the Windows PATH and translates each entry at startup.
    for _ in range(2):
        outcome = subprocess.run([bash, str(wrapper)], env=env, capture_output=True,
                                 text=True, timeout=10)
        assert outcome.returncode == (7 if failed else 0), outcome.stderr
    invocations = list((work/'ghidra-invocations').glob('run.*'))
    assert len(invocations) == 2
    for invocation in invocations:
        metadata = (invocation/'metadata.log').read_text()
        assert invocation.name in metadata and '-Xshare:off' in metadata and '-Xmx512m' in metadata
        assert '-Dapplication.settingsdir=' in metadata and '-Dapplication.cachedir=' in metadata
        assert (invocation/'analysis.log').exists()
        assert (invocation/'failure-diagnostic.log').exists() is failed
    compile(FAILURE_PROBE, '<bounded-failure-probe>', 'exec')
