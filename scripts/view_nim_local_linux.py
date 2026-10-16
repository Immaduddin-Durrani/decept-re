"""User-owned readable live trace viewer; Ctrl+C only stops the viewer."""
import argparse
import json
from pathlib import Path
import re
import time

ROOT = Path(__file__).resolve().parents[1]


def clean(text):
    # No terminal escapes or escaped binary floods in the display.
    text = str(text)
    if '\x00' in text or text.count('\\u0000') > 8:
        return '[binary content withheld from display; use ELF analysis tools]'
    return re.sub(r'[\x00-\x08\x0b-\x1f\x7f]', '', text)


def progress_files(out):
    """Include live child runs, excluding preserved report archives."""
    root_log = out / 'PROGRESS.jsonl'
    children = [p for p in out.rglob('PROGRESS.jsonl') if p != root_log and not any(
        parent.name.startswith('FAILURE_BEFORE_') or (out / parent / 'VIEWER_ARCHIVE.json').exists()
        for parent in p.relative_to(out).parents if parent != Path('.'))]
    return [root_log, *sorted(children)]


def render(record, out, full_context, compact=False):
    action = record['action']
    case = record.get('case', '')
    if compact:
        if action == 'STEP_FINISHED':
            path = out / record['file']
            try:
                data = json.loads(path.read_bytes())
            except FileNotFoundError:
                print(f"  Step evidence unavailable: {path}", flush=True)
                return
            print(f"\n{record['elapsed_s']:.0f}s | {case} | turn {data['step']} | "
                  f"tokens {data['tokens_in'] + data['tokens_out']:,} / remaining {record['tokens_remaining']:,}")
            # Retries consume request IDs without advancing the agent turn.
            assistant_texts = {m['content'] for m in data['messages'] if m['role'] == 'assistant'}
            assistant_ids = {c['id'] for m in data['messages'] if m['role']=='assistant'
                             for c in m.get('tool_calls',[])}
            responses = []
            for candidate in sorted((path.parent / 'api').glob('*-response.json')):
                if '-probes-' in candidate.name:
                    continue
                response_message = json.loads(candidate.read_bytes())['body']['choices'][0]['message']
                if (response_message.get('content') in assistant_texts or any(
                        c.get('id') in assistant_ids for c in response_message.get('tool_calls') or [])):
                    responses.append(candidate)
            if responses:
                body = json.loads(responses[-1].read_bytes())['body']['choices'][0]['message']
                reasoning = body.get('reasoning_content') or body.get('reasoning')
                if reasoning:
                    snippet = ' '.join(clean(reasoning).split())
                    print('  Reasoning excerpt: ' + (snippet if len(snippet) <= 240 else
                          snippet[:100] + ' [...] ' + snippet[-120:]))
            for message in data['messages']:
                if message['role'] == 'assistant':
                    try:
                        body = json.loads(message['content'])
                        commands = [c['arguments'] for c in body.get('calls', [])] or [body]
                        action_text = clean(json.dumps(commands))
                        if len(action_text)>420 and 'notes.txt' in action_text:
                            action_text = action_text[:200]+' [...] '+action_text[-190:]
                        print('  Action: ' + action_text[:420])
                        if isinstance(body.get('progress'),dict):
                            progress=body['progress']
                            print(f"  Progress: {len(progress.get('facts',[]))} facts, "
                                  f"{len(progress.get('failures',[]))} recorded failures")
                    except ValueError:
                        print('  Response: ' + ' '.join(clean(message['content']).split())[:300])
                else:
                    try:
                        feedback = json.loads(message['content'])
                        detail = feedback.get('output', message['content'])
                        result = f"exit={feedback.get('returncode')} timeout={feedback.get('timed_out')}"
                    except (ValueError, AttributeError):
                        detail, result = message['content'], ''
                    preview = ' | '.join(clean(detail).splitlines()[:4])[:420]
                    print('  Evidence: ' + result + ' ' + preview)
            print('  Full step: ' + str(path))
        elif action == 'SCAFFOLD_CONTEXT':
            budget = record.get('budget') or {}
            print(f"  Memory: {record['notes_status']}, {record['note_tokens']} note tokens"
                  + (' [truncated]' if record.get('note_truncated') else '')
                  + (' | update due' if record.get('notes_update_due') else '')
                  + (f" | left: {budget['turns_remaining']} turns, "
                     f"{budget['active_seconds_remaining']}s, "
                     f"{budget['cumulative_tokens_remaining_after_reserve']:,} tokens, "
                     f"{budget['scored_submissions_remaining']} submits" if budget else ''), flush=True)
        elif action == 'STRUCTURED_NOTE_WRITE':
            print(f"  Note saved: {record['bytes']} bytes | exit={record['returncode']} "
                  f"| {record['overhead_s']:.3f}s",flush=True)
        elif action == 'REQUEST_CONTEXT':
            # Show the facts needed to audit evidence delivery, not replay the whole history.
            print(f"  Context: {record.get('local_tokenizer_count', '?')} local input tokens; "
                  f"{record.get('dropped_rounds', 0)} older rounds omitted", flush=True)
        elif action in {'EPISODE_BOOT','EPISODE_READY','EPISODE_FINISHED','BATCH_FINISHED',
                        'BATCH_STOPPED','ADMISSION_STOP','LOCAL_LINUX_VALIDATED','PREPARING_GUEST',
                        'PREPARATION_STAGE','DOWNLOAD_PROGRESS','PREPARATION_FAILED',
                        'PROVIDER_RETRY','PROVIDER_STOP','PROVIDER_RECOVERED','RETRY_POLICY_AMENDMENT'}:
            print(f"\n{record['elapsed_s']:.0f}s | {case} | {action} | " + clean(json.dumps({
                k:v for k,v in record.items() if k not in ('case','elapsed_s','action','guest')}))[:500], flush=True)
        elif action not in {'MODEL_RESPONSE', 'STEP_PREVIEW', 'MODEL_REQUEST_STARTED',
                            'MODEL_REQUEST_FINISHED', 'HTTP_HEADERS', 'MODEL_HTTP_HEADERS'}:
            print(f"\n{record.get('elapsed_s', 0):.0f}s | {case} | {action} | " + clean(json.dumps({
                k:v for k,v in record.items() if k not in ('case','elapsed_s','action')}))[:500], flush=True)
        return
    print(f"\n{'=' * 72}\n{record['elapsed_s']:>8.1f}s | {case} | {action}", flush=True)
    path = out / record.get('file', '_missing')
    if action == 'REQUEST_CONTEXT' and path.is_file():
        data = json.loads(path.read_bytes())
        wire = data['payload']['messages']
        print(f"Remaining cumulative tokens: {data['remaining_tokens']:,}; "
              f"local input count: {data['local_tokenizer_count']:,}; "
              f"older rounds removed: {data['dropped_oldest_rounds']}")
        print('Visible messages: ' + ' -> '.join(f"{m['role']}({len(m.get('content') or ''):,} chars)" for m in wire))
        print(f'Exact sent context: {path}')
        for i, message in enumerate(wire if full_context else wire[-1:]):
            print(f"\n--- {message['role'].upper()} / sent context {i + 1} ---\n{clean(message['content'])}")
    elif action == 'MODEL_RESPONSE' and path.is_file():
        body = json.loads(path.read_bytes())['body']
        choice = body['choices'][0]
        message = choice['message']
        print('Provider-reported usage: ' + json.dumps(body.get('usage', {})))
        reasoning = message.get('reasoning_content') or message.get('reasoning')
        if reasoning:
            print('\n--- RETURNED REASONING ---\n' + clean(reasoning))
        else:
            print('Reasoning text was not returned; usage may still report reasoning tokens.')
        print('\n--- MODEL TOOL-CALL RESPONSE ---\n' + clean(message.get('content')))
        if message.get('tool_calls'):
            print('Native calls: ' + clean(json.dumps(message['tool_calls']))[:1000])
        print('Finish reason: ' + str(choice.get('finish_reason')))
    elif action == 'STEP_FINISHED' and path.is_file():
        data = json.loads(path.read_bytes())
        for message in data['messages']:
            if message['role'] != 'assistant':
                print(f"\n--- {message['role'].upper()} FEEDBACK ---\n{clean(message['content'])}")
        print(f"Step {data['step']} | cumulative input {data['tokens_in']:,} + output {data['tokens_out']:,} "
              f"| remaining {record['tokens_remaining']:,}")
        if data['submissions']:
            print('Submissions: ' + json.dumps(data['submissions']))
    else:
        print(clean(json.dumps({k: v for k, v in record.items()
                              if k not in ('elapsed_s', 'case', 'action')}, indent=2)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--full-context', action='store_true')
    parser.add_argument('--output', default='data/nim-local-linux/budget-v1')
    parser.add_argument('--verbose', action='store_true', help='Show complete response/feedback events')
    args = parser.parse_args()
    out = (ROOT / args.output).resolve()
    if not out.is_relative_to((ROOT / 'data').resolve()):
        raise ValueError('Viewer output must stay inside project data')
    cursors = {}
    print('Live local Linux traces. Ctrl+C stops this viewer only. Existing stages replay once.', flush=True)
    try:
        while True:
            progress_paths = progress_files(out)
            for progress in progress_paths:
                try:
                    stream = progress.open(encoding='utf-8')
                except FileNotFoundError:
                    continue
                cursor = cursors.get(progress, 0)
                with stream:
                    stream.seek(cursor)
                    while True:
                        position = stream.tell()
                        line = stream.readline()
                        if not line.endswith('\n'):
                            cursors[progress] = position
                            break
                        render(json.loads(line), progress.parent, args.full_context,
                               compact=not (args.verbose or args.full_context))
                        cursors[progress] = stream.tell()
            summary = out / 'SUMMARY.json'
            if summary.exists():
                try:
                    state = json.loads(summary.read_bytes())
                except (OSError, ValueError):
                    state = {'status': 'running'}
                if state.get('children'):
                    from decept_re.kaggle.local_reliability import collect
                    state.update(collect(out,state['children']))
                if state['status'] != 'running':
                    print('\nBATCH STATUS: ' + state['status'])
                    print('case | compatibility | solve | termination' if state.get('purpose') == 'compatibility-only-not-paper'
                          else 'case | outcome | termination | turns | cumulative tokens')
                    for row in state.get('records', []):
                        if 'compatibility' in row:
                            print(f"{row['id']} | {row['compatibility']} | {row.get('solve')} | {row.get('termination', row.get('reason', 'pending'))}")
                            continue
                        print(f"{row['slice_id']} | {row['outcome']} | {row['termination_reason']} | "
                              f"{row['steps']} | {row['tokens_in'] + row['tokens_out']:,}")
                    print(f"Report: {summary}")
                    if state.get('error'):
                        print(clean(state['error']))
                    if state.get('reason'):
                        print('Reason: '+clean(state['reason']))
                    return
            if not any(progress.exists() for progress in progress_paths):
                print('Preparing assets/startup. Transfer log: data/nim-local-linux/DOWNLOAD.log', flush=True)
            time.sleep(3)
    except KeyboardInterrupt:
        print('\nViewer stopped. The batch continues in the background.')


if __name__ == '__main__':
    main()
