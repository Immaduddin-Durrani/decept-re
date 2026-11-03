import json
import pytest
from check_pause_resume import publish_pointer

def test_refresh_existing_pointer_keeps_prior_receipt(tmp_path):
    p=tmp_path/'GATE.json';p.write_text('{"old":true}')
    h=tmp_path/'PREVIOUS.json';publish_pointer(p,{'passed':True},h)
    assert json.loads(p.read_bytes())=={'passed':True} and json.loads(h.read_bytes())=={'old':True}
    publish_pointer(p,{'passed':True,'second':True},h)
    assert json.loads(h.read_bytes())=={'old':True} and json.loads(p.read_bytes())['second']

def test_failed_publication_retains_valid_pointer(tmp_path,monkeypatch):
    import os
    p=tmp_path/'GATE.json';p.write_text('{"old":true}')
    def fail(*a):raise PermissionError('fixture')
    monkeypatch.setattr(os,'replace',fail)
    with pytest.raises(PermissionError):publish_pointer(p,{'passed':True},tmp_path/'PREVIOUS.json')
    assert json.loads(p.read_bytes())=={'old':True} and not list(tmp_path.glob('*.tmp'))
