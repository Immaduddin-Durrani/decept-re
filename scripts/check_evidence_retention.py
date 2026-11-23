"""Read-only cleanup precheck; never deletes, moves or rewrites evidence."""
import argparse
import fnmatch
import json
import os
from pathlib import Path
import zipfile

ROOT=Path(__file__).resolve().parents[1]
POLICY=ROOT/'docs/team-progress/EVIDENCE_RETENTION_POLICY.json'


def protected_reason(candidate,root=ROOT,policy=None):
    policy=policy or json.loads(POLICY.read_bytes())
    target=Path(candidate)
    if not target.is_absolute():target=root/target
    target=target.resolve()
    for relative in policy['protected_roots']:
        evidence=(root/relative).resolve()
        if target.is_relative_to(evidence) or evidence.is_relative_to(target):
            return 'protected evidence root or its ancestor: '+relative
    names={name.casefold() for name in policy['protected_directory_names']}
    if any(part.casefold() in names for part in target.parts):return 'protected evidence directory'
    if any(fnmatch.fnmatch(target.name.casefold(),pattern.casefold()) for pattern in policy['protected_file_patterns']):
        return 'protected evidence filename'
    if target.is_file() and (target.parent/'PAUSE.json').exists():
        return 'artifact beside a continuation receipt'
    if target.is_file() and target.suffix.casefold()=='.zip':
        try:
            with zipfile.ZipFile(target) as archive:
                for member in archive.namelist():
                    name=member.replace('\\','/').rsplit('/',1)[-1]
                    if any(fnmatch.fnmatch(name.casefold(),p.casefold()) for p in policy['protected_file_patterns']):
                        return 'archive contains protected research evidence'
        except (OSError,zipfile.BadZipFile):return 'archive inventory unavailable; review required'
    # A directory outside the canonical roots may contain exported/recovered
    # evidence. Inventory names only; unreadable trees must not pass silently.
    if target.is_dir():
        def fail(error):raise error
        try:
            for parent,folders,files in os.walk(target,onerror=fail,followlinks=False):
                if any(folder.casefold() in names for folder in folders):return 'contains a protected evidence directory'
                for name in files:
                    item=Path(parent)/name
                    if any(fnmatch.fnmatch(name.casefold(),p.casefold()) for p in policy['protected_file_patterns']):
                        return 'contains protected evidence files'
                    if item.suffix.casefold()=='.zip' and protected_reason(item,root,policy):
                        return 'contains a protected or unverifiable evidence archive'
        except OSError:return 'directory inventory inaccessible; review required'
    return None


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('paths',nargs='+',type=Path);args=parser.parse_args()
    refused=False
    for target in args.paths:
        reason=protected_reason(target);refused|=bool(reason)
        print(('PROTECTED: ' if reason else 'NOT CLASSIFIED AS EVIDENCE: ')+str(target)+((' | '+reason) if reason else ' | not deletion authorization'))
    raise SystemExit(2 if refused else 0)


if __name__=='__main__':main()
