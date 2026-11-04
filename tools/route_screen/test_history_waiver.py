import pytest
import resume_with_history_waiver as wrapper
MAX_AGE=24*3600

def original(configuration):
    if configuration['age']>MAX_AGE:raise ValueError('expired')
    if not configuration['valid_hashes']:raise ValueError('bad evidence')
    return dict(passed=True,original_receipt=True)

def test_override_only_freshness_and_marks_current_qualification_incomplete():
    f=wrapper.waiver_validator(original)
    result=f(dict(age=26*3600,valid_hashes=True))
    assert result['original_receipt'] and result['history_qualification_waived'] and result['qualification_current'] is False
    assert MAX_AGE==24*3600
    with pytest.raises(ValueError):f(dict(age=49*3600,valid_hashes=True))
    with pytest.raises(ValueError):f(dict(age=26*3600,valid_hashes=False))
