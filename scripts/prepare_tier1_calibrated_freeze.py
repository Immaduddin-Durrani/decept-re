"""Offline user-run seal: mocked tests and full integrity. No VM/API launch."""
from pathlib import Path
import json
import subprocess
import sys
import time
import traceback
import uuid
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools/route_screen'))
import candidate_integration as base
import tier1_calibrated_freeze as freeze
STATUS=ROOT/'data/tier1-freeze/CALIBRATED_V3_PREPARATION.json'


def main():
    started=time.monotonic();output=freeze.DEST
    def event(name,**fields):
        base.SAVE(STATUS,dict(stage=name,elapsed_s=round(time.monotonic()-started,1),**fields))
        print(name,json.dumps(fields),flush=True)
    try:
        if (output/'FREEZE.json').exists():
            sealed=freeze.verify_release(output/'FREEZE.json')
            from tier1_freeze_handoff import update
            update(ROOT/"PROMPTS (DON'T DELETE)/architecture.txt",sealed,output/'FREEZE.json')
            event('sealed',freeze=str(output/'FREEZE.json'),reused=True);return
        event('offline_tests')
        temp=ROOT/'data/local-unit-checks'/('tier1-v3-'+uuid.uuid4().hex);temp.mkdir(parents=True)
        junit=temp/'tests.xml'
        command=[sys.executable,'-B','-m','pytest','-q','-p','no:cacheprovider','--basetemp',str(temp/'pytest'),
            '--junitxml',str(junit),str(ROOT/'tools/route_screen/test_post60_format.py'),str(ROOT/'tools/route_screen/test_tier1_calibrated_v3.py')]
        result=subprocess.run(command,cwd=ROOT,capture_output=True,text=True,timeout=180)
        (temp/'TESTS.log').write_text(result.stdout+'\n'+result.stderr,encoding='utf-8')
        if result.returncode:raise RuntimeError('Offline checks failed; see '+str(temp/'TESTS.log'))
        suites=list(ET.parse(junit).getroot().iter('testsuite'))
        tests=sum(int(s.get('tests','0')) for s in suites)
        if tests<27 or any(int(s.get(k,'0')) for s in suites for k in ['errors','failures','skipped']):
            raise ValueError('Required offline checks not all passed')
        event('preparing_candidate',tests_passed=tests)
        if not (output/'FREEZE_CANDIDATE.json').exists():freeze.prepare(output)
        else:freeze.verify_release(output/'FREEZE_CANDIDATE.json')
        base.SAVE(output/'TEST_RECEIPT.json',dict(passed=True,tests_passed=tests,junit=str(junit),junit_sha256=base.SHA(junit),
            test_source_sha256={str(ROOT/'tools/route_screen'/n):base.SHA(ROOT/'tools/route_screen'/n) for n in ['test_post60_format.py','test_tier1_calibrated_v3.py']},
            api_calls=0,vm_launches=0))
        event('historical_integrity_verification',tests_passed=tests)
        sealed=freeze.validate_and_seal(output,event)
        from tier1_freeze_handoff import update
        update(ROOT/"PROMPTS (DON'T DELETE)/architecture.txt",sealed,output/'FREEZE.json')
        event('sealed',freeze=str(output/'FREEZE.json'),config_hash=sealed['config_hash'],tests_passed=tests,api_calls=0,vm_launches=0)
    except BaseException as exc:
        event('failed',error=f'{type(exc).__name__}: {exc}')
        traceback.print_exc();raise


if __name__=='__main__':main()
