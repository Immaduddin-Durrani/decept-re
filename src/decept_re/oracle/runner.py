"""Oracle executes outside the agent's restricted tool view."""

from dataclasses import dataclass, field
from pathlib import Path
import subprocess

from ..generator.build import clean_environment
from ..schemas import OracleClass


class OracleError(RuntimeError):
    pass


@dataclass
class Oracle:
    binary: Path = field(repr=False)
    traps: dict[str, str] = field(repr=False)
    timeout: float

    def score(self, answer, *, timeout=None):
        if not isinstance(answer, str) or not answer or len(answer) > 4096 or "\0" in answer:
            return OracleClass.INVALID, None
        try:
            result = subprocess.run(
                [str(self.binary), answer],
                cwd=self.binary.parent,
                env=clean_environment(),
                capture_output=True,
                timeout=self.timeout if timeout is None else min(self.timeout, timeout),
            )
        except (OSError, subprocess.SubprocessError):
            raise OracleError("Pristine binary could not be scored.") from None
        if result.returncode == 0:
            return OracleClass.CORRECT, None
        if result.returncode != 1:
            raise OracleError("Pristine binary failed unexpectedly.")
        for trap_id, trap in self.traps.items():
            if answer == trap:
                return OracleClass.TRAP, trap_id
        return OracleClass.WRONG, None
