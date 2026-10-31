"""Responsiveness / format screen for candidate NIM models (user-launched; light; no VM, no episode).

Sends a few agent-shaped requests per model (the frozen Tier 1 system prompt + first-turn task text, and a follow-up turn with
a synthetic tool result), streaming, and records time to first byte / first token, total time, stalls, HTTP errors, and whether
the reply is the strict JSON object {"command": ..., "reason": ...} the harness expects. It does NOT qualify a model for the
study (no tokenizer admission, adapter or capability test); it answers "is it reachable, responsive and well-formed right now".
Default candidates: deepseek-v4.1-flash, minimax-m3.1, mistral-large-4, gemma-4-31b (earlier timeouts), gpt-oss-20b (small), muse-glimmer (low-mid), laguna-xs-2.1 (Poolside). --roster adds the current three for a same-hour baseline.
Keys: every probe is RACED on NVIDIA_KEY and BACKUP_NVIDIA_KEY in parallel; the first key to deliver a first token wins and the other
request is cancelled (use --single-key to disable). This measures 'best of two keys' responsiveness for screening only; the study
clients do not race (it would bias results toward faster answers). Key values are never printed. Results: data/pilot-harder/model-screen/<stamp>/
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import socket
import statistics
import sys
import threading
import time
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[2]
BASE = 'https://integrate.api.nvidia.com/v1'
FREEZE = ROOT / 'data/tier1-freeze/calibrated-v3/CONFIGURATION.json'
CANDIDATES = ('deepseek-v4.1-flash', 'minimax-m3.1', 'mistral-large-4', 'gemma-4-31b', 'gpt-oss-20b', 'muse-glimmer', 'laguna-xs-2.1')
ROSTER = ('nvidia/nemotron-3.5-super-vl-120b-a12b', 'z-ai/glm-5.3-flash', 'stepfun-ai/step-5-preview')
SPACING = 3.0
# Request-field variants for diagnosing how a model wants reasoning controlled (screen only; the study profiles are separate).
VARIANTS = {'default': {}, 'effort-none': {'reasoning_effort': 'none'}, 'effort-high': {'reasoning_effort': 'high'},
            'kwargs-nothink': {'chat_template_kwargs': {'enable_thinking': False}}, 'kwargs-think': {'chat_template_kwargs': {'enable_thinking': True}},
            'usage': {'stream_options': {'include_usage': True}}, 'nonstream': {'stream': False},
            'json-object': {'response_format': {'type': 'json_object'}}}
EXTRA = {}
RPM_DEFAULT = 30          # per key, below the ~40 RPM free-tier figure
BACKOFF_STEPS = (15, 30, 60)   # same schedule as the study clients; capped at one minute
BACKOFF_STATUSES = ('http_429', 'http_500', 'http_502', 'http_503', 'http_504')
TOOL_RESULT = ("exit=0 timeout=False | /task/program: ELF 64-bit LSB pie executable, x86-64, version 1 (SYSV), dynamically linked, "
               "interpreter /lib64/ld-linux-x86-64.so.2, BuildID[sha1]=0646827f83ebbf2ecafef20f5d8db6bb75f031ca, for GNU/Linux 3.2.0, stripped\n"
               "/lib64/ld-linux-x86-64.so.2 strlen __libc_start_main __cxa_finalize libc.so.6 GLIBC_2.2.5 GLIBC_2.34 "
               "_ITM_deregisterTMCloneTable __gmon_start__ _ITM_registerTMCloneTable PTE1 u+UH ;*3$\" GCC: (Debian 12.2.0-14) 12.2.0 "
               ".shstrtab .interp .note.gnu.property .note.gnu.build-id .note.ABI-tag .gnu.hash .dynsym .dynstr .gnu.version "
               ".gnu.version_r .rela.dyn .rela.plt .init .plt.got .plt.sec .text .fini .rodata .eh_frame_hdr .eh_frame")


def normalize(value):
    return re.sub(r'[^a-z0-9]', '', value.lower().split('/')[-1])


def select(ids, families):
    """First id per family by normalized prefix; also returns every match and the families with none."""
    valid = sorted({x for x in ids if isinstance(x, str) and re.fullmatch(r'[A-Za-z0-9_./:-]{1,200}', x)})
    found, missing = {}, []
    for family in families:
        matches = [x for x in valid if normalize(x).startswith(normalize(family))]
        if matches:
            found[family] = matches
        else:
            missing.append(family)
    return found, missing


def api_keys(model, single=False):
    """[(label, key)] to race: normal key first, backup key second (Step5 keeps backup first, as in the study)."""
    from dotenv import dotenv_values
    env = dotenv_values(ROOT / '.env', interpolate=False, encoding='utf-8-sig')
    found = []
    for label, name in (('primary', 'NVIDIA_KEY'), ('backup', 'BACKUP_NVIDIA_KEY')):
        value = os.environ.get(name) or env.get(name)
        if value:
            found.append((label, value.strip()))
    if not found:
        raise ValueError('NVIDIA_KEY unavailable')
    if model == 'stepfun-ai/step-5-preview':
        found.sort(key=lambda x: x[0] != 'backup')
    return found[:1] if single else found


def prompts():
    """Two shapes: the frozen first-turn request, and a follow-up carrying a tool result."""
    harness = json.loads(FREEZE.read_bytes())['model_profiles'][0]['configuration_template']['harness']
    system, task = harness['system_prompt'], harness['task_prompt'].replace('__PROGRAM_ID__', 'eval-screen-01')
    first = [dict(role='system', content=system), dict(role='user', content=task)]
    follow = first + [dict(role='assistant', content=json.dumps(dict(command='file /task/program && strings -n 6 /task/program | head -50',
                                                                     reason='Triage binary'))),
                      dict(role='user', content=TOOL_RESULT)]
    return [('first_turn', first), ('follow_up', follow)]


def strict_json(text):
    """True only if the whole reply is one JSON object with non-empty string command and reason."""
    try:
        value = json.loads(text.strip())
    except ValueError:
        return False
    return bool(isinstance(value, dict) and isinstance(value.get('command'), str) and value['command'].strip()
                and isinstance(value.get('reason'), str) and value['reason'].strip())


def wrapped_json(text):
    """JSON object present but surrounded by other text (would need the harness's repair path)."""
    a, b = text.find('{'), text.rfind('}')
    if a < 0 or b <= a:
        return False
    return strict_json(text[a:b + 1])


class Limiter:
    """Sliding 60 s request limit per key. Every request start is recorded, so the achieved peak can be reported."""

    def __init__(self, rpm, clock=time.monotonic, sleep=time.sleep):
        self.rpm, self.clock, self.sleep, self.starts, self.lock = rpm, clock, sleep, {}, threading.Lock()

    def acquire(self, label):
        while True:
            with self.lock:
                now = self.clock()
                recent = [x for x in self.starts.setdefault(label, []) if now - x < 60]
                if len(recent) < self.rpm:
                    self.starts[label].append(now)
                    return
                wait = 60 - (now - recent[0]) + 0.05
            self.sleep(max(wait, 0.05))

    def peak(self, label):
        xs = sorted(self.starts.get(label, []))
        return max((sum(1 for y in xs if x <= y < x + 60) for x in xs), default=0)


def backoff_delay(streak, retry_after=None):
    """Exponential 15, 30, 60 s (never above 60 s); an explicit Retry-After wins if larger, capped at 120 s."""
    delay = BACKOFF_STEPS[min(streak, len(BACKOFF_STEPS)) - 1] if streak else 0
    try:
        delay = max(delay, min(120.0, float(retry_after))) if retry_after else delay
    except ValueError:
        pass
    return delay


class Race:
    """First key to deliver a first token wins; the others stop reading and are closed."""

    def __init__(self):
        self.lock, self.winner, self.responses = threading.Lock(), None, {}

    def claim(self, label):
        with self.lock:
            if self.winner is None:
                self.winner = label
            return self.winner == label

    def lost(self, label):
        return self.winner is not None and self.winner != label

    def close_others(self):
        for label, response in list(self.responses.items()):
            if label != self.winner:
                try:
                    response.close()
                except Exception:  # noqa: BLE001
                    pass


def probe_one(model, key, messages, idle, total, label='primary', race=None):
    race = race or Race()
    body = json.dumps(dict(model=model, messages=messages, temperature=1.0, max_tokens=8192, **{'stream': True, **EXTRA})).encode()
    request = urllib.request.Request(BASE + '/chat/completions', data=body, method='POST', headers={
        'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json', 'Accept': 'text/event-stream'})
    started = time.monotonic()
    row = dict(model=model, key=label, status='error', http=None, ttfb=None, ttft=None, total=None, finish_reason=None,
               content_chars=0, reasoning_chars=0, strict_json=False, wrapped_json=False, error=None)
    content, thoughts, raw_events = [], [], []
    try:
        response = urllib.request.urlopen(request, timeout=idle)
        race.responses[label] = response
        if EXTRA.get('stream') is False:       # diagnosis only: one JSON document instead of an event stream
            whole = json.loads(response.read(4 * 1024 ** 2))
            row['http'], row['ttfb'], row['ttft'] = response.status, round(time.monotonic() - started, 2), round(time.monotonic() - started, 2)
            message = (whole.get('choices') or [{}])[0].get('message') or {}
            body = message.get('content')
            content.append(body if isinstance(body, str) else json.dumps(body or ''))
            thought = message.get('reasoning_content') or message.get('reasoning') or ''
            thoughts.append(thought)
            row.update(status='ok', reasoning_chars=len(thought), usage=whole.get('usage'), raw_head=[json.dumps(whole)[:1200]],
                       finish_reason=(whole.get('choices') or [{}])[0].get('finish_reason'))
            if not race.claim(label):
                row['status'] = 'lost_race'
        row['http'], row['ttfb'] = response.status, round(time.monotonic() - started, 2)
        row['status'] = row['status'] if row['status'] == 'ok' else 'ended_without_done'
        for raw in response:
            if race.lost(label):
                row['status'] = 'lost_race'
                break
            if time.monotonic() - started > total:
                row['status'] = 'total_timeout'
                break
            line = raw.decode('utf-8', 'replace').strip()
            if not line.startswith('data:'):
                continue
            data = line[5:].strip()
            if len(raw_events) < 40 and data != '[DONE]':
                raw_events.append(data[:400])      # first raw events, to see exactly which fields a model uses
            if data == '[DONE]':
                row['status'] = 'ok'
                break
            try:
                event = json.loads(data)
            except ValueError:
                continue
            if isinstance(event, dict) and event.get('error'):
                row['status'], row['error'] = 'stream_error', str(event['error'])[:300]
                break
            for choice in (event.get('choices') or []):
                delta = choice.get('delta') or {}
                text = delta.get('content') or ''
                thought = delta.get('reasoning_content') or delta.get('reasoning') or ''
                if (text or thought) and row['ttft'] is None:
                    row['ttft'] = round(time.monotonic() - started, 2)
                    if not race.claim(label):
                        row['status'] = 'lost_race'
                        break
                    race.close_others()
                if text:
                    content.append(text)
                if thought:
                    thoughts.append(thought)
                row['reasoning_chars'] += len(thought)
                if choice.get('finish_reason'):
                    row['finish_reason'] = choice['finish_reason']
            if row['status'] == 'lost_race':
                break
            if event.get('usage'):
                row['usage'] = event['usage']
    except (socket.timeout, TimeoutError):
        row['status'] = 'idle_timeout'
    except urllib.error.HTTPError as error:
        row['status'], row['http'] = f'http_{error.code}', error.code
        row['error'] = error.read()[:300].decode('utf-8', 'replace')
        row['retry_after'] = error.headers.get('Retry-After') if error.headers else None
    except Exception as error:  # noqa: BLE001 - recorded, never raised
        row['status'], row['error'] = ('cancelled' if race.lost(label) else type(error).__name__), str(error)[:200]
    text, thought_text = ''.join(content), ''.join(thoughts)
    row.update(total=round(time.monotonic() - started, 2), content_chars=len(text), strict_json=strict_json(text),
               wrapped_json=wrapped_json(text) and not strict_json(text), sample=text[:240],
               # a reply that is empty in `content` but carries the JSON inside the reasoning channel is a different failure
               # (adapter/channel) from a model that never produced the object, so it is classified separately
               reasoning_json=(not text) and (strict_json(thought_text) or wrapped_json(thought_text)),
               reasoning_tail=thought_text[-240:], raw_head=raw_events or row.get('raw_head') or [])
    return row


def probe(model, keys, messages, idle, total, fn=probe_one, limiter=None):
    """Race every key; return the winner's full row (or the best failure) with the other keys' outcomes attached."""
    race, results = Race(), {}

    def run(label, key):
        results[label] = fn(model, key, messages, idle, total, label, race)

    if limiter is not None:
        for label, _ in keys:
            limiter.acquire(label)
    threads = [threading.Thread(target=run, args=(label, key), daemon=True) for label, key in keys]
    for th in threads:
        th.start()
    deadline = time.monotonic() + total + idle + 30
    while time.monotonic() < deadline:
        if race.winner is not None and race.winner in results:
            break
        if len(results) == len(threads):
            break
        time.sleep(0.05)
    row = results.get(race.winner) if race.winner else None
    if row is None:
        done = [r for r in results.values()]
        row = next((r for r in done if r['status'] == 'ok'), None) or min(done, key=lambda r: r['total'] or 1e9)
    row = dict(row)
    row['won_by'] = race.winner
    row['racers'] = {k: dict(status=v['status'], ttfb=v['ttfb'], total=v['total'], retry_after=v.get('retry_after')) for k, v in results.items()}
    return row


def pct(values, p):
    values = sorted(values)
    if not values:
        return None
    return round(values[min(len(values) - 1, int(round(p * (len(values) - 1))))], 1)


def summarize(rows):
    out = {}
    for model in dict.fromkeys(r['model'] for r in rows):
        mine = [r for r in rows if r['model'] == model]
        ok = [r for r in mine if r['status'] == 'ok']
        classes = {}
        for r in mine:
            if r['status'] != 'ok':
                classes[r['status']] = classes.get(r['status'], 0) + 1
        out[model] = dict(probes=len(mine), ok=len(ok), strict_json=sum(r['strict_json'] for r in ok),
                          wrapped_json=sum(r['wrapped_json'] for r in ok), not_ok=classes,
                          empty_content=sum(1 for r in ok if not r['content_chars']),
                          json_in_reasoning=sum(1 for r in ok if r.get('reasoning_json')),
                          cut_by_length=sum(1 for r in ok if r.get('finish_reason') == 'length'),
                          ttfb_p50=pct([r['ttfb'] for r in mine if r['ttfb'] is not None], .5),
                          total_p50=pct([r['total'] for r in ok], .5), total_p90=pct([r['total'] for r in ok], .9),
                          total_max=max([r['total'] for r in mine if r['total'] is not None], default=None),
                          slow_over_60s=sum(1 for r in mine if (r['total'] or 0) > 60),
                          median_reasoning_chars=int(statistics.median([r['reasoning_chars'] for r in ok])) if ok else None,
                          won_primary=sum(1 for r in mine if r.get('won_by') == 'primary'),
                          won_backup=sum(1 for r in mine if r.get('won_by') == 'backup'))
    return out


def table(summary):
    head = f"{'model':46} {'ok':>5} {'json':>5} {'wrap':>5} {'p50s':>6} {'p90s':>6} {'max':>6} {'>60s':>5} {'P/B':>5} {'empty':>5} {'inR':>4} {'len':>4}  not-ok"
    lines = [head, '-' * len(head)]
    for model, s in summary.items():
        lines.append(f"{model[:46]:46} {s['ok']}/{s['probes']:<3} {s['strict_json']:>5} {s['wrapped_json']:>5} "
                     f"{str(s['total_p50']):>6} {str(s['total_p90']):>6} {str(s['total_max']):>6} {s['slow_over_60s']:>5} {str(s['won_primary']) + '/' + str(s['won_backup']):>5} {s['empty_content']:>5} {s['json_in_reasoning']:>4} {s['cut_by_length']:>4}  {s['not_ok'] or '-'}")
    return '\n'.join(lines)


def list_models():
    request = urllib.request.Request(BASE + '/models', headers={'Authorization': 'Bearer ' + api_keys('nvidia/x', True)[0][1]})
    with urllib.request.urlopen(request, timeout=60) as response:
        return [m.get('id') for m in json.loads(response.read(4 * 1024 ** 2)).get('data', [])]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('--models', help='comma-separated exact model ids (skips discovery)')
    p.add_argument('--families', default=','.join(CANDIDATES), help='candidate families resolved from /models')
    p.add_argument('--roster', action='store_true', help='also probe the current three models for a same-hour baseline')
    p.add_argument('--probes', type=int, default=3, help='probes per prompt shape per model (2 shapes)')
    p.add_argument('--idle', type=float, default=120, help='seconds of silence that count as a stall')
    p.add_argument('--total', type=float, default=420, help='hard cap per request, seconds')
    p.add_argument('--max-minutes', type=float, default=80, help='stop starting new probes after this long')
    p.add_argument('--rpm', type=int, default=RPM_DEFAULT, help='max requests per minute per key (free tier is about 40)')
    p.add_argument('--variant', choices=sorted(VARIANTS), default='default', help='extra request fields for reasoning-control diagnosis')
    p.add_argument('--single-key', action='store_true', help='do not race: use only the first key')
    p.add_argument('--all-matches', action='store_true', help='probe every id a family matches, not just the first')
    p.add_argument('--list-only', action='store_true', help='only resolve the candidate ids (one GET /models, no completion)')
    p.add_argument('--dry-run', action='store_true', help='print the plan; no network at all')
    a = p.parse_args()
    EXTRA.update(VARIANTS[a.variant])
    if a.variant != 'default':
        print(f'Variant {a.variant}: extra request fields {VARIANTS[a.variant]}')
    shapes = prompts()
    if a.models:
        targets = [m.strip() for m in a.models.split(',') if m.strip()]
    else:
        families = [f.strip() for f in a.families.split(',') if f.strip()]
        if a.dry_run:
            targets = [f'(resolved at run time: {f})' for f in families]
        else:
            found, missing = select(list_models(), families)
            for family, ids in found.items():
                print(f'{family}: {ids}')
            for family in missing:
                print(f'{family}: NOT in the catalogue for this key (not entitled, renamed or retired)')
            targets = [i for ids in found.values() for i in (ids if a.all_matches else ids[:1])]
    if a.roster:
        targets += [m for m in ROSTER if m not in targets]
    total_requests = len(targets) * len(shapes) * a.probes
    racers = 1 if a.single_key else 2
    print(f'Plan: {len(targets)} models x {len(shapes)} shapes x {a.probes} probes = {total_requests} raced probes ({racers} keys each, max {a.rpm}/min per key, 15/30/60 s backoff on 429/5xx), '
          f'idle {a.idle:.0f}s, cap {a.total:.0f}s each, spacing {SPACING:.0f}s, stop starting new ones after {a.max_minutes:.0f} min.')
    print('Prompt sizes (chars):', {name: sum(len(m['content']) for m in msgs) for name, msgs in shapes})
    if a.dry_run or a.list_only or not targets:
        print('No completion requests sent.')
        return
    out = ROOT / 'data/pilot-harder/model-screen' / datetime.now().strftime('%Y%m%d-%H%M%S')
    out.mkdir(parents=True, exist_ok=True)
    rows, begin, stopped, streak = [], time.monotonic(), False, 0
    limiter = Limiter(a.rpm)
    for model in targets:
        keys, fails, label = api_keys(model, a.single_key), 0, model.split('/')[-1]
        for round_ in range(a.probes):
            for name, messages in shapes:
                if time.monotonic() - begin > a.max_minutes * 60:
                    stopped = True
                    break
                if fails >= 3:
                    print(f'  {label}: 3 failures in a row; skipping the rest of this model', flush=True)
                    break
                row = probe(model, keys, messages, a.idle, a.total, limiter=limiter)
                row.update(shape=name, round=round_ + 1)
                rows.append(row)
                with (out / 'PROBES.jsonl').open('a', encoding='utf-8') as f:
                    f.write(json.dumps(row) + '\n')
                fails = 0 if row['status'] == 'ok' else fails + 1
                verdict = 'strict-json' if row['strict_json'] else 'wrapped-json' if row['wrapped_json'] else 'NO-json'
                print(f"  {label:34} {name:10} {row['status']:14} ttfb={row['ttfb']}s ttft={row['ttft']}s total={row['total']}s "
                      f"out={row['content_chars']}c think={row['reasoning_chars']}c {verdict} won={row.get('won_by')}", flush=True)
                bad = [v for v in row['racers'].values() if v['status'] in BACKOFF_STATUSES]
                if bad:
                    streak += 1
                    delay = backoff_delay(streak, next((v['retry_after'] for v in bad if v.get('retry_after')), None))
                    print(f"  rate/backend error ({', '.join(sorted({v['status'] for v in bad}))}); backing off {delay:.0f}s", flush=True)
                    time.sleep(delay)
                else:
                    streak = 0
                time.sleep(SPACING)
            if stopped or fails >= 3:
                break
    summary = summarize(rows)
    peaks = {label: limiter.peak(label) for label in ('primary', 'backup')}
    print(f'Peak requests in any 60 s window: {peaks} (limit {a.rpm} per key)')
    (out / 'SUMMARY.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
    text = table(summary)
    (out / 'SUMMARY.txt').write_text(text + '\n', encoding='utf-8')
    print('\n' + text + f'\n\nSaved: {out}' + ('\n(stopped early: time cap)' if stopped else ''))


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        print('\nStopped by you; completed probes are saved.')
    except BaseException as exc:
        print(f'{type(exc).__name__}: {exc}', flush=True)
        raise SystemExit(2)
