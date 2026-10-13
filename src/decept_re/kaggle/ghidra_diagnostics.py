"""Opt-in fresh-cache wrapper; failure-only evidence stays inside the offline guest."""

JAVA_FLAGS = '-Xshare:off -Xms16m -Xmx512m -XX:+UseSerialGC -XX:-UseCompressedOops -XX:-UseCompressedClassPointers -XX:ReservedCodeCacheSize=32m -XX:MaxMetaspaceSize=256m -XX:ThreadStackSize=256'
HEADLESS_WRAPPER = ('''#!/bin/bash
export JAVA_HOME=/opt/jdk
export JAVA_TOOL_OPTIONS="''' + JAVA_FLAGS + ''' ${GHIDRA_INVOCATION_JAVA_OPTIONS:-}"
exec /opt/ghidra/support/analyzeHeadless "$@"
''').encode()

FAILURE_PROBE = r'''
import hashlib, json, os, pathlib, shutil, subprocess, sys, time
root = pathlib.Path(sys.argv[1])
started = time.monotonic()
print(json.dumps({'kind':'failure_probe','diagnostic_only':True,
    'java_options':os.environ.get('JAVA_TOOL_OPTIONS'),
    'home':os.environ.get('HOME'),'cache':os.environ.get('XDG_CACHE_HOME'),
    'disk':list(shutil.disk_usage(root))}))
sources = [pathlib.Path('/harness/Decompile.java')]
inventory = []
for folder in (root, pathlib.Path('/harness')):
    for current, dirs, names in os.walk(folder):
        dirs[:] = sorted(dirs)[:64]
        for name in sorted(names):
            path = pathlib.Path(current)/name
            if path.is_symlink():
                continue
            if len(inventory) >= 500:
                dirs[:] = []
                break
            info = path.stat()
            inventory.append({'path':str(path),'bytes':info.st_size,'mode':oct(info.st_mode)})
            if path.suffix == '.java' and info.st_size <= 131072:
                blob = path.read_bytes()
                print(json.dumps({'source':str(path),'sha256':hashlib.sha256(blob).hexdigest(),
                                  'text':blob[:32768].decode(errors='replace')}))
                if 'Activator' in name and path not in sources:
                    sources.append(path)
print(json.dumps({'inventory':inventory,'inventory_cap':500}))
jars = []
for current, dirs, names in os.walk('/opt/ghidra'):
    for name in names:
        if name.endswith('.jar'):
            jars.append(str(pathlib.Path(current)/name))
    if len(jars) >= 800:
        break
classes = root/'diagnostic-classes'
classes.mkdir(exist_ok=True)
compiler = str(pathlib.Path(os.environ.get('JAVA_HOME','/opt/jdk'))/'bin/javac')
command = [compiler,'-proc:none','-XDrawDiagnostics','-Xmaxerrs','100',
           '-classpath',os.pathsep.join(sorted(jars)[:800]),'-d',str(classes)]
command += [str(path) for path in sources[:8] if path.is_file()]
print(json.dumps({'probe':'independent_javac','jar_count':len(jars),
                  'sources':command[len(command)-len(sources):],
                  'not_the_original_osgi_compile':True}))
try:
    with (root/'compiler.log').open('wb') as log:
        outcome = subprocess.run(command,stdout=log,stderr=subprocess.STDOUT,
                                 timeout=max(1,45-(time.monotonic()-started)))
    print(json.dumps({'compiler_exit':outcome.returncode}))
except subprocess.TimeoutExpired:
    print(json.dumps({'compiler_timeout':True,'probe_cap_s':45}))
except OSError as error:
    print(json.dumps({'compiler_error_type':type(error).__name__}))
'''

WRAPPER = (r'''#!/bin/bash
umask 077
mkdir -p /work/ghidra-invocations /work/ghidra-project
invocation=$(python3 -c 'import tempfile; print(tempfile.mkdtemp(prefix="run.", dir="/work/ghidra-invocations"))') || exit 1
mkdir -p "$invocation/home" "$invocation/settings" "$invocation/cache" "$invocation/tmp"
export HOME="$invocation/home" XDG_CONFIG_HOME="$invocation/settings" XDG_CACHE_HOME="$invocation/cache"
export TMPDIR="$invocation/tmp"
export GHIDRA_INVOCATION_JAVA_OPTIONS="-Duser.home=$HOME -Dapplication.settingsdir=$XDG_CONFIG_HOME -Dapplication.cachedir=$XDG_CACHE_HOME -Dapplication.tempdir=$TMPDIR -Djava.io.tmpdir=$TMPDIR"
export JAVA_TOOL_OPTIONS="GHIDRA_BASELINE_JAVA_FLAGS $GHIDRA_INVOCATION_JAVA_OPTIONS"
printf 'invocation=%s\nsettings=%s\ncache=%s\njava_options=%s\n' "$invocation" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" "$JAVA_TOOL_OPTIONS" > "$invocation/metadata.log"
rm -f /work/ghidra-decompiled.c
ghidra-headless /work/ghidra-project analysis -import "${1:-/task/program}" -readOnly -scriptPath /harness -postScript Decompile.java -log "$invocation/application.log" -scriptlog "$invocation/script.log" > "$invocation/analysis.log" 2>&1
status=$?
cp "$invocation/analysis.log" /work/ghidra-analysis.log
if [ "$status" -eq 0 ] && ! tail -n 1 /work/ghidra-decompiled.c 2>/dev/null | grep -q '^/\* GHIDRA_DECOMPILE_COMPLETE functions=[1-9][0-9]* \*/$'; then
  status=1
  printf 'Missing complete decompilation marker.\n' >> "$invocation/metadata.log"
fi
printf 'exit=%s\n' "$status" >> "$invocation/metadata.log"
if [ "$status" -ne 0 ]; then
  python3 - "$invocation" > "$invocation/failure-diagnostic.log" 2>&1 <<'GHIDRA_FAILURE_PROBE'
''' + FAILURE_PROBE + r'''
GHIDRA_FAILURE_PROBE
  tail -n 20 "$invocation/analysis.log"
  printf 'Ghidra failed; detailed bounded diagnostics saved in %s\n' "$invocation" >&2
  exit "$status"
fi
cat /work/ghidra-decompiled.c
''').replace('GHIDRA_BASELINE_JAVA_FLAGS', JAVA_FLAGS).encode()
