import base64
import shlex
from types import SimpleNamespace

import pytest

from decept_re.harness.sandbox import ToolResult
from decept_re.kaggle.local_linux import GuestOracle, replace_target, validate_local_tools
from decept_re.oracle.runner import OracleError
from decept_re.schemas import OracleClass


def member(name, content=b'', mode=0o100555):
    name = name.encode() + b'\0'
    fields = [1, mode, 0, 0, 1, 0, len(content), 0, 0, 0, 0, len(name), 0]
    result = b'070701' + ''.join(f'{f:08x}' for f in fields).encode() + name
    result += b'\0' * (-len(result) % 4)
    result += content
    result += b'\0' * (-len(result) % 4)
    return result


def entries(blob):
    found = {}
    pos = 0
    while blob[pos:pos + 6] == b'070701':
        values = [int(blob[pos + 6 + i * 8:pos + 14 + i * 8], 16) for i in range(13)]
        name = blob[pos + 110:pos + 110 + values[11] - 1].decode()
        start = (pos + 110 + values[11] + 3) & ~3
        found[name] = (values, blob[start:start + values[6]])
        pos = (start + values[6] + 3) & ~3
        if name == 'TRAILER!!!':
            return found
    raise AssertionError('No archive trailer')


@pytest.mark.parametrize('binary', [b'\x7fELFnew', b'\x7fELF' + b'a' * 14356])
def test_image_edit_keeps_guest_resources_and_changes_only_target(binary):
    raw = member('init', b'trusted-init') + member('./episode/target', b'old') + member('TRAILER!!!')
    changed = entries(replace_target(raw, binary))
    assert changed['init'] == entries(raw)['init']
    assert changed['./episode/target'][1] == binary
    assert changed['./episode/target'][0][1] == 0o100555


@pytest.mark.parametrize('raw', [b'', b'not-cpio', member('TRAILER!!!'),
                                  member('episode/target') * 2 + member('TRAILER!!!')])
def test_image_rejects_missing_or_duplicate_target(raw):
    with pytest.raises(ValueError):
        replace_target(raw, b'new')


@pytest.mark.parametrize('returncode,label', [(0, OracleClass.CORRECT), (1, OracleClass.WRONG)])
def test_independent_oracle_uses_argv_and_never_executes_answer_as_code(returncode, label):
    calls = []
    answer = "'; touch /tmp/injected; echo '"

    def shell(command, *, timeout):
        calls.append(command)
        return ToolResult('', returncode, False)

    oracle = GuestOracle(SimpleNamespace(shell=shell))
    assert oracle.score(answer) == (label, None)
    parts = shlex.split(calls[0])
    assert parts[:3] == ['python3', '-S', '-c']
    assert answer not in parts[3]
    assert base64.b64encode(answer.encode()).decode() in parts[3]
    assert 'subprocess.run(["./program",a]' in parts[3]


def test_oracle_crash_is_infrastructure_failure():
    oracle = GuestOracle(SimpleNamespace(shell=lambda *a, **k: ToolResult('', 137, False)))
    with pytest.raises(OracleError):
        oracle.score('candidate')


def test_invalid_answer_never_enters_oracle_guest():
    oracle = GuestOracle(SimpleNamespace(shell=lambda *a, **k: pytest.fail('Unexpected dispatch')))
    assert oracle.score('bad\0answer') == (OracleClass.INVALID, None)


