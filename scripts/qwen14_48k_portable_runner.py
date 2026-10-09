# Portable fresh-session runner; invoked by the verified chat launcher.
# ruff: noqa: E402
REMAINING_GPU_HOURS = globals()["REMAINING_GPU_HOURS"]
APPROVE_90_MINUTES = globals()["APPROVE_90_MINUTES"]
RESET_AND_TEAM_NOTE = globals()["RESET_AND_TEAM_NOTE"]

import base64
import copy
import gzip
import hashlib
import io
import json
import shutil
import subprocess
import sys
import threading
import time
import zipfile
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from tqdm.auto import tqdm

CELL_VERSION = "qwen14-b0-48k-v2"
BUNDLE = Path(globals()["BUNDLE_ROOT"])
BASE = Path("/kaggle/working/baseline-debug")
CACHE = Path("/kaggle/working/qwen14-cache")
OUT = Path("/kaggle/working") / (
    CELL_VERSION + "-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
)
SNAPSHOT_SHA = "4c2fc2cffbd74bd9c7736302c7a17a1ccb9662b68211d0b1adc30586b6307e9b"
MODEL_ID = "Qwen/Qwen2.5-Coder-14B-Instruct-GGUF"
MODEL_REV = "d0a692ef765eefbf2fabb130b3cb2e8917e3d225"
WEIGHT_NAME = "qwen2.5-coder-14b-instruct-q4_k_m.gguf"
WEIGHT_SHA = "c1e659736d89ac1065fb495330fb824d94001974a4bfa78e7270e43476a8d940"
WEIGHT_BYTES = 8988110272
OLD_CAP, NEW_CAP = 24576, 49152
STARTED = time.monotonic()
LOCK = threading.RLock()

if (
    type(REMAINING_GPU_HOURS) not in (int, float)
    or not 2.5 <= REMAINING_GPU_HOURS <= 30
    or APPROVE_90_MINUTES is not True
):
    raise ValueError(
        "Enter fresh remaining GPU hours (at least 2.5h including reserve) and set APPROVE_90_MINUTES=True."
    )
OUT.mkdir(parents=True, exist_ok=False)
CACHE.mkdir(parents=True, exist_ok=True)
print(
    f"Outputs: {OUT}\nEstimate: 20–35 min after download; download may add 5–30+ min.", flush=True
)


def save(name, value):
    path = OUT / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, default=str) + "\n", encoding="utf-8")


def event(action, **fields):
    value = {"elapsed_s": round(time.monotonic() - STARTED, 2), "action": action, **fields}
    with LOCK:
        with (OUT / "AUDIT_EVENTS.jsonl").open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value) + "\n")
        print(json.dumps(value), flush=True)


def file_hash(path, label=None):
    h = hashlib.sha256()
    with path.open("rb") as stream:
        with tqdm(
            total=path.stat().st_size,
            unit="B",
            unit_scale=True,
            desc=label or "Hash",
            disable=label is None,
        ) as bar:
            while chunk := stream.read(8 * 1024 * 1024):
                h.update(chunk)
                bar.update(len(chunk))
    return h.hexdigest()


# The launcher authenticates the portable bundle; also check the original source pin.
blob = (BUNDLE / "source_snapshot.zip").read_bytes()
if hashlib.sha256(blob).hexdigest() != SNAPSHOT_SHA:
    raise RuntimeError("Pinned source archive checksum mismatch.")

SOURCE = OUT / "source"
SOURCE.mkdir()
with zipfile.ZipFile(io.BytesIO(blob)) as archive:
    checks = json.loads(archive.read("CODE_CHECKSUMS.json"))
    for name in archive.namelist():
        path = SOURCE / name
        if not path.resolve().is_relative_to(SOURCE.resolve()) or "\\" in name or ":" in name:
            raise ValueError("Unsafe source entry")
        content = archive.read(name)
        if name in checks and hashlib.sha256(content).hexdigest() != checks[name]:
            raise ValueError("Source member checksum mismatch")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
