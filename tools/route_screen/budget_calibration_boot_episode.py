"""Original model/interface bridge, distinct prospective host boot identity."""
from pathlib import Path
import candidate_integration as base
import budget_calibration_connection_episode as parent
from budget_calibration_connection_episode import (configuration_for, make_client,
    exposure_observer, run_study_episode, persist_episode)


def adapter_identity(record):
    from decept_re.study_v2 import identity
    folder = Path(__file__).parent
    return identity(dict(version='tcg-cold-apic-retry-v1', parent=parent.adapter_identity(record),
        source_sha256={name:base.SHA(folder/name) for name in [
            'budget_calibration_boot_episode.py', 'tcg_boot_retry.py', 'sequential_vm_boot_retry.py']}))