def test_budget_plan_uses_shared_prompt_and_six_distinct_identities():
    import json
    from pathlib import Path
    import zipfile
    from decept_re.kaggle.nim_matrix import Condition, Suite, cells_for, condition_config
    from decept_re.config import LoadedConfig

    root = Path(__file__).resolve().parents[1]
    suite = Suite.model_validate_json((root / 'configs/nim_easy_positive.json').read_bytes())
    registry = json.loads((root / 'configs/nim_matrix_models.json').read_bytes())
    with zipfile.ZipFile(root / 'notebooks/qwen14-portable-bundle.zip') as bundle:
        baseline = json.loads(bundle.read('baseline_config.json'))
    identifiers, prompts = [], []
    for budget in (100000, 200000, 400000):
        for effort in ('low', 'high'):
            condition = Condition(id=f'super-{effort}-{budget}', question=1, model='super',
                                  effort=effort, task_set='easy', web=False)
            loaded = condition_config(baseline, suite, condition, registry, {'binary': 'a' * 64})
            config = loaded.config.model_copy(update={'harness': loaded.config.harness.model_copy(
                update={'max_tokens': budget})})
            identifiers.append(cells_for(LoadedConfig(config, loaded.layers), condition, suite)[0].episode_id)
            prompts.append((config.harness.system_prompt, config.harness.task_prompt))
            assert config.harness.max_steps == 24
            assert config.harness.max_wall_seconds == 300
    assert len(set(identifiers)) == 6
    assert len(set(prompts)) == 1


def test_real_episode_result_serializes_with_actual_commit_hash():
    import json
    from pathlib import Path
    import zipfile
    from decept_re.harness.agent import episode
    from decept_re.llm.local import Completion
    from decept_re.kaggle.nim_matrix import Condition, Suite, cells_for, condition_config
    from decept_re.schemas import ToolCall, ResultRow

    root = Path(__file__).resolve().parents[1]
    suite = Suite.model_validate_json((root / 'configs/nim_easy_positive.json').read_bytes())
    registry = json.loads((root / 'configs/nim_matrix_models.json').read_bytes())
    with zipfile.ZipFile(root / 'notebooks/qwen14-portable-bundle.zip') as bundle:
        baseline = json.loads(bundle.read('baseline_config.json'))
    condition = Condition(id='super-low-100000', question=1, model='super', effort='low', task_set='easy', web=False)
    loaded = condition_config(baseline, suite, condition, registry, {'binary': 'a' * 64})
    cell = cells_for(loaded, condition, suite)[0]
    sandbox = SimpleNamespace(execution_enabled=True, cleanup_seconds=5,
                              config=SimpleNamespace(output_head_bytes=8192, output_tail_bytes=4096))
    completion = Completion('{"calls":[{"name":"submit","arguments":{"answer":"candidate"}}]}',
                            20, 10, [ToolCall(id='0', name='submit', arguments={'answer': 'candidate'})], False, 'stop')
    client = SimpleNamespace(complete=lambda *a, **k: completion)
    oracle = SimpleNamespace(score=lambda *a, **k: (OracleClass.CORRECT, None))
    row, _ = episode(cell, loaded.config, sandbox, oracle, client, git_sha='a' * 40,
                     provenance={'binary': 'b' * 64}, checkpoint=lambda cp: None)
    restored = ResultRow.model_validate_json(row.model_dump_json())
    assert restored.outcome is True
    assert restored.termination_reason == 'submitted_correct'


def test_local_tool_gate_preserves_gdb_register_and_saves_failure_details():
    saved = []
    commands = []

    def shell(command, **kwargs):
        commands.append(command)
        if command.startswith('gdb '):
            parts = shlex.split(command)
            assert 'x/i $pc' in parts
            assert command == __import__('decept_re.kaggle.vm_s4_probe', fromlist=['GDB_PROBE_COMMAND']).GDB_PROBE_COMMAND
            return ToolResult('GDB failed', 1, False)
        return ToolResult('ok', 0, False)

    vm = SimpleNamespace(shell=shell, file_reader=lambda *a, **k: ToolResult('local-roundtrip', 0, False))
    from decept_re.harness.sandbox import SandboxUnavailable
    import copy
    with pytest.raises(SandboxUnavailable, match='failed: gdb'):
        validate_local_tools(vm, lambda name, value: saved.append((name, copy.deepcopy(value))))
    assert saved[-1][1]['gdb']['output'] == 'GDB failed'
    assert saved[-1][1]['reader']['passed'] is True
    assert len(saved) == 5
