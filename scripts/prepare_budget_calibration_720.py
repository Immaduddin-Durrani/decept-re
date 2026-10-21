"""User-run offline checks and sealing only. No calibration/API/VM launch."""
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parents[1]
HOME=ROOT/'data/tier0-budget-calibration'
PROGRESS=HOME/'ALL_MODEL720_PREPARATION_PROGRESS.json'

def status(stage,**fields):
    value=dict(stage=stage,elapsed_s=round(time.monotonic()-started,1),api_requests=0,vm_launches=0,**fields)
    temp=PROGRESS.with_suffix('.tmp');temp.write_text(json.dumps(value,indent=2)+'\n',encoding='utf-8');temp.replace(PROGRESS)
    print(stage,flush=True)

if __name__=='__main__':
    import msvcrt
    HOME.mkdir(parents=True,exist_ok=True)
    with (HOME/'ALL_MODEL720_PREPARATION.lock').open('a+b') as lock:
        lock.seek(0,2)
        if not lock.tell():lock.write(b'0');lock.flush()
        lock.seek(0);msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        started=time.monotonic()
        try:
            status('offline_tests')
            xml=ROOT/'data/local-unit-checks/ALL_MODEL720_TESTS.xml'
            result=subprocess.run([sys.executable,'-B','-m','pytest',
                'tools/route_screen/test_budget_calibration_720.py',
                'tools/route_screen/test_budget_calibration_stream.py',
                'tools/route_screen/test_connection_retry.py',
                'scripts/test_step5_exact_transport.py','-q',
                '--basetemp=data/test-all-model720-user','--junitxml='+str(xml)],cwd=ROOT)
            if result.returncode:raise RuntimeError('Offline checks failed; no calibration launch')
            suites=ET.parse(xml).getroot().findall('testsuite')
            tests=sum(int(s.attrib['tests']) for s in suites)
            if any(int(s.attrib['failures']) or int(s.attrib['errors']) for s in suites):raise RuntimeError('Failed checks')
            status('historical_evidence_verification',offline_tests_passed=tests)
            result=subprocess.run([sys.executable,'-B','-u',str(ROOT/'tools/route_screen/budget_calibration_720_continuation.py')],cwd=ROOT)
            if result.returncode:raise RuntimeError('Sealed evidence verification failed; no calibration launch')
            report=json.loads((HOME/'ALL_MODEL720_PREPARATION_STATUS.json').read_bytes())
            if report['status']!='passed':raise RuntimeError('Missing successful preparation receipt')
            status('passed',offline_tests_passed=tests,review_sha256=report['review_sha256'],remaining_campaign_s=report['remaining_campaign_s'])
        except BaseException as exc:
            status('failed',error_type=type(exc).__name__)
            raise
