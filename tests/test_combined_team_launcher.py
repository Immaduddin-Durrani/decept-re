"""Offline checks for combined launcher dispatch. No VM/provider imports."""
import ast
from pathlib import Path
from types import ModuleType, SimpleNamespace
import unittest
from unittest.mock import patch
from portable.tier1_windows import team_worker

class CombinedLauncherTests(unittest.TestCase):
    def test_original_disconnect_and_all_worker03_flags_parse(self):
        # Parser exits before runtime configuration;mutually exclusive recoveries
        # must never import a runner or acquire a scientific assignment.
        with patch.object(team_worker,'load',return_value={'worker':'worker-03'}), \
             patch.object(team_worker,'validate_assignment',side_effect=lambda value:value), \
             patch.object(team_worker,'require_activation'), patch.object(team_worker,'configure') as configure, \
             patch.dict('os.environ',{},clear=True), \
             patch('sys.argv',['team_worker','--run','--assignment','unused','--reviewed-dns','--reviewed-reboot2']):
            with self.assertRaises(SystemExit):team_worker.main()
            configure.assert_not_called()

    def test_worker02_cannot_invoke_worker03_recovery(self):
        with patch.object(team_worker,'load',return_value={'worker':'worker-02'}), \
             patch.object(team_worker,'validate_assignment',side_effect=lambda value:value), \
             patch.object(team_worker,'require_activation'), patch.object(team_worker,'configure') as configure, \
             patch.dict('os.environ',{},clear=True), \
             patch('sys.argv',['team_worker','--run','--assignment','unused','--reviewed-dns']):
            with self.assertRaises(ValueError):team_worker.main()
            configure.assert_not_called()

    def test_portable_configuration_installs_recovery_and_heartbeat(self):
        scheduling=ModuleType('portable.tier1_windows.milestones')
        runner=ModuleType('portable.tier1_windows.runner')
        runner.RUN=Path('data/runs/fixed')
        recovery=ModuleType('portable.tier1_windows.reviewed_dns')
        diagnostic=ModuleType('portable.tier1_windows.heartbeat_diagnostic')
        calls=[]
        recovery.install=lambda value:calls.append(('recovery',value))
        diagnostic.install=lambda value:calls.append(('heartbeat',value))
        modules={'portable.tier1_windows.milestones':scheduling,'portable.tier1_windows.runner':runner,
                 'portable.tier1_windows.reviewed_dns':recovery,'portable.tier1_windows.heartbeat_diagnostic':diagnostic}
        assignment={'worker':'worker-03','assignment_sha256':'same','episode_ids':['owned']}
        with patch.dict('sys.modules',modules),patch.object(team_worker,'require_activation'), \
             patch.object(team_worker,'load',return_value={'assignment_sha256':'same'}), \
             patch.dict('os.environ',{'TIER1_REVIEWED_INTERRUPTION':'cbea17cb2b10e0b7'},clear=True):
            self.assertIs(team_worker.configure(assignment),runner)
        self.assertEqual([name for name,value in calls],['recovery','heartbeat'])

    def test_recovery_sources_parse_without_execution(self):
        root=Path(__file__).resolve().parents[1]
        for name in ('reviewed_interrupt','reviewed_mistral_stream','reviewed_reboot','reviewed_reboot2','reviewed_dns','team_worker'):
            ast.parse((root/'portable/tier1_windows'/f'{name}.py').read_text(encoding='utf-8'))

if __name__=='__main__':unittest.main()