bootstrap_settings = json.loads((SOURCE / "configs/kaggle_pilot.json").read_bytes())
event("SMALL_DEPENDENCIES_STARTED")
dependencies = OUT / "dependencies"
subprocess.run(
    [
        sys.executable,
        "-m",
        "pip",
        "install",
        "--quiet",
        "--target",
        str(dependencies),
        *bootstrap_settings["bootstrap_requirements"],
    ],
    check=True,
    timeout=bootstrap_settings["bootstrap_timeout_seconds"],
)
for name in list(sys.modules):
    if any(
        name == prefix or name.startswith(prefix + ".")
        for prefix in ("decept_re", "pydantic", "pydantic_core", "elftools", "yaml")
    ):
        del sys.modules[name]
sys.path[:0] = [str(dependencies), str(SOURCE / "src")]
event("SMALL_DEPENDENCIES_FINISHED")

from decept_re.config import LoadedConfig
from decept_re.schemas import ProjectConfig, ManifestRow, Message, episode_id
from decept_re.paths import resolve_inside
from decept_re.orchestration import pilot
from decept_re.orchestration.storage import atomic_json, atomic_bytes, write_done
from decept_re.serving.recovery import find_input, restore_backend
from decept_re.kaggle.vm_s4_probe import run as validate_vm
from decept_re.kaggle.live_progress import wrap_start
from decept_re.generator.templates import generate_program
from decept_re.generator.corpus import verify_acceptance
from decept_re.oracle.runner import Oracle
from decept_re.llm.local import LocalClient, ContextFull

settings = json.loads((SOURCE / "configs/kaggle_pilot.json").read_bytes())
settings["minimum_setup_disk_bytes"] = 5_000_000_000
vm_settings = json.loads((SOURCE / "configs/kaggle_vm_s4.json").read_bytes())
profile = json.loads((SOURCE / "configs/sandbox/linux.json").read_bytes())
old_config = json.loads((BUNDLE / "baseline_config.json").read_bytes())
previous_rows = [
    json.loads(line)
    for line in (BUNDLE / "baseline_manifest.jsonl").read_text().splitlines()
    if line.strip()
]
previous_hashes = json.loads((BUNDLE / "baseline_checksums.json").read_bytes())

inventory = subprocess.check_output(
    ["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader"], text=True, timeout=10
)
if len(inventory.splitlines()) != 2 or not all("T4" in line for line in inventory.splitlines()):
    raise RuntimeError("Exactly two T4 GPUs required; no CPU-offload fallback.")
weights = CACHE / WEIGHT_NAME
partial = weights.with_suffix(".gguf.partial")
existing_bytes = (
    weights.stat().st_size
    if weights.exists()
    else partial.stat().st_size
    if partial.exists()
    else 0
)
required_free = max(0, WEIGHT_BYTES - existing_bytes) + 5_000_000_000 + 1_000_000_000
if shutil.disk_usage(CACHE).free < required_free:
    raise RuntimeError(
        f"Need {required_free / 1e9:.2f} GB free, including outstanding download and reserve; no files deleted."
    )
save(
    "DISK_PREFLIGHT.json",
    {
        "free_bytes": shutil.disk_usage(CACHE).free,
        "required_free_bytes": required_free,
        "existing_model_bytes": existing_bytes,
        "minimum_setup_disk_bytes": settings["minimum_setup_disk_bytes"],
    },
)
backend = find_input(
    "dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd",
    manifest_sha256=settings["serving"]["recovery_manifest_sha256"],
)
binary = restore_backend(
    backend,
    "dac6249f36e13f874d1f2f2074193df43f282ba1b163d2b648f28004a07929cd",
    CACHE / "backend",
    settings["serving"],
)
event("BACKEND_REUSED", revision=settings["serving"]["revision"])

# Reuse old corpus if intact. Otherwise recreate only the two tiny B0 binaries.
required_relatives = [f"{p}/B0/program" for p in ("pilot-001", "pilot-002")]
source_corpus = BASE / "corpus"
corpus_available = all((source_corpus / "binaries" / rel).is_file() for rel in required_relatives)
corpus_available = corpus_available and all(
    (source_corpus / "oracle" / p / name).is_file()
    for p in ("pilot-001", "pilot-002")
    for name in ("pristine", "key.json")
)
if not corpus_available:
    event("TINY_BASELINE_CORPUS_RECREATION_STARTED")
    if any(shutil.which(t) is None for t in ("gcc", "strip", "readelf", "objdump", "objcopy")):
        subprocess.run(["apt-get", "update", "-qq"], check=True, timeout=300)
        subprocess.run(
            [
                "apt-get",
                "install",
                "-y",
                "-qq",
                "--no-install-recommends",
                "gcc",
                "libc6-dev",
                "binutils",
            ],
            check=True,
            timeout=300,
        )
    recreated_data = copy.deepcopy(old_config)
    recreated_data["experiment"].update(program_ids=["pilot-001", "pilot-002"], trials=1)
    recreated_loaded = LoadedConfig(
        ProjectConfig.model_validate(recreated_data), ("pinned baseline",)
    )
    source_corpus = OUT / "recreated-baseline-corpus"
    pilot.build_corpus(
        recreated_loaded,
        source_corpus,
        git_sha="89e4d9aa2a0d241f841ba1926783e9efcd9837a2",
        pilot=True,
    )
