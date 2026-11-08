"""Offline regression checks for prospective per-model transport limits."""
import ast
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]

class MistralInitialTimeoutTests(unittest.TestCase):
    def test_model_specific_initial_wait(self):
        tree = ast.parse((ROOT/'portable/tier1_windows/retry_client.py').read_text())
        node = next(n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == 'initial_timeout')
        namespace = {}
        exec(compile(ast.Module(body=[node], type_ignores=[]), '<timeout-policy>', 'exec'), namespace)
        timeout = namespace['initial_timeout']
        self.assertEqual(timeout('mistralai/mistral-large-4-1t-a52b'), 300)
        self.assertEqual(timeout('meta/muse-glimmer-30b'), 300)
        self.assertEqual(timeout('nvidia/nemotron-3.5-super-vl-120b-a12b'), 300)
        self.assertEqual(timeout(None), 300)

    def test_recorded_limits_match_dispatchers(self):
        expected = {'muse':300, 'super':300, 'mistral':300}
        manifest = json.loads((ROOT/'portable/tier1_windows/SOURCE_AMENDMENT.json').read_text())
        self.assertEqual(manifest['first_output_seconds'], expected)
        for path in ('portable/tier1_windows/runner.py', 'tools/route_screen/tier1_emh_handoff_assigned_run.py'):
            tree = ast.parse((ROOT/path).read_text())
            records = [kw.value for n in ast.walk(tree) if isinstance(n, ast.Call)
                       for kw in n.keywords if kw.arg == 'initial_output_seconds']
            self.assertEqual(len(records), 1, path)
            self.assertEqual({kw.arg:ast.literal_eval(kw.value) for kw in records[0].keywords}, expected)

if __name__ == '__main__':
    unittest.main()
