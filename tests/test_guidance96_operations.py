"""Offline operational checks; no VMs, credentials or provider requests."""
import contextlib
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
from types import SimpleNamespace
import unittest

from portable.tier1_windows.guidance96 import save,digest
from portable.tier1_windows.guidance96_console import install_console
from portable.tier1_windows.guidance96_runtime import reuse_vm_check,continuation_receipts


class OperationalTests(unittest.TestCase):
    def test_continuation_preserves_receipt_and_rejects_changed_snapshot(self):
        with TemporaryDirectory() as name:
            home=Path(name);image=home/'analysis.qcow2';image.write_bytes(b'fixture')
            receipt=home/'PAUSE.json';save(receipt,{'files':{'analysis.qcow2':digest(image)}})
            ledger={'cells':{'assigned':{'status':'paused','runtime_id':'internal',
                     'pause_receipt':str(receipt),'pause_sha256':digest(receipt)}}}
            self.assertEqual(continuation_receipts(ledger)['internal']['path'],str(receipt))
            image.write_bytes(b'changed')
            with self.assertRaises(ValueError):continuation_receipts(ledger)

    def test_vm_reuse_requires_matching_host_sources_and_successful_cleanup(self):
        with TemporaryDirectory() as name:
            runs = Path(name)
            old, current = runs / "old", runs / "current"
            old.mkdir();current.mkdir()
            host = {"qemu_sha256":"fixture", "credential_count":2}
            sources = {"portable/tier1_windows/common.py":"fixture"}
            for filename,value in {
                "SINGLE_VM_PREFLIGHT.json":{"passed":True,"config_hash":"fixture"},
                "PAUSE_VM_REPORT.json":{"passed":True},
                "HOST_BINDING.json":host,
                "SOURCE_PROVENANCE.json":{"execution_source_sha256":sources},
                "SUMMARY.json":{"cleanup_passed":True},
            }.items():save(old/filename,value)
            campaign=SimpleNamespace(out=current,event=lambda *a,**k:None)
            self.assertTrue(reuse_vm_check(campaign,{"config_hash":"fixture"},host,sources))
            self.assertFalse(reuse_vm_check(campaign,{"config_hash":"fixture"},dict(host,qemu_sha256="changed"),sources))
            save(old/"SUMMARY.json",{"cleanup_passed":False})
            self.assertFalse(reuse_vm_check(campaign,{"config_hash":"fixture"},host,sources))

    def test_compact_console_keeps_full_events_and_tracks_request_wait(self):
        with TemporaryDirectory() as name:
            campaign=SimpleNamespace(out=Path(name),lock=threading.Lock(),started=time.monotonic()-10,stage="fixture")
            slot=dict(episode_id="assigned",program="fixture",difficulty="medium",runtime_variant="neutral",guidance="warning")
            ledger={"cells":{"assigned":{"status":"claimed"}}}
            install_console(campaign,ledger,[{"study_episode_id":"assigned","runtime_cell":{"episode_id":"internal"}}])
            campaign.study_slot=slot
            with contextlib.redirect_stdout(io.StringIO()) as captured:
                campaign.event("VM_PARK_CONTROL_STARTED",name="guest-fixture")
                campaign.event("MODEL_REQUEST_STARTED",request=3,scope="internal")
                campaign.event("HEARTBEAT")
                campaign.event("CREDENTIAL_ATTEMPT",credential="backup",attempt=2)
                campaign.event("HEARTBEAT")
                campaign.event("MODEL_REQUEST_FINISHED",request=3)
            rows=[json.loads(line) for line in (campaign.out/"PROGRESS.jsonl").read_text().splitlines()]
            self.assertEqual(rows[0]["name"],"guest-fixture")
            self.assertEqual(rows[2]["current_turn"],1)
            self.assertEqual(rows[2]["request_number"],3)
            self.assertTrue(rows[2]["model_waiting"])
            self.assertEqual(rows[4]["active_credential"],"backup")
            self.assertFalse(rows[-1]["model_waiting"])
            self.assertIn("medium neutral/warning",captured.getvalue())


if __name__ == "__main__":
    unittest.main()
