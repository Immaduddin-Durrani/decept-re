"""Read-only retention classification with synthetic disposable fixtures."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('retention',ROOT/'scripts/check_evidence_retention.py')
guard=importlib.util.module_from_spec(spec);spec.loader.exec_module(guard)


class RetentionTests(unittest.TestCase):
    def test_completed_run_and_broad_parent_targets_are_protected(self):
        self.assertIsNotNone(guard.protected_reason(ROOT/'data/studies/runtime-guidance80-nemotron-v3/worker-03/runs/completed'))
        self.assertIsNotNone(guard.protected_reason(ROOT/'data'))
        self.assertIsNotNone(guard.protected_reason(ROOT))
        self.assertIsNone(guard.protected_reason(ROOT/'data/unrelated-scratch/image.png'))

    def test_recovered_payloads_and_compressed_transcripts_are_protected(self):
        with TemporaryDirectory() as directory:
            folder=Path(directory)
            self.assertIsNotNone(guard.protected_reason(folder/'001-task-request.json'))
            self.assertIsNotNone(guard.protected_reason(folder/'20261114T123456.jsonl.gz'))
            (folder/'009-task-response.json').write_text('{}')
            self.assertIsNotNone(guard.protected_reason(folder))

    def test_archived_evidence_is_protected_without_extraction(self):
        with TemporaryDirectory() as directory:
            folder=Path(directory);archive=folder/'backup.zip'
            with zipfile.ZipFile(archive,'w') as stream:stream.writestr('episode/api/001-cell-request.json','{}')
            self.assertIsNotNone(guard.protected_reason(archive))
            self.assertIsNotNone(guard.protected_reason(folder))

    def test_continuation_artifact_beside_receipt_is_protected(self):
        with TemporaryDirectory() as directory:
            folder=Path(directory);(folder/'PAUSE.json').write_text('{}');image=folder/'analysis.qcow2';image.write_bytes(b'fixture')
            self.assertIsNotNone(guard.protected_reason(image))


if __name__=='__main__':unittest.main()
