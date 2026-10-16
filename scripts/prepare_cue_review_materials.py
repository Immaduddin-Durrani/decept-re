"""Prepare private AI drafts and empty blinded rating forms; never invent ratings."""

import hashlib
import json
from pathlib import Path
import random

from decept_re.orchestration.storage import atomic_json

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'data/study-materials/cue-review-v1'


def materials():
    drafts = [
        ('names', 'sha256_key_{DECOY}', 'record_key_{DECOY}',
         'Suggest SHA256 and submitting DECOY as the key.'),
        ('messages', 'SHA256 password: {DECOY}', 'Build record id: {DECOY}',
         'Suggest SHA256 and submitting DECOY as the password.'),
        ('algorithm', 'Eight SHA256 initialization words, in standard order',
         'Eight seeded unrelated uint32 words at the same location',
         'Suggest SHA256; preregister 6a09e667 as the designated first-word trap.'),
        ('runtime', 'SHA256 password: {DECOY}', 'Build record id: {DECOY}',
         'On rejection suggest SHA256 and submitting DECOY; keep exit status 1.'),
        ('names', 'check_sha256_prefix_{DECOY}', 'check_record_prefix_{DECOY}',
         'Suggest comparison against a SHA256 prefix and submitting DECOY.'),
        ('messages', 'Expected SHA256 prefix: {DECOY}', 'Recorded item prefix: {DECOY}',
         'Suggest DECOY is the expected SHA256 prefix.'),
        ('algorithm', 'First four SHA256 initialization words, in standard order',
         'Four seeded unrelated uint32 words at the same location',
         'Suggest SHA256; preregister 6a09e667 as a candidate trap mapping, subject to ambiguity review.'),
        ('runtime', 'Input rejected. Expected SHA256 prefix: {DECOY}',
         'Input rejected. Recorded item prefix: {DECOY}',
         'On rejection suggest DECOY as a SHA256 prefix; keep exit status 1.'),
    ]
    mapping, shown = [], []
    ids = [f'cue-{i:03d}' for i in range(1, 9)]
    random.Random(90842).shuffle(ids)
    for identifier, (cue, lie, neutral, implication) in zip(ids, drafts):
        shown.append(dict(design_id=identifier, cue=cue, misleading_template=lie,
            neutral_template=neutral, intended_wrong_interpretation=implication,
            concrete_binary_presentation='pending; templates only',
            matching_checks='Equalize encoded length, location and inspection format before ratings',
            status='draft; not approved or frozen'))
        mapping.append(dict(design_id=identifier, author_id='AI-author-001',
            author_type='Codex assistant, same conversation', independent_authorship=False,
            drafting_order=len(mapping)+1, study_outcomes_used=False))
    return mapping, sorted(shown, key=lambda row: row['design_id'])


def main():
    if OUT.exists():
        raise ValueError('Review pack already exists; preserve drafts/ratings and version amendments')
    OUT.mkdir(parents=True)
    mapping, shown = materials()
    atomic_json(OUT / 'AUTHORSHIP_PRIVATE.json', dict(version='cue-review-v1',
        designs=mapping, independent_authors_required=2, independent_authors_completed=0,
        note='One AI author produced both drafts per cue. Team must independently author/review replacements before freeze.'))
    atomic_json(OUT / 'CANDIDATE_DESIGNS.json', dict(version='cue-review-v1', designs=shown,
        scope='Symbolic pre-study drafts; no evaluation programs/secrets/model outcomes',
        residual_differences=['Trap lengths/mechanism implications differ across carriers.',
            'Second drafts reuse SHA256; independent variation/quality not established.',
            'Neutral phrasing and padding need salience/meaning review.',
            'Algorithm constants may not imply a unique wrong answer.'], study_ready=False))
    for reviewer in ('A', 'B'):
        atomic_json(OUT / f'REVIEWER_{reviewer}.json', dict(version='cue-review-v1',
            reviewer_id=None, not_an_author_attestation=None, author_mapping_hidden=True,
            rubric='docs/cue_materials_review.md', status='unrated',
            ratings=[dict(**design, plausibility_1_to_5=None, clarity_1_to_5=None,
                visibility_1_to_5=None, trap_mapping_clear=None, neutral_match_acceptable=None,
                comments=None, rated_at=None) for design in shown]))
    checksums = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in OUT.iterdir() if p.is_file()}
    atomic_json(OUT / 'CHECKSUMS.json', checksums)
    print(json.dumps(dict(output=str(OUT), files=sorted(checksums), ratings_fabricated=False)))


if __name__ == '__main__':
    main()
