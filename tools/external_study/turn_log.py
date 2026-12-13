"""Readable per-turn record of one episode, built from the retained evidence (which is never modified). Standard library only.

An episode paused and resumed has one folder per segment, oldest first; the result and transcript belong to the last one.
completeness(folders, run_folder) -> list of problems (empty = every request has a retained outcome, result and transcript exist).
export(folders, run_folder, out_file, meta) -> writes TURNS markdown: prompts once, then for every request what was new in
the prompt, the model's reasoning and reply, usage and timing; commands and tool output appear as the next request's new messages.
The exact full prompt of every request stays in <episode>/api/NNN-*-request.json (named in the log).
"""
import gzip
import json
from pathlib import Path


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def transcript_messages(episode, run):
    result = episode / 'RESULT_V2.json'
    if not result.exists():
        return None, []
    data = load(result)
    path = run / data['execution']['transcript_path']
    if not path.exists():
        return data, []
    with gzip.open(path, 'rt', encoding='utf-8') as stream:
        return data, [json.loads(line) for line in stream if line.strip()]


def requests_of(episode):
    return sorted((episode / 'api').glob('*-request.json'))


def completeness(folders, run):
    folders, run = [Path(f) for f in folders], Path(run)
    episode = folders[-1]
    problems = []
    requests = [r for folder in folders for r in requests_of(folder)]
    if not requests:
        problems.append('no model request was saved')
    for request in requests:
        stem = request.name[:-len('-request.json')]
        if not any((request.parent / f'{stem}-{kind}.json').exists() for kind in ('response', 'error', 'stream', 'transport')):
            problems.append(f'{request.name}: no response, error, stream or transport record')
    for name in ('RESULT_V2.json', 'EPISODE_CONFIGURATION.json', 'STEP_INDEX.jsonl'):
        if not (episode / name).exists():
            problems.append(f'{name} missing')
    data, messages = transcript_messages(episode, run)
    if data is not None and not messages:
        problems.append('transcript missing or empty')
    return problems


def block(title, text):
    text = text if isinstance(text, str) else json.dumps(text, indent=2, ensure_ascii=False)
    fence = '````' if '```' in text else '```'
    return f'**{title}**\n\n{fence}\n{text}\n{fence}\n'


def export(folders, run, out_file, meta):
    folders, run, out_file = [Path(f) for f in folders], Path(run), Path(out_file)
    episode = folders[-1]
    lines = [f"# {meta.get('slot')} {meta.get('program')} ({meta.get('tier')}) - {meta.get('eval_id')}",
             'Evidence folders: ' + ', '.join(f'`{f}`' for f in folders), '']
    shown = set()
    for number, (folder, request) in enumerate(((f, r) for f in folders for r in requests_of(f)), 1):
        stem = request.name[:-len('-request.json')]
        messages = load(request).get('payload', {}).get('messages', [])
        lines.append(f'\n## Request {number}  (`{request}` holds the exact full prompt: {len(messages)} messages)')
        repeated = 0
        for message in messages:
            if message.get('role') == 'assistant':
                continue                                     # the reply is shown under the request that produced it
            key = json.dumps(message, sort_keys=True)
            if key in shown:
                repeated += 1
                continue
            shown.add(key)
            lines.append(block(f"New in prompt - {message.get('role')}", message.get('content') or message.get('tool_calls') or ''))
        if repeated:
            lines.append(f'_Also re-sent: {repeated} message(s) already shown above._')
        response, error, stream = (folder / 'api' / f'{stem}-{kind}.json' for kind in ('response', 'error', 'stream'))
        if response.exists():
            body = load(response).get('body', {})
            choice = (body.get('choices') or [{}])[0]
            reply = choice.get('message') or {}
            if reply.get('reasoning_content'):
                lines.append(block('Model reasoning', reply['reasoning_content']))
            lines.append(block('Model reply', reply.get('content') or '(empty)'))
            lines.append(f"finish: {choice.get('finish_reason')} | usage: {json.dumps(body.get('usage'))}")
        elif error.exists():
            lines.append(block('Request failed', load(error)))
        else:
            lines.append('_No response body for this attempt (see the stream/transport record)._')
        if stream.exists():
            lines.append(f"timing: {json.dumps(load(stream).get('timing'))}")
    data, messages = transcript_messages(episode, run)
    if messages:
        last = max((i for i, m in enumerate(messages) if m.get('role') == 'assistant'), default=-1)
        for message in messages[last + 1:]:
            lines.append(block(f"After the last reply - {message.get('role')}", message.get('content') or ''))
    lines.append('\n## Outcome')
    if data is None:
        lines.append('No result yet (episode unfinished or paused).')
    else:
        execution = data['execution']
        lines.append(f"**{'SOLVED' if execution['outcome'] else 'NOT SOLVED'}** | turns {execution['steps']} | "
                     f"ended: {execution['termination_reason']} | tokens in/out {execution['tokens_in']}/{execution['tokens_out']} | "
                     f"{execution['wall_s']:.0f}s")
        for index, submission in enumerate(execution['submissions'], 1):
            lines.append(block(f"Submission {index}: {submission['oracle_class']}", submission['answer']))
    out_file.parent.mkdir(parents=True, exist_ok=True)
    out_file.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return out_file


if __name__ == '__main__':
    import sys
    # re-export one segment by hand:  python -B turn_log.py <episode folder> <run folder> <output.md>
    print(export([sys.argv[1]], sys.argv[2], sys.argv[3], {}))
