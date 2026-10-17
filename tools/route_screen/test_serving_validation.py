"""Offline request accounting; no API or VM calls."""

import copy
from pathlib import Path
import sys
from types import SimpleNamespace
import pytest

sys.path.insert(0, str(Path(__file__).parent))
import serving_validation as s

s.imports(Path("D:/Orca/home/workspaces/Project/Comsec-Project"), Path("D:/Comsec/Project"))


@pytest.mark.parametrize("mode", ["success", "unknown", "unsent"])
def test_request_is_durably_reserved_before_send(mode):
    ledger = dict(requests=0, tokens=0, reasoning=0, unknown_usage_reserved=0)
    saved = []

    class Dummy:
        def complete(self, *args, **kw):
            assert ledger["requests"] == 1 and ledger["unknown_usage_reserved"] == 16384
            assert saved[-1]["pending_request"]["sequence"] == 1
            if mode == "unsent":
                raise ValueError("pre-send guard")
            self.sequence += 1
            if mode == "unknown":
                raise TimeoutError("sent but usage unknown")
            self.total_tokens += 100
            self.reasoning_tokens += 10
            return "ok"

    cls = s.accounted_client_class(
        Dummy,
        ledger,
        dict(max_requests=2, max_api_tokens=40000),
        lambda: saved.append(copy.deepcopy(ledger)),
    )
    c = cls()
    c.sequence = c.total_tokens = c.reasoning_tokens = c.pending_unknown_usage_reserved = (
        c.scope_unknown_reserved
    ) = 0
    c.model = SimpleNamespace(max_context=16384, model_id="test")
    if mode == "success":
        assert c.complete() == "ok"
    else:
        with pytest.raises((ValueError, TimeoutError)):
            c.complete()
    assert "pending_request" not in ledger
    assert ledger["requests"] == (0 if mode == "unsent" else 1)
    assert ledger["unknown_usage_reserved"] == (16384 if mode == "unknown" else 0)
    assert ledger["tokens"] == (100 if mode == "success" else 0)
    assert ledger["reasoning"] == (10 if mode == "success" else 0)


@pytest.mark.parametrize("requests,tokens,unknown", [(2, 0, 0), (0, 30000, 0), (0, 0, 30000)])
def test_no_call_when_full_unknown_reservation_or_request_slot_missing(requests, tokens, unknown):
    from decept_re.llm.local import AdapterStop

    class Dummy:
        def complete(self, *a, **kw):
            pytest.fail("Must not send")

    ledger = dict(requests=requests, tokens=tokens, unknown_usage_reserved=unknown, reasoning=0)
    cls = s.accounted_client_class(
        Dummy, ledger, dict(max_requests=2, max_api_tokens=40000), lambda: None
    )
    c = cls()
    c.model = SimpleNamespace(max_context=16384)
    with pytest.raises(AdapterStop):
        c.complete()
