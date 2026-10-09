"""Virtual diagnostics deliver multi-turn evidence without host execution."""
import importlib.util
import json
from pathlib import Path
import sys

from decept_re.llm.local import AdapterStop, Completion, parse_calls

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'scripts'))
spec = importlib.util.spec_from_file_location('virtual_episode',ROOT/'scripts/nim_local_episode.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


def call(name,field,value):
    return parse_calls(json.dumps({'calls':[{'name':name,'arguments':{field:value}}]}))[0]


def test_virtual_program_rejects_host_execution_and_files():
    program = module.VirtualProgram()
    for command in ['python3 -c "print(1)"','inspect bytes; whoami','check x && dir',
                    'powershell Get-Content .env','note "x" > .env']:
        feedback = json.loads(program.invoke(call('shell','command',command)))
        assert feedback['returncode'] == 2
    assert 'unavailable' in program.invoke(call('file_reader','path','../.env'))


def test_actual_virtual_evidence_recovers_answer_and_scores_without_host():
    program = module.VirtualProgram()
    encoded = json.loads(json.loads(program.invoke(call('shell','command','inspect bytes')))['output'])
    answer = ''.join(chr(x ^ 37) for x in encoded)
    assert program.invoke(call('submit','answer',answer)) == 'correct'


def test_multiturn_delivery_notes_budget_and_checkpoint():
    seen, saved = [], {}
    actions = [('shell','command','inspect metadata'),('shell','command','note "six characters; get transform"'),
               ('shell','command','inspect transform'),('shell','command','inspect bytes'),
               ('submit','answer','R4kT8m')]
    class Client:
        def complete(self,messages,**kwargs):
            seen.append([m.model_copy(deep=True) for m in messages])
            c = call(*actions[len(seen)-1])
            text = json.dumps({'calls':[{'name':c.name,'arguments':c.arguments}]})
            return Completion(text,100,30,[c],False)
    result = module.run_episode(Client(),'notes-budget',lambda name,value:saved.update({name:value}))
    assert result['virtual_task_solved'] and result['tokens_in'] == 500
    assert 'six ASCII' in seen[1][-1].content
    assert 'six characters; get transform' in seen[2][-1].content
    assert 'remaining_model_turns' in seen[-1][-1].content
    assert 'XORed with decimal 37' in json.dumps([m.content for m in seen[-1]])
    assert all(ms[1].content.startswith('Recover and submit') for ms in seen)
    assert all(ms[0] == seen[0][0] for ms in seen)
    assert saved['CHECKPOINT.json']['model_written_notes'] == 'six characters; get transform'


def test_persistent_notes_remain_after_old_round_fitting():
    from nim_b0_client import fit_history
    wire = [{'role':'system','content':'task system'}, {'role':'user','content':'goal'},
            {'role':'assistant','content':'old'}, {'role':'user','content':'x'*20000},
            {'role':'assistant','content':'latest'},
            {'role':'user','content':'feedback; model_written_notes: evidence previously inspected'}]
    fitted, _, dropped = fit_history(wire,3000)
    assert dropped == 1 and fitted[:2] == wire[:2]
    assert 'previously inspected' in fitted[-1]['content']


def test_adapter_stop_is_excluded_not_solver_failure():
    class Client:
        def complete(self,*args,**kwargs):
            raise AdapterStop('cannot fit')
    result = module.run_episode(Client(),'history',lambda *args:None)
    assert result['expected_result_passed'] is None
    assert result['termination'] == 'adapter_or_transport_stop'