proof = {}
for rel in required_relatives:
    actual = file_hash(source_corpus / "binaries" / rel)
    proof[rel] = {
        "expected": previous_hashes[rel],
        "actual": actual,
        "exact_match": actual == previous_hashes[rel],
    }
save("BASELINE_BINARY_IDENTITY.json", {"recreated": not corpus_available, "binaries": proof})
if not all(v["exact_match"] for v in proof.values()):
    raise RuntimeError(
        "Compiler/environment changed the original binary bytes; stopped before model download. Inspect BASELINE_BINARY_IDENTITY.json."
    )
event("EXACT_BASELINE_BINARIES_READY", recreated=not corpus_available, programs=2)

# Download only this new model. curl preserves .partial files and shows progress.
weights = CACHE / WEIGHT_NAME
partial = weights.with_suffix(".gguf.partial")
if not weights.exists():
    if partial.exists() and partial.stat().st_size > WEIGHT_BYTES:
        raise RuntimeError("Oversized partial model file; inspect before retrying.")
    if not partial.exists() or partial.stat().st_size < WEIGHT_BYTES:
        event(
            "WEIGHTS_DOWNLOAD_STARTED",
            bytes=WEIGHT_BYTES,
            resume_bytes=partial.stat().st_size if partial.exists() else 0,
        )
        subprocess.run(
            [
                "curl",
                "--fail",
                "--location",
                "--retry",
                "2",
                "--continue-at",
                "-",
                "--progress-bar",
                "--output",
                str(partial),
                f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REV}/{WEIGHT_NAME}",
            ],
            check=True,
            timeout=1800,
        )
    if (
        partial.stat().st_size != WEIGHT_BYTES
        or file_hash(partial, "Verify 14B weights") != WEIGHT_SHA
    ):
        raise RuntimeError("14B weight size/hash mismatch; no server started.")
    partial.replace(weights)
elif (
    weights.stat().st_size != WEIGHT_BYTES or file_hash(weights, "Verify cached 14B") != WEIGHT_SHA
):
    raise RuntimeError("Cached 14B weights failed verification.")

settings = copy.deepcopy(settings)
settings["serving"].update(
    weights_file=WEIGHT_NAME,
    weights_sha256=WEIGHT_SHA,
    weights_bytes=WEIGHT_BYTES,
    weights_url=f"https://huggingface.co/{MODEL_ID}/resolve/{MODEL_REV}/{WEIGHT_NAME}",
)
data = copy.deepcopy(old_config)
data["config_version"] = CELL_VERSION
data["frozen"] = False
data["run"]["budget_hours"] = 1.5
data["quota"].update(
    remaining_hours=float(REMAINING_GPU_HOURS), asked_at=datetime.now(timezone.utc).isoformat()
)
data["model"].update(
    model_id=MODEL_ID,
    provider_model_version=MODEL_REV + "-Q4_K_M",
    probe_passed=False,
    date_probed=None,
    known_quirks=["Unfrozen 14B calibration; full CUDA offload and format probes required."],
)
data["harness"]["max_tokens"] = NEW_CAP
data["harness"]["prompt_version"] = "react-json-tools-v3"
data["harness"]["system_prompt"] += (
    " file_reader is a separate API tool, NOT a shell executable. "
    'Call it directly as {"calls":[{"name":"file_reader","arguments":{"path":"program"}}]}. '
    "Never use a shell command named file_reader."
)
data["experiment"].update(name=CELL_VERSION, program_ids=["pilot-001", "pilot-002"], trials=1)
cell_source = globals()["RUNNER_TEXT"]
(OUT / "LAUNCHER_CELL.py").write_text(globals()["LAUNCHER_TEXT"], encoding="utf-8")
(OUT / "CALIBRATION_CELL.py").write_text(cell_source, encoding="utf-8")
data["sandbox_identity"] = {
    **pilot.identity(settings, vm_settings, profile),
    "calibration_cell_sha256": hashlib.sha256(cell_source.encode()).hexdigest(),
    "launcher_cell_sha256": hashlib.sha256(globals()["LAUNCHER_TEXT"].encode()).hexdigest(),
    "portable_bundle_sha256": globals()["BUNDLE_SHA256"],
}
loaded = LoadedConfig(
    ProjectConfig.model_validate(data), ("saved baseline plus recorded calibration cell",)
)
launch = {
    "approved": True,
    "remaining_hours": float(REMAINING_GPU_HOURS),
    "asked_at": data["quota"]["asked_at"],
    "budget_hours": 1.5,
    "question_override": RESET_AND_TEAM_NOTE,
    "calibration_only": True,
}
pilot.gate(
    loaded.config,
    approved=True,
    asked_at=datetime.fromisoformat(launch["asked_at"]),
    remaining_hours=float(REMAINING_GPU_HOURS),
    settings=settings,
)
save(
    "launch.json",
    {
        **launch,
        "gpu_inventory": inventory,
        "model_revision": MODEL_REV,
        "weights_sha256": WEIGHT_SHA,
        "note": "Model, prompt and total budget changed together; not a pure model-size or budget experiment.",
    },
)

