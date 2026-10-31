import nim_candidate_screen as screen


def test_select_resolves_prefixes_and_reports_missing():
    ids = ['deepseek-ai/deepseek-v4.1-flash', 'deepseek-ai/deepseek-v4.1-pro', 'minimaxai/minimax-m3.1', 'meta/llama-3.1-8b']
    found, missing = screen.select(ids, ['deepseek-v4.1-flash', 'minimax-m3.1', 'mistral-large-4'])
    assert found == {'deepseek-v4.1-flash': ['deepseek-ai/deepseek-v4.1-flash'], 'minimax-m3.1': ['minimaxai/minimax-m3.1']}
    assert missing == ['mistral-large-4']


def test_json_classification_is_strict_but_notes_wrapped_replies():
    good = '{"command": "file /task/program", "reason": "triage"}'
    assert screen.strict_json(good) and not screen.wrapped_json('plain text')
    assert not screen.strict_json('Sure: ' + good) and screen.wrapped_json('Sure: ' + good)
    assert not screen.strict_json('{"command": "", "reason": "x"}') and not screen.strict_json('{"command": 1, "reason": "x"}')
    assert not screen.strict_json('') and not screen.strict_json('[1]')


def test_prompts_are_the_frozen_shapes_without_a_tier_hint():
    shapes = dict(screen.prompts())
    assert [m['role'] for m in shapes['first_turn']] == ['system', 'user']
    assert [m['role'] for m in shapes['follow_up']] == ['system', 'user', 'assistant', 'user']
    text = ' '.join(m['content'] for m in shapes['first_turn'])
    assert 'eval-screen-01' in text and '__PROGRAM_ID__' not in text


def test_summary_counts_stalls_slow_probes_and_percentiles():
    base = dict(http=200, ttfb=1.0, ttft=2.0, finish_reason='stop', content_chars=50, reasoning_chars=10, wrapped_json=False)
    rows = [dict(base, model='m/a', status='ok', total=t, strict_json=True) for t in (5, 10, 20, 70)]
    rows.append(dict(base, model='m/a', status='idle_timeout', total=121, strict_json=False))
    s = screen.summarize(rows)['m/a']
    assert s['probes'] == 5 and s['ok'] == 4 and s['strict_json'] == 4 and s['not_ok'] == {'idle_timeout': 1}
    assert s['slow_over_60s'] == 2 and s['total_max'] == 121 and s['total_p50'] in (10, 20)
    assert 'm/a' in screen.table({'m/a': s})


def test_race_returns_the_first_key_to_answer_and_cancels_the_other():
    import time
    seen = {}

    def fake(model, key, messages, idle, total, label, race):
        time.sleep(0.05 if label == 'backup' else 0.4)         # backup answers first
        won = race.claim(label)
        seen[label] = won
        return dict(model=model, key=label, status='ok' if won else 'lost_race', ttfb=0.1, total=0.2, strict_json=won, wrapped_json=False,
                    reasoning_chars=0, content_chars=5)

    row = screen.probe('m/a', [('primary', 'k1'), ('backup', 'k2')], [], 5, 5, fn=fake)
    assert row['won_by'] == 'backup' and row['status'] == 'ok' and row['key'] == 'backup'
    assert set(row['racers']) <= {'primary', 'backup'} and seen['backup'] is True


def test_race_with_both_failing_reports_no_winner_and_both_outcomes():
    def fake(model, key, messages, idle, total, label, race):
        return dict(model=model, key=label, status='idle_timeout', ttfb=None, total=1.0 if label == 'primary' else 2.0, strict_json=False,
                    wrapped_json=False, reasoning_chars=0, content_chars=0)

    row = screen.probe('m/a', [('primary', 'k1'), ('backup', 'k2')], [], 5, 5, fn=fake)
    assert row['won_by'] is None and row['status'] == 'idle_timeout' and set(row['racers']) == {'primary', 'backup'}
    summary = screen.summarize([dict(row, ttfb=None)])['m/a']
    assert summary['won_primary'] == 0 and summary['won_backup'] == 0 and 'P/B' in screen.table({'m/a': summary})


def test_limiter_never_exceeds_the_per_minute_limit_and_reports_the_peak():
    now = [0.0]
    slept = []

    def sleep(s):
        slept.append(s)
        now[0] += s

    lim = screen.Limiter(3, clock=lambda: now[0], sleep=sleep)
    for _ in range(10):
        lim.acquire('primary')
        now[0] += 1.0                      # each request takes one second of wall time
    assert lim.peak('primary') <= 3 and slept and max(slept) <= 61
    assert lim.peak('backup') == 0


def test_backoff_is_exponential_to_one_minute_and_honours_retry_after():
    assert [screen.backoff_delay(n) for n in (0, 1, 2, 3, 4, 9)] == [0, 15, 30, 60, 60, 60]
    assert screen.backoff_delay(1, '45') == 45 and screen.backoff_delay(3, '200') == 120 and screen.backoff_delay(2, 'soon') == 30


def test_summary_separates_empty_content_json_in_reasoning_and_length_cuts():
    base = dict(model='m/a', status='ok', http=200, ttfb=1.0, ttft=2.0, total=9, strict_json=False, wrapped_json=False, reasoning_chars=900)
    rows = [dict(base, content_chars=0, finish_reason='length', reasoning_json=False),
            dict(base, content_chars=0, finish_reason='stop', reasoning_json=True),
            dict(base, content_chars=40, finish_reason='stop', strict_json=True, reasoning_json=False)]
    s = screen.summarize(rows)['m/a']
    assert (s['empty_content'], s['json_in_reasoning'], s['cut_by_length'], s['strict_json']) == (2, 1, 1, 1)
    assert 'inR' in screen.table({'m/a': s})


def test_probe_rows_are_json_serializable_including_raw_head():
    import io, json, urllib.request
    stream = io.BytesIO(b'data: {"choices":[{"delta":{"content":"{}"}}]}\n\ndata: [DONE]\n\n')
    stream.status = 200
    real = urllib.request.urlopen
    urllib.request.urlopen = lambda *a, **k: stream
    try:
        row = screen.probe_one('m/a', 'k', [], 5, 5)
    finally:
        urllib.request.urlopen = real
    assert json.dumps(row) and row['raw_head'] and row['status'] == 'ok'


def test_nonstream_variant_reads_content_and_reasoning_from_one_document():
    import io, json, urllib.request
    doc = {'choices': [{'message': {'content': '{"command": "ls", "reason": "x"}', 'reasoning_content': 'think'}, 'finish_reason': 'stop'}],
           'usage': {'completion_tokens': 40}}
    body = io.BytesIO(json.dumps(doc).encode())
    body.status = 200
    real, screen.EXTRA['stream'] = urllib.request.urlopen, False
    urllib.request.urlopen = lambda *a, **k: body
    try:
        row = screen.probe_one('m/a', 'k', [], 5, 5)
    finally:
        urllib.request.urlopen = real
        screen.EXTRA.pop('stream')
    assert row['status'] == 'ok' and row['strict_json'] and row['reasoning_chars'] == 5 and row['raw_head'] and json.dumps(row)
