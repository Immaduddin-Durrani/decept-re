"""Update the living project handoff only after a verified Tier1 seal.

Preserves append-only decisions/findings and every byte of mandatory Section24.
No git, network, cleanup or workload operation.
"""
from pathlib import Path

BEGIN='TEMPORARY SESSION HANDOFF -- CURRENT (read, migrate durable facts, then remove)'
END='END TEMPORARY SESSION HANDOFF'
FINAL='24. FINAL SECTION - MANDATORY AI PROMPT (COPY-PASTE, DO NOT MODIFY)'


def update(path,release,freeze_path):
    if release['status']!='frozen_not_authorized_to_launch' or release['tier1_launch_authorized']:
        raise ValueError('Verified nonlaunch seal required')
    path=Path(path);raw=path.read_bytes();marker=FINAL.encode();tail=raw[raw.index(marker):]
    text=raw.decode('utf-8');nl='\r\n' if b'\r\n' in raw else '\n'
    def block(s):return s.strip().replace('\n',nl)+nl+nl
    if BEGIN in text:
        start=text.index(BEGIN);end=text.index(END,start)+len(END)
        text=text[:start]+text[end:].lstrip('\r\n')
    handoff=block(f'''{BEGIN}
      Updated after calibrated-v3 seal. Read newest status plusD165/D166/F256/F257;
      old0.x notes are historical, not current run state. Migrate durable updates
      before removing this single temporary handoff. Do not accumulate handoffs.
      Done: original Clean calibration60/60:52solves/7validfailures/1NA. Original
      owner c152f16fe6524e55bb74ab5382a95c85;remaining364131.549s unchanged.
      Separate post60 owner4e2cf80ba0f140bf853cc32f3e124c9c completed5/5:
      Step5cal0049turns;GLMcal0067;GLMcal01011;Step5cal0136,allcorrect;
      Super3.5cal010false48turns,33empty-length responses,noinfraNA. Cleanup
      passed;101requests/932780reported/286720unknownreserved tokens. Original
      results never replaced.56/60logicalcombinations ever solved acrossstages,
      not one identical-settings unbiased rate. Fourunsolved all48turnlimits.
      Tried: simple Step5 probe worked quickly; exact failed conversation exposed
      nonstream timeout while streaming completed. Real long requests could still
      spend output entirely on reasoning. Adopted measured streaming/reasoning/
      final/usage separation, bounded transport retries, practical pre-load VM
      restore retry and worker-only hash verification with heartbeat/progress.
      OldSupergeneration404for2accounts despite listing;3.5endpoint worked.
      Cannot control providerdeployment; retirement/permanent replacement not
      established. Earlier performance-transfer assumption was superseded by
      user's preference for no equivalence assumption; direct3.5pilot evidence
      supports currentsettings. Keep exact old3/new3.5 IDs and limitation.
      Did not adopt medium/off reasoning,16Koutput,dual-keyhedging,endpointpolling
      or prompt changes for selected cases. Modeloutput8192 retained. Claripy
      omission is known environment limitation(F079),not fixed midcomparison.
      Sealed Tier1:{freeze_path}
      Configuration:{release['config_hash']}
      Same900 scientificassignments/15programs/10conditions/2trials and original
      binary/seed/control/relativeorder/analysis. Newmodel3.5;48turns/10800s/
      1.1Mtokens/8192output/20480context/3submissions;corrections within caps;
      540srequests/max3transient retries/3spacing;Step5streams;oneactiveVMparking.
      Planning only:90ten-assignment slices,3105h/174960attempts/1034236800tokens
      maximum inclserving/setup/export. Zero spend authorized;600h cannot cover
      worstcase900threehourepisodes. No Tier1/Cues launch, API probe or VM here.
      Next in user-requested order: verify seal/receipt, update small portable
      research record if needed; push only relevant small sources/tests/configs/
      docs/architecture to main; THEN read-only project storage cleanup audit.
      Report concise reclaimable categories/size/risks for user's authorization.
      No deletion before that authorization. D164: protect active/interrupted/
      unknownearlyfail snapshots; only validated success or valid budgetexhausted
      state eligible for retirement after evidencebundle/references reviewed.
      Protect canonical sharedbases, taskELFs, transcripts, API/toolresults,
      controls, reviews, ledgers and immutable scientificrecords. Git excludes
      VMimages/rawruns/privatecontrols/credentials/localPDFs; those external
      audit dependencies are not reproduced merely by keeping their hashes.
      User wants main-session work only; no agents. Anything minuteslong gets
      user-run PS command/progress, not assistant monitoring. No Tier1launch
      until fresh bounded spending and current serving/isolation/resourcegate.
{END}''')
    anchor='0.101 CALIBRATED TIER1 REVISION PREPARED' if '0.101 CALIBRATED TIER1 REVISION PREPARED' in text else '0.100 FUTURE RETENTION'
    at=text.index(anchor)
    if '0.102 CALIBRATED TIER1 SEALED' not in text:
        status=block(f'''0.102 CALIBRATED TIER1 SEALED; NO LAUNCH (2026-10-22;D166/F257)
      Full offline seal passed at {freeze_path}.
      Configuration:{release['config_hash']}
      Versioned900allocation; calibrated limits and3.5model; no equivalence
      assumption. Planning ceilings updated;no spend authorization. Next: reviewed
      small-file mainpush, then storageaudit/recommendation, then userauthorizes
      cleanup. No automatic modelcalls/VMlaunch or deletion.''')
        text=text[:at]+status+handoff+text[at:]
    else:
        at=text.index(anchor);text=text[:at]+handoff+text[at:]
    if 'D-166 |' not in text:
        d=block('''D-166 | 2026-10-22 | User/Codex | sealed revision then publication then audit
      After actual calibrated-v3 seal: update living status/findings/decisions/
      ideas and one temporary handoff; push only relevant small academic/repro
      sources/tests/configs/docs to main. Then perform read-only storageaudit
      and give concise recommendations. No cleanup until user authorization.
      Freeze is not Tier1 runtime/provider expenditure authorization. Preserve
      oldseals/rawresults/exactmodelIDs; no3/3.5equivalence assumption.''')
        at=text.index('22. FINDINGS  (append-only, numbered; newest at the bottom)');text=text[:at]+d+text[at:]
    if 'F-257 |' not in text:
        f=block(f'''F-257 | 2026-10-22 | Codex offline user-run seal | calibrated-v3
      Sealed:{freeze_path}
      Identity:{release['config_hash']}
      Parent integrity,compact evidence,sources,exact900rebound allocation,
      tokenizer admission and required offline tests passed before seal.
      No current provider availability or realTier1outcomes claimed. No API/VM
      launch or cleanup by preparation. Mainpush/storageaudit remain subsequent
      operations; do not infer they happened from seal alone.''')
        at=text.index('23. IDEAS  (append-only backlog; not commitments)');text=text[:at]+f+text[at:]
    result=text.encode('utf-8');assert result[result.index(marker):]==tail
    path.write_bytes(result)