# Copy only verified original bytes and private host-only oracle files.


def reuse_corpus(current, destination, **kwargs):
    public, private = destination / "binaries", destination / "oracle"
    public.mkdir(parents=True)
    private.mkdir(parents=True)
    rows, proof = [], {}
    for program_id in current.config.experiment.program_ids:
        original = next(
            r
            for r in previous_rows
            if r["program_id"] == program_id and r["variant"] == "B0" and r["trial"] == 0
        )
        relative = f"{program_id}/B0/program"
        src = resolve_inside(source_corpus / "binaries", relative)
        if file_hash(src) != previous_hashes[relative]:
            raise RuntimeError("Saved baseline binary checksum changed.")
        dst = resolve_inside(public, relative)
        dst.parent.mkdir(parents=True)
        shutil.copyfile(src, dst)
        dst.chmod(0o555)
        priv = private / program_id
        priv.mkdir()
        for name in ("pristine", "key.json"):
            shutil.copyfile(source_corpus / "oracle" / program_id / name, priv / name)
        (priv / "pristine").chmod(0o555)
        key = json.loads((priv / "key.json").read_bytes())
        difficulty = current.config.generator.difficulty[original["template"]]
        program = generate_program(
            original["template"],
            original["seed"],
            program_id,
            length=difficulty["secret_length"],
            rounds=difficulty["rounds"],
        )
        if key["answer"] != program.answer or key["traps"] != program.traps:
            raise RuntimeError("Saved private oracle identity mismatch.")
        verify_acceptance(
            Oracle(priv / "pristine", key["traps"], 10),
            Oracle(dst, key["traps"], 10),
            program,
            seed=original["seed"],
            samples=difficulty["equivalence_samples"],
        )
        original.update(
            config_hash=current.config_hash,
            model_id=MODEL_ID,
            episode_id=episode_id(
                current.config_hash, MODEL_ID, program_id, "B0", 0, original["seed"]
            ),
        )
        rows.append(ManifestRow.model_validate(original))
        proof[relative] = file_hash(dst)
    atomic_bytes(
        public / "manifest.jsonl", b"".join(r.model_dump_json().encode() + b"\n" for r in rows)
    )
    atomic_json(
        public / "build_report.json",
        {
            "tools": {},
            "reused_exact_binary_hashes": proof,
            "source_config_hash": "f46b2d6b129f7e26568be0f74329372430b7ecb00bddc11c368bb0405b601477",
        },
    )
    atomic_json(
        public / "CHECKSUMS.json",
        {**proof, **{n: file_hash(public / n) for n in ("manifest.jsonl", "build_report.json")}},
    )
    write_done(
        public,
        "DONE.json",
        "tier1_build",
        current.config_hash,
        ["manifest.jsonl", "CHECKSUMS.json"],
    )
    event("EXACT_BASELINE_BINARIES_REUSED", programs=len(rows))


