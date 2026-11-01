"""Fetch private GitHub Release assets using existing Git authentication; never print a token."""
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from .common import HERE,LOCAL,load,sha

REPO='Immaduddin-Durrani/decept-re'
TAG='tier1-windows-assets-v1'


def credential():
    if os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN'):
        return os.environ.get('GH_TOKEN') or os.environ['GITHUB_TOKEN']
    env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GCM_INTERACTIVE='Never')
    result=subprocess.run(['git','credential','fill'],input='protocol=https\nhost=github.com\n\n',
        capture_output=True,text=True,env=env,timeout=20)
    fields=dict(line.split('=',1) for line in result.stdout.splitlines() if '=' in line)
    if not fields.get('password'):raise RuntimeError('GitHub login unavailable. Download both release ZIPs in your authenticated browser and pass their paths to setup.')
    return fields['password']


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,request,fp,code,msg,headers,newurl):
        url=urllib.parse.urlparse(newurl)
        if url.scheme!='https' or not (url.hostname=='api.github.com' or (url.hostname or '').endswith('.githubusercontent.com')):
            raise ValueError('Unexpected asset redirect host')
        forwarded=super().redirect_request(request,fp,code,msg,headers,newurl)
        if url.hostname!='api.github.com':
            forwarded.remove_header('Authorization');forwarded.remove_header('X-github-api-version')
        return forwarded


def download():
    import json
    expected=load(HERE/'DOWNLOADS.json');token=credential()
    opener=urllib.request.build_opener(Redirect())
    headers={'Authorization':'Bearer '+token,'User-Agent':'decept-re-portable-windows','Accept':'application/vnd.github+json'}
    request=urllib.request.Request(f'https://api.github.com/repos/{REPO}/releases/tags/{TAG}',headers=headers)
    try:
        with opener.open(request,timeout=30) as response:release=json.load(response)
        names={a['name']:a for a in release['assets']}
        folder=LOCAL/'downloads';folder.mkdir(parents=True,exist_ok=True)
        for key in ('public','team_only'):
            spec=expected[key];asset=names[spec['name']];target=folder/spec['name']
            if target.exists():
                if sha(target)==spec['sha256']:print('Verified existing',target.name);continue
                raise ValueError('Existing download checksum differs; preserve it for review')
            url=asset['url']
            if not url.startswith(f'https://api.github.com/repos/{REPO}/releases/assets/'):
                raise ValueError('Unexpected asset API destination')
            part=target.with_suffix(target.suffix+'.part')
            if part.exists():raise FileExistsError('Partial download retained; remove only that .part file after review before retrying')
            request=urllib.request.Request(url,headers=dict(headers,Accept='application/octet-stream'))
            received=0;last=0
            with opener.open(request,timeout=60) as response,part.open('xb') as out:
                while True:
                    block=response.read(1024**2)
                    if not block:break
                    out.write(block);received+=len(block)
                    if received>spec['bytes']:raise ValueError('Download exceeded pinned size')
                    if received-last>=64*1024**2:
                        print(f'{target.name}: {received/1024**2:.0f}/{spec["bytes"]/1024**2:.0f} MiB',flush=True);last=received
            if received!=spec['bytes'] or sha(part)!=spec['sha256']:raise ValueError('Downloaded asset checksum/size mismatch')
            part.rename(target);print('Verified',target.name,flush=True)
    except urllib.error.HTTPError as e:
        raise RuntimeError(f'GitHub download failed (HTTP{e.code}); check collaborator access and release availability') from None


if __name__=='__main__':download()