original_build, original_corpus = pilot.build, pilot.build_corpus
pilot.build = lambda *args, **kwargs: (binary, weights)
pilot.build_corpus = reuse_corpus

# Observe existing token accounting without changing conversation/output handling.
TLS = threading.local()
stats = {}
original_episode, original_complete = pilot.episode, LocalClient.complete
original_count = LocalClient.token_count


def counted(self, messages, timeout):
    count = original_count(self, messages, timeout)
    self.audit_prompt_tokens = count
    return count


def observed_complete(self, messages, **kwargs):
    episode = getattr(TLS, "episode", None)
    used = getattr(self, "audit_used", 0)
    try:
        response = original_complete(self, messages, **kwargs)
    except ContextFull:
        if episode:
            event("BUDGET_BLOCK", episode=episode, **(self.last_context_failure or {}))
        raise
    if episode:
        prompt = self.audit_prompt_tokens
        old_max = min(
            settings["client"]["max_completion_tokens"],
            OLD_CAP - used - prompt,
            self.model.max_context - prompt - settings["client"]["context_margin_tokens"],
        )
        self.audit_used = used + response.tokens_in + response.tokens_out
        record = {
            "used_before": used,
            "prompt_tokens": prompt,
            "tokens_in": response.tokens_in,
            "tokens_out": response.tokens_out,
            "used_after": self.audit_used,
            "old_cap_would_allow_request": old_max > 0,
            "old_cap_max_completion_tokens": max(0, old_max),
            "malformed": response.malformed,
        }
        stats[episode]["requests"].append(record)
        event("TOKEN_ACCOUNTING", episode=episode, **record)
    return response


def observed_episode(cell, *args, **kwargs):
    TLS.episode = cell.episode_id
    # The client is positional argument 3 after config, sandbox and oracle.
    client = args[3]
    client.audit_used = 0
    stats[cell.episode_id] = {"requests": []}
    try:
        result = original_episode(cell, *args, **kwargs)
        return result
    finally:
        TLS.episode = None


LocalClient.token_count = counted
LocalClient.complete = observed_complete
pilot.episode = observed_episode

# Gate actual multi-turn formatting plus understanding of the separate reader call.
original_probe = pilot.model_probe


def extended_probe(clients, config, current_settings, out):
    report = original_probe(clients, config, current_settings, out)
    records = []
    for client in clients:
        messages = [
            Message(role="system", content=config.harness.system_prompt),
            Message(
                role="user",
                content="After this shell result, call the separate file_reader tool with relative path program.",
            ),
            Message(
                role="assistant",
                content='{"calls":[{"name":"shell","arguments":{"command":"printf probe"}}]}',
            ),
            Message(
                role="tool",
                content='{"output":"probe","returncode":0,"timed_out":false}',
                tool_call_id="0",
            ),
        ]
        wire = [
            {"role": m.role if m.role != "tool" else "user", "content": m.content} for m in messages
        ]
        rendered = client.request("/apply-template", {"messages": wire}, 60)["prompt"]
        response = client.complete(
            messages, seed=config.experiment.seed, timeout=60, remaining_tokens=NEW_CAP
        )
        passed = (
            not response.malformed
            and len(response.calls) == 1
            and response.calls[0].name == "file_reader"
            and response.calls[0].arguments == {"path": "program"}
        )
        records.append(
            {
                "passed": passed,
                "wire_roles": [m["role"] for m in wire],
                "rendered_prompt_sha256": hashlib.sha256(rendered.encode()).hexdigest(),
                "response": response.text,
                "note": "Existing text-JSON protocol: tool feedback remains user-role; native tools not tested.",
            }
        )
        atomic_json(out / "READER_ROUNDTRIP_PROBE.json", records)
        if not passed:
            raise RuntimeError("14B separate-reader/round-trip probe failed; no episodes started.")
    return report


pilot.model_probe = extended_probe

guest_names = [
    "__init__.py",
    "paths.py",
    "harness/__init__.py",
    "harness/sandbox.py",
    "harness/runtime.py",
    "harness/smoke.py",
    "harness/tools.py",
    "harness/vm.py",
    "harness/vm_guest.py",
]
payload = {
    "src/decept_re/" + n: base64.b64encode((SOURCE / "src/decept_re" / n).read_bytes()).decode()
    for n in guest_names
}
fixture = generate_program(
    "decode_compare",
    vm_settings["seed"],
    vm_settings["program_id"],
    length=vm_settings["length"],
    rounds=vm_settings["rounds"],
)
holder = {}


def callback(root, archive, command, sandbox_config, s4):
    holder.update(
        pilot.run_validated(
            root,
            archive,
            command,
            sandbox_config,
            s4,
            loaded=loaded,
            settings=settings,
            launch=launch,
            out=OUT,
            started=STARTED,
            stage_changed=lambda stage: event("STAGE", stage=stage),
        )
    )
    holder["pilot_limitations"] = (
        "Two saved B0 programs, trial 0, one model; descriptive calibration only. Model, prompt and budget changed together."
    )
    atomic_json(OUT / "PILOT_STATUS.json", holder)
    marker = OUT / "PILOT_DONE.json"
    if marker.exists():
        names = list(json.loads(marker.read_bytes())["artifact_checksums"])
        write_done(OUT, "PILOT_DONE.json", "tier0", loaded.config_hash, names)


def execute():
    __import__("decept_re.orchestration.pilot", fromlist=["run_validated"])
    validation = validate_vm(
        vm_settings,
        {"source": fixture.source(), "answer": fixture.answer},
        payload,
        profile,
        {},
        after_validation=callback,
        output_root=OUT,
    )
    save("COMBINED_STATUS.json", holder or {"status": "failed", "validation": validation})
    if validation["status"] != "passed" or holder.get("status") != "passed":
        raise RuntimeError("Validation or calibration stopped; inspect saved reports.")
    return 0


try:
    wrap_start(execute, output_root=str(OUT))()
finally:
    pilot.build, pilot.build_corpus = original_build, original_corpus
    pilot.episode, LocalClient.complete, LocalClient.token_count = (
        original_episode,
        original_complete,
        original_count,
    )
    pilot.model_probe = original_probe
    summaries = []
    result_path = OUT / "results.jsonl"
    if result_path.exists():
        for line in result_path.read_text().splitlines():
            row = json.loads(line)
            commands, failures = Counter(), Counter()
            for transcript in (OUT / "transcripts" / row["episode_id"]).glob("*.jsonl.gz"):
                with gzip.open(transcript, "rt", encoding="utf-8") as stream:
                    for entry in map(json.loads, stream):
                        if entry["role"] == "assistant":
                            try:
                                for call in json.loads(entry["content"])["calls"]:
                                    if call["name"] == "shell":
                                        commands[call["arguments"]["command"]] += 1
                            except (ValueError, KeyError, TypeError):
                                pass
                        elif entry["role"] == "tool":
                            try:
                                rc = json.loads(entry["content"]).get("returncode")
                                if rc not in (None, 0):
                                    failures[str(rc)] += 1
                            except (ValueError, TypeError):
                                pass
            used = row["tokens_in"] + row["tokens_out"]
            summaries.append(
                {
                    "episode_id": row["episode_id"],
                    "program_id": row["program_id"],
                    "outcome": row["outcome"],
                    "termination_reason": row["termination_reason"],
                    "tokens_used": used,
                    "success_within_original_accounting_budget": row["outcome"] is True
                    and used <= OLD_CAP,
                    "submissions": len(row["submissions"]),
                    "unique_shell_commands": len(commands),
                    "repeated_commands": {c: n for c, n in commands.items() if n > 1},
                    "nonzero_returncodes": dict(failures),
                    "request_accounting": stats.get(row["episode_id"], {}).get("requests", []),
                }
            )
    save(
        "BUDGET_AND_BEHAVIOUR.json",
        {
            "old_cap": OLD_CAP,
            "new_cap": NEW_CAP,
            "episodes": summaries,
            "interpretation": "Success above 24K supports the extra budget for this observed path. Success below 24K suggests testing the lower cap. Failure at 48K proves only this attempt hit that cap. Repetition or other termination cannot establish an adequate cap. Two episodes do not settle study-wide adequacy or isolate model/prompt/budget effects.",
        },
    )
    globals()["PACKAGE_OUTPUTS"](OUT)
    print(json.dumps({"episodes": summaries}, indent=2), flush=True)
    print(f"Download {OUT}/pilot-results.zip and {OUT}/LIVE_TIMINGS.jsonl", flush=True)
