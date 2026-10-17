"""Tiny synthetic-archive and control tests. No real images, VMs or endpoints."""

import copy
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import screen_composition as m
from screen_runner import Campaign, performance_decision, paging_delta, continuation_state


def fields(mode=0o100444):
    return [1, mode, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0, 0]


def archive(path, entries):
    raw = io.BytesIO()
    for name, mode, data in entries:
        m.emit(raw, name, fields(mode), data)
    m.trailer(raw)
    path.write_bytes(gzip.compress(raw.getvalue(), mtime=0))


@pytest.fixture
def setup(tmp_path):
    target = b"\x7fELFpublic-old-target-unique"
    manifest = {
        "schema_version": 1,
        "files": {
            "task/program": hashlib.sha256(target).hexdigest(),
            "bin/tool": hashlib.sha256(b"public-tool").hexdigest(),
        },
    }
    entries = [
        ("episode", 0o40555, b""),
        ("runtime", 0o40555, b""),
        ("runtime/task", 0o40555, b""),
        ("runtime/bin", 0o40555, b""),
        ("episode/target", 0o100555, target),
        ("runtime/task/program", 0o100500, target),
        ("runtime/bin/tool", 0o100555, b"public-tool"),
        (m.MANIFEST, 0o100444, json.dumps(manifest, sort_keys=True).encode()),
        ("profile.json", 0o100444, b'{"command_seconds":240}'),
    ]
    reference = tmp_path / "reference.gz"
    base = tmp_path / "base.gz"
    archive(reference, entries)
    plan = m.make_base(reference, base)
    return tmp_path, reference, base, plan, target, entries


def test_full_tree_parity_and_no_previous_target(setup):
    p, reference, base, plan, old, entries = setup
    target = b"\x7fELFpublic-new-target-different"
    dst = p / "candidate.gz"
    result = m.compose(base, dst, plan, target)
    assert not any(n in plan["inventory"] for n in m.TARGETS)
    assert (
        plan["inventory"]["runtime/bin/tool"] == m.scan(reference)["inventory"]["runtime/bin/tool"]
    )
    assert (
        result["inventory"]["runtime/task/program"]["sha256"] == hashlib.sha256(target).hexdigest()
    )
    assert result["inventory"]["runtime/task/program"]["mode"] == 0o100500
    raw = gzip.decompress(dst.read_bytes())
    assert old not in raw and target in raw
    # The candidate contains TWO independently terminated archives in one initrd.
    assert raw.count(b"TRAILER!!!\0") == 2
    expected = copy.deepcopy(entries)
    manifest = json.loads(next(x[2] for x in expected if x[0] == m.MANIFEST))
    manifest["files"]["task/program"] = hashlib.sha256(target).hexdigest()
    expected = [
        (
            n,
            mode,
            target
            if n in m.TARGETS
            else json.dumps(manifest, sort_keys=True).encode()
            if n == m.MANIFEST
            else data,
        )
        for n, mode, data in expected
    ]
    canonical = p / "expected.gz"
    archive(canonical, expected)
    assert result["inventory"] == m.scan(canonical)["inventory"]


@pytest.mark.parametrize(
    "name", ["../x", "/root/x", "a/../b", "a//b", "a\\b", "C:/secret", "./../x", "a/./b", ""]
)
def test_unsafe_archive_names(name):
    with pytest.raises(ValueError):
        m.canonical(name)


@pytest.mark.parametrize(
    "change",
    [
        "duplicate",
        "missing",
        "unexpected",
        "symlink",
        "hardlink",
        "permissions",
        "bytes",
        "manifest",
        "trailer",
        "padding",
        "truncated",
        "compression",
    ],
)
def test_payload_fail_closed(setup, change):
    p, reference, base, plan, target, _ = setup
    blob, contents = m.payload_bytes(plan, target)
    raw = io.BytesIO()
    names = sorted(contents)
    if change == "missing":
        names = names[:-1]
    if change == "duplicate":
        names = names + [names[0]]
    if change == "unexpected":
        names = names + ["runtime/private-key"]
    for name in names:
        f = list(plan["fields"].get(name, fields()))
        data = contents.get(name, b"secret")
        if name == "episode/target":
            if change == "symlink":
                f[1] = 0o120777
            if change == "hardlink":
                f[4] = 2
            if change == "permissions":
                f[1] = 0o100777
            if change == "bytes":
                data = b"\x7fELFwrong"
        if name == m.MANIFEST and change == "manifest":
            data = b'{"schema_version":1,"files":{}}'
        m.emit(raw, name, f, data)
    if change != "trailer":
        m.trailer(raw)
    data = raw.getvalue()
    if change == "padding":
        data += b"\0"
    if change == "truncated":
        data = data[:-4]
    candidate = gzip.compress(data, mtime=0)
    if change == "compression":
        candidate = candidate[:-7]
    with pytest.raises((ValueError, OSError, EOFError)):
        m.validate_payload(candidate, plan, target)


def test_payload_corrupt_crc(setup):
    _, _, _, plan, target, _ = setup
    blob, _ = m.payload_bytes(plan, target)
    corrupt = blob[:-8] + bytes([blob[-8] ^ 1]) + blob[-7:]
    with pytest.raises(ValueError):
        m.validate_payload(corrupt, plan, target)


@pytest.mark.parametrize("value", [b"-0000001", b"+0000001", b" 0000001", b"0000000g"])
def test_signed_or_nonhex_archive_size_rejected(setup, value):
    p, reference, _, plan, target, _ = setup
    raw = gzip.decompress(reference.read_bytes())
    bad = raw[:54] + value + raw[62:]
    source = p / "bad-header.gz"
    source.write_bytes(gzip.compress(bad))
    with pytest.raises(ValueError):
        m.scan(source)
    blob, _ = m.payload_bytes(plan, target)
    raw = gzip.decompress(blob)
    with pytest.raises(ValueError):
        m.validate_payload(gzip.compress(raw[:54] + value + raw[62:]), plan, target)


def test_stage_failure_does_not_mark_completion(tmp_path):
    c = Campaign(SimpleNamespace(output=tmp_path, root=tmp_path, inputs=tmp_path))
    with pytest.raises(RuntimeError):
        with c.phase("host_composition"):
            raise RuntimeError("synthetic failure")
    assert c.completed == []


def test_base_tampering_rejected_before_publish(setup):
    p, _, base, plan, target, _ = setup
    with base.open("ab") as f:
        f.write(b"changed")
    dst = p / "never-published.gz"
    with pytest.raises(ValueError):
        m.compose(base, dst, plan, target)
    assert not dst.exists()


def test_deadline_before_composition(setup):
    p, _, base, plan, target, _ = setup
    with pytest.raises(TimeoutError):
        m.compose(base, p / "not-published.gz", plan, target, deadline=time.monotonic() - 1)


@pytest.mark.parametrize(
    "variant",
    ["duplicate", "path", "missing_target", "incomplete_manifest", "old_elsewhere", "hardlink"],
)
def test_bad_reference_rejected(setup, variant):
    p, _, _, _, target, entries = setup
    if variant == "duplicate":
        entries = entries + [entries[0]]
    if variant == "path":
        entries = entries + [("../host", 0o100444, b"bad")]
    if variant == "missing_target":
        entries = [x for x in entries if x[0] != "episode/target"]
    if variant == "incomplete_manifest":
        entries = [
            (n, mode, b'{"schema_version":1,"files":{}}' if n == m.MANIFEST else data)
            for n, mode, data in entries
        ]
    if variant == "old_elsewhere":
        entries = entries + [("old-secret-target", 0o100444, target)]
    source = p / "malicious.gz"
    archive(source, entries)
    if variant == "hardlink":
        raw = gzip.decompress(source.read_bytes())
        raw = raw[:38] + b"00000002" + raw[46:]
        # First member is a directory (multiple links allowed); set an actual file's nlink.
        pos = raw.index(b"episode/target\0") - 110
        raw = raw[: pos + 38] + b"00000002" + raw[pos + 46 :]
        source.write_bytes(gzip.compress(raw))
    with pytest.raises(ValueError):
        m.make_base(source, p / "bad-base.gz")


def test_profile_instrumentation_only_in_separate_copy(setup):
    p, _, _, _, _, entries = setup
    init = b"#!/bin/sh\nmount -t proc proc /proc\n/usr/bin/python3 -S /boot-relocate.py\n"
    guest = (
        b"import json\ndef main():\n    try:\n"
        b"        verify_runtime(Path(config.runtime_root), seal_immutable_guest=True)\n"
        b'        s4 = probe(config, prepared_binary="/s4-probe")\n'
        b"    except Exception:\n        raise\n"
    )
    source = p / "instrument-source.gz"
    archive(
        source,
        entries
        + [("init", 0o100555, init), ("code/decept_re/harness/vm_guest.py", 0o100444, guest)],
    )
    original = source.read_bytes()
    dest = p / "instrumented.gz"
    with gzip.open(dest, "wb") as output:
        info = m.scan(source, writer=output, instrument=True)
    assert info["instrumentation"] == ["guest_verification", "init"]
    assert source.read_bytes() == original
    changed = m.scan(dest, captures=("init", "code/decept_re/harness/vm_guest.py"))
    assert (
        b"ROUTE_PROFILE: runtime_begin" in changed["captured"]["code/decept_re/harness/vm_guest.py"]
    )


def test_budget_guard_preserves_reserve(tmp_path):
    args = SimpleNamespace(output=tmp_path, root=tmp_path, inputs=tmp_path)
    c = Campaign(args)
    c.stage_deadline = time.monotonic() + 10
    with pytest.raises(TimeoutError):
        c.need(11)
    c.need(1)


@pytest.mark.parametrize("newline", [b"\n", b"\r\n", b"\r\r\n", b"\r"])
def test_real_supervisor_newline_variants(newline):
    source = (
        b"import json\ndef main():\n    try:\n"
        b"        verify_runtime(Path(config.runtime_root), seal_immutable_guest=True)\n"
        b'        s4 = probe(config, prepared_binary="/s4-probe")\n'
        b"    except Exception:\n        raise\n"
    )
    source = source.replace(b"\n", newline)
    original = bytes(source)
    result = m.instrument_guest_source(source)
    assert source == original
    assert result.count(b"ROUTE_PROFILE:") == 4
    assert b"verify_runtime(Path(config.runtime_root), seal_immutable_guest=True)" in result


def test_changed_security_anchor_is_not_relaxed():
    source = (
        b"import json\ndef main():\n    try:\n"
        b"        verify_runtime(Path(config.runtime_root), seal_immutable_guest=False)\n"
        b'        s4 = probe(config, prepared_binary="/s4-probe")\n'
        b"    except Exception:\n        raise\n"
    )
    with pytest.raises(ValueError):
        m.instrument_guest_source(source)


@pytest.fixture
def reviewed_predecessor(tmp_path):
    allowed = tmp_path / "data/tier0-route-screen"
    previous = allowed / "failed-original"
    previous.mkdir(parents=True)
    summary = dict(
        status="failed",
        terminal_stage="profile_original",
        completed_stages=[],
        error="ValueError: Unknown verification instrumentation anchors",
        model_requests=0,
    )
    ledger = dict(cap_s=10800, status="failed", owner_output=str(previous), elapsed_s=85.515)
    (previous / "SUMMARY.json").write_text(json.dumps(summary))
    (previous / "SUPERVISOR_CLOCK.json").write_text(json.dumps(ledger))
    (previous / "ERROR.log").write_text("old preserved error")
    (allowed / "ALLOWANCE.json").write_text(json.dumps(ledger))
    (tmp_path / "repair.py").write_text("small reviewed repair")
    review = dict(
        status="reviewed_line_ending_instrumentation_repair",
        previous=str(previous),
        cap_s=10800,
        previous_allowance_sha256=m.file_sha(allowed / "ALLOWANCE.json"),
        frozen_previous_files={p.name: m.file_sha(p) for p in previous.iterdir()},
        repaired_sources={"repair.py": m.file_sha(tmp_path / "repair.py")},
        diagnostic_reserved_s=30,
    )
    receipt = tmp_path / "review.json"
    receipt.write_text(json.dumps(review))
    return tmp_path, allowed, previous, receipt


def test_continuation_carries_spending_without_writing_ledger(reviewed_predecessor):
    root, allowed, previous, review = reviewed_predecessor
    before = (allowed / "ALLOWANCE.json").read_bytes()
    state = continuation_state(allowed, previous, review, root)
    assert state["prior_charged_s"] == pytest.approx(115.515)
    assert state["completed_stages_reused"] == []
    assert (allowed / "ALLOWANCE.json").read_bytes() == before
    c = Campaign(
        SimpleNamespace(
            output=previous, root=root, inputs=root, prior_charged_s=state["prior_charged_s"]
        )
    )
    assert 115 <= time.monotonic() - c.started < 117


@pytest.mark.parametrize(
    "changed", ["evidence", "allowance", "source", "extra_file", "summary", "charge"]
)
def test_continuation_rejects_changed_or_unreviewed_state(reviewed_predecessor, changed):
    root, allowed, previous, receipt = reviewed_predecessor
    if changed == "evidence":
        (previous / "ERROR.log").write_text("tampered")
    elif changed == "allowance":
        (allowed / "ALLOWANCE.json").write_text("{}")
    elif changed == "source":
        (root / "repair.py").write_text("unchecked changes")
    elif changed == "extra_file":
        (previous / "new-result").write_text("unexpected")
    elif changed == "summary":
        (previous / "SUMMARY.json").write_text("{}")
    elif changed == "charge":
        review = json.loads(receipt.read_bytes())
        review["diagnostic_reserved_s"] = -1
        receipt.write_text(json.dumps(review))
    with pytest.raises((ValueError, KeyError)):
        continuation_state(allowed, previous, receipt, root)


def test_cleanup_refuses_unowned_path(tmp_path):
    c = Campaign(SimpleNamespace(output=tmp_path, root=tmp_path, inputs=tmp_path))
    p = tmp_path / "important"
    p.write_text("keep")
    with pytest.raises(ValueError):
        c.remove_image(p)
    assert p.read_text() == "keep"


@pytest.mark.parametrize(
    "new,prep,peak,expected",
    [
        (100, 10, 1000, False),
        (70, 20, 1000, True),
        (99, 0, 1000, False),
        (70, 100000, 1000, False),
        (70, 20, 1000000000, False),
    ],
)
def test_measurement_gate_includes_preparation_and_memory(new, prep, peak, expected):
    rows = [dict(route="original", total_s=100, peak_rss=1000) for _ in range(4)]
    rows += [dict(route="candidate", total_s=new, peak_rss=peak) for _ in range(4)]
    assert performance_decision(rows, prep)["useful"] is expected


def test_paging_unknown_is_not_zero():
    assert paging_delta({"unavailable": True}, {"unavailable": True}) == {"unavailable": True}


def test_paging_counter_delta():
    before = dict(
        PagesInputPersec=100, PageReadsPersec=20, Timestamp_PerfTime=100, Frequency_PerfTime=10
    )
    after = dict(
        PagesInputPersec=130, PageReadsPersec=24, Timestamp_PerfTime=200, Frequency_PerfTime=10
    )
    value = paging_delta(before, after)
    assert value["system_pages_read"] == 30 and value["seconds"] == 10


def test_init_timestamp_after_relocation_uses_moved_busybox():
    source = b"#!/bin/sh\nmount -t proc proc /proc\n/usr/bin/python3 -S /boot-relocate.py\n"
    patched = m.instrument_init_source(source)
    assert patched.count(b"ROUTE_PROFILE:") == 3
    assert b"relocate_begin $(/bin/busybox cut" in patched
    assert b"relocate_end $(/guestroot/bin/busybox cut" in patched
    with pytest.raises(ValueError):
        m.instrument_init_source(patched)
    with pytest.raises(ValueError):
        m.instrument_init_source(source.replace(b"/boot-relocate.py", b"/unexpected.py"))


def test_cleanup_waits_for_owned_exit_and_records_inventory():
    from screen_runner import guest_cleanup_report

    calls = []
    process = SimpleNamespace(pid=42, wait=lambda timeout: calls.append(timeout) or 0)
    report = guest_cleanup_report(process, query=lambda: [])
    assert report["passed"] and report["owned_pid"] == 42
    assert report["owned_exit_code"] == 0 and calls == [5]


@pytest.mark.parametrize("pids", [[42], [99], [42, 99]])
def test_cleanup_fails_closed_for_any_live_vm(pids):
    from screen_runner import guest_cleanup_report, enforce_guest_cleanup

    process = SimpleNamespace(pid=42, wait=lambda timeout: 0)
    report = guest_cleanup_report(process, query=lambda: pids)
    assert report["live_pids"] == pids and not report["passed"]
    with pytest.raises(RuntimeError, match="cleanup verification failed"):
        enforce_guest_cleanup(report)
    primary = ValueError("original failure")
    enforce_guest_cleanup(report, primary)
    assert primary.__notes__ and "live_pids" in primary.__notes__[0]


def test_cleanup_timeout_and_inventory_errors_remain_failures():
    from screen_runner import guest_cleanup_report

    def fail(**kwargs):
        raise TimeoutError("still alive")

    def inventory():
        raise OSError("unavailable")

    report = guest_cleanup_report(SimpleNamespace(pid=42, wait=fail), query=inventory)
    assert not report["passed"] and len(report["errors"]) == 2


def test_second_continuation_carries_original_cumulative_clock(reviewed_predecessor):
    root, allowed, previous, receipt = reviewed_predecessor
    summary = json.loads((previous / "SUMMARY.json").read_bytes())
    summary["error"] = "RuntimeError: QEMU remains active after owned guest cleanup; stop screening"
    (previous / "SUMMARY.json").write_text(json.dumps(summary))
    ledger = json.loads((allowed / "ALLOWANCE.json").read_bytes())
    ledger["elapsed_s"] = 274.062
    for path in [allowed / "ALLOWANCE.json", previous / "SUPERVISOR_CLOCK.json"]:
        path.write_text(json.dumps(ledger))
    review = json.loads(receipt.read_bytes())
    review.update(
        status="reviewed_cleanup_liveness_and_relocation_marker_repair",
        diagnostic_reserved_s=60,
        previous_allowance_sha256=m.file_sha(allowed / "ALLOWANCE.json"),
        frozen_previous_files={p.name: m.file_sha(p) for p in previous.iterdir()},
    )
    receipt.write_text(json.dumps(review))
    assert continuation_state(allowed, previous, receipt, root)["prior_charged_s"] == pytest.approx(
        334.062
    )


def test_continuation_rejects_ancestor_tampering(reviewed_predecessor):
    root, allowed, previous, receipt = reviewed_predecessor
    ancestor = allowed / "ancestor.log"
    ancestor.write_text("preserved")
    (previous / "CONTINUATION.json").write_text(
        json.dumps({"frozen_previous_files": {str(ancestor): m.file_sha(ancestor)}})
    )
    review = json.loads(receipt.read_bytes())
    review["frozen_previous_files"] = {p.name: m.file_sha(p) for p in previous.iterdir()}
    receipt.write_text(json.dumps(review))
    ancestor.write_text("changed")
    with pytest.raises(ValueError, match="Ancestor"):
        continuation_state(allowed, previous, receipt, root)


@pytest.fixture
def oracle_setup(setup):
    p, _, _, _, target, entries = setup
    manifest = json.loads(next(data for n, _, data in entries if n == m.MANIFEST))
    del manifest["files"]["task/program"]
    entries = [
        (n, mode, json.dumps(manifest, sort_keys=True).encode() if n == m.MANIFEST else data)
        for n, mode, data in entries
        if n != "runtime/task/program"
    ]
    reference, base = p / "oracle-reference.gz", p / "oracle-base.gz"
    archive(reference, entries)
    plan = m.make_base(reference, base, role="oracle")
    return p, reference, base, plan, target, entries


def test_oracle_payload_matches_canonical_without_analysis_target(oracle_setup):
    p, reference, base, plan, old, entries = oracle_setup
    target = b"\x7fELForacle-new-public-fixture"
    result = m.compose(base, p / "oracle-candidate.gz", plan, target)
    assert "runtime/task/program" not in result["inventory"]
    assert "task/program" not in plan["manifest"]["files"]
    assert all(n not in plan["inventory"] for n in m.TARGETS)
    expected = p / "oracle-expected.gz"
    archive(
        expected,
        [(n, mode, target if n == "episode/target" else data) for n, mode, data in entries],
    )
    assert result["inventory"] == m.scan(expected)["inventory"]
    assert old not in gzip.decompress((p / "oracle-candidate.gz").read_bytes())
    blob, contents = m.payload_bytes(plan, target)
    assert set(contents) == {"episode/target", m.MANIFEST}
    assert m.validate_payload(blob, plan, target)


def test_oracle_rejects_analysis_layout(setup):
    p, reference, _, _, _, _ = setup
    with pytest.raises(ValueError, match="declared guest role"):
        m.make_base(reference, p / "wrong-oracle.gz", role="oracle")


def test_analysis_rejects_oracle_layout(oracle_setup):
    p, reference, _, _, _, _ = oracle_setup
    with pytest.raises(ValueError, match="declared guest role"):
        m.make_base(reference, p / "wrong-analysis.gz", role="analysis")


@pytest.mark.parametrize(
    "change",
    ["injected_target", "claimed_target", "missing_target", "unknown_role", "old_elsewhere"],
)
def test_oracle_layout_rejects_wrong_or_leaking_inputs(oracle_setup, change):
    p, _, _, _, target, entries = oracle_setup
    if change == "injected_target":
        entries += [("runtime/task/program", 0o100500, target)]
    elif change == "claimed_target":
        manifest = json.loads(next(data for n, _, data in entries if n == m.MANIFEST))
        manifest["files"]["task/program"] = hashlib.sha256(target).hexdigest()
        entries = [
            (n, mode, json.dumps(manifest).encode() if n == m.MANIFEST else data)
            for n, mode, data in entries
        ]
    elif change == "missing_target":
        entries = [x for x in entries if x[0] != "episode/target"]
    elif change == "old_elsewhere":
        entries += [("unexpected-copy", 0o100444, target)]
    source = p / "bad-oracle.gz"
    archive(source, entries)
    with pytest.raises(ValueError):
        m.make_base(
            source, p / "bad-base.gz", role="unknown" if change == "unknown_role" else "oracle"
        )


def test_profile_reuse_rebuilds_only_reference_images(tmp_path):
    from screen_runner import reuse_profile

    previous = tmp_path / "previous"
    previous.mkdir()
    out = tmp_path / "new"
    out.mkdir()
    for role in ["analysis", "oracle"]:
        for name in [
            f"PROFILE-{role}.json",
            f"GUEST_PROFILE-{role}.json",
            f"profile-{role}-TIMING.json",
            f"profile-{role}-S4.json",
            f"profile-{role}-CLEANUP.json",
            f"profile-{role}-MEMORY.json",
        ]:
            (previous / name).write_text(json.dumps({"status": "passed", "passed": True}))
    before = {p.name: p.read_bytes() for p in previous.iterdir()}
    calls = []

    def old_image(role, binary, name):
        calls.append((role, binary))
        return out / (name + ".gz"), 1.25

    campaign = Campaign(SimpleNamespace(output=out, root=tmp_path, inputs=tmp_path))
    campaign.stage = "profile_original"
    campaign.binaries = {"cal-tech-005": b"public"}
    campaign.old_image = old_image
    reuse_profile(campaign, previous)
    assert len(calls) == 2 and len(campaign.references) == 2
    assert before == {p.name: p.read_bytes() for p in previous.iterdir()}
    report = json.loads((out / "REUSED_PROFILE.json").read_bytes())
    assert all(not row["vm_boot_repeated"] for row in report.values())


def test_role_repair_continuation_reuses_only_completed_profile(reviewed_predecessor):
    root, allowed, previous, receipt = reviewed_predecessor
    summary = json.loads((previous / "SUMMARY.json").read_bytes())
    summary.update(
        error="ValueError: Reference must contain both declared public targets and manifest",
        terminal_stage="host_composition",
        completed_stages=["profile_original"],
    )
    (previous / "SUMMARY.json").write_text(json.dumps(summary))
    ledger = json.loads((allowed / "ALLOWANCE.json").read_bytes())
    ledger["elapsed_s"] = 675.797
    for path in [allowed / "ALLOWANCE.json", previous / "SUPERVISOR_CLOCK.json"]:
        path.write_text(json.dumps(ledger))
    review = json.loads(receipt.read_bytes())
    review.update(
        status="reviewed_role_specific_composition_repair",
        diagnostic_reserved_s=60,
        previous_allowance_sha256=m.file_sha(allowed / "ALLOWANCE.json"),
        frozen_previous_files={p.name: m.file_sha(p) for p in previous.iterdir()},
    )
    receipt.write_text(json.dumps(review))
    state = continuation_state(allowed, previous, receipt, root)
    assert state["prior_charged_s"] == pytest.approx(735.797)
    assert state["completed_stages_reused"] == ["profile_original"]


@pytest.mark.parametrize(
    "change",
    [
        "duplicate",
        "missing",
        "unexpected",
        "symlink",
        "hardlink",
        "permissions",
        "bytes",
        "manifest",
        "trailer",
        "padding",
        "truncated",
        "compression",
    ],
)
def test_oracle_payload_fail_closed(oracle_setup, change):
    test_payload_fail_closed(oracle_setup, change)


def test_analysis_payload_cannot_be_used_for_oracle(setup, oracle_setup):
    _, _, _, analysis_plan, target, _ = setup
    _, _, _, oracle_plan, _, _ = oracle_setup
    blob, _ = m.payload_bytes(analysis_plan, target)
    with pytest.raises(ValueError):
        m.validate_payload(blob, oracle_plan, target)


@pytest.mark.parametrize("role", ["analysis", "oracle"])
def test_target_identity_probe_executes_against_exact_role_layout(tmp_path, role):
    from screen_runner import target_identity_code
    from contextlib import redirect_stdout

    work = tmp_path / "program"
    work.write_bytes(b"public ELF bytes")
    task = tmp_path / "immutable-program"
    if role == "analysis":
        task.write_bytes(work.read_bytes())
    code = (
        target_identity_code(role)
        .replace("/work/program", work.as_posix())
        .replace("/task/program", task.as_posix())
    )
    output = io.StringIO()
    with redirect_stdout(output):
        exec(compile(code, "identity_probe", "exec"), {})
    assert output.getvalue().strip() == hashlib.sha256(work.read_bytes()).hexdigest()
    if role == "analysis":
        task.write_bytes(b"stale target")
    else:
        task.write_bytes(work.read_bytes())
    with pytest.raises(AssertionError):
        exec(compile(code, "identity_probe", "exec"), {})


def test_unknown_target_probe_role_is_rejected():
    from screen_runner import target_identity_code

    with pytest.raises(ValueError):
        target_identity_code("unknown")


def test_fresh_isolation_entire_stage_uses_role_specific_probe(tmp_path):
    from screen_runner import fresh_isolation, target_identity_code
    from contextlib import contextmanager

    calls = []

    @contextmanager
    def guest(role, image, name):
        calls.append((role, name))
        yield SimpleNamespace(role=role), {}

    def py(g, code):
        if "CARRYOVER_ABSENT" in code:
            return "CARRYOVER_ABSENT"
        if "STATE_CREATED" in code:
            return "STATE_CREATED"
        assert code == target_identity_code(g.role)
        key = "cal-tech-005" if calls[-1][1].endswith("-0") else "cal-tech-001"
        return hashlib.sha256(key.encode()).hexdigest()

    c = SimpleNamespace(
        binaries={k: k.encode() for k in ["cal-tech-005", "cal-tech-001"]},
        candidate_image=lambda role, binary, name: (tmp_path / name, 0, {}),
        guest=guest,
        isolation=lambda *a: None,
        py=py,
        remove_image=lambda p: None,
    )
    fresh_isolation(c)
    assert [role for role, name in calls] == ["analysis", "analysis", "oracle", "oracle"]


def test_recreate_verified_host_bases_without_repeating_parity(setup, oracle_setup, tmp_path):
    from screen_runner import reuse_host_composition

    out = tmp_path / "resume"
    out.mkdir()
    previous = tmp_path / "completed"
    previous.mkdir()
    c = Campaign(SimpleNamespace(output=out, root=tmp_path, inputs=tmp_path))
    c.references = {}
    c.stage = "host_composition"
    for role, fixture in [("analysis", setup), ("oracle", oracle_setup)]:
        _, reference, _, plan, _, _ = fixture
        c.references[role] = reference
        (previous / f"BASE-{role}.json").write_text(
            json.dumps(dict(plan, one_time_preparation_s=2))
        )
        for key in ["cal-tech-005", "cal-tech-001"]:
            (previous / f"PARITY-{role}-{key}.json").write_text('{"passed":true}')
    c.remove_image = lambda p: None
    reuse_host_composition(c, previous)
    assert len(c.bases) == 2
    assert all(plan["one_time_preparation_s"] == 2 for plan in c.bases.values())
    assert (out / "REUSED_COMPOSITION.json").exists()


def test_nested_profile_reuse_follows_original_frozen_reports(tmp_path):
    from screen_runner import reuse_profile

    first = tmp_path / "first"
    first.mkdir()
    previous = tmp_path / "previous"
    previous.mkdir()
    out = tmp_path / "resume"
    out.mkdir()
    report = {}
    for role in ["analysis", "oracle"]:
        names = [
            f"PROFILE-{role}.json",
            f"GUEST_PROFILE-{role}.json",
            f"profile-{role}-TIMING.json",
            f"profile-{role}-S4.json",
            f"profile-{role}-CLEANUP.json",
            f"profile-{role}-MEMORY.json",
        ]
        for name in names:
            (first / name).write_text('{"passed":true,"status":"passed"}')
        report[role] = {
            "original_reports": {str(first / name): m.file_sha(first / name) for name in names}
        }
    (previous / "REUSED_PROFILE.json").write_text(json.dumps(report))
    c = Campaign(SimpleNamespace(output=out, root=tmp_path, inputs=tmp_path))
    c.binaries = {"cal-tech-005": b"public"}
    c.old_image = lambda role, binary, name: (out / name, 1)
    reuse_profile(c, previous)
    assert (
        json.loads((out / "REUSED_PROFILE.json").read_bytes())["oracle"]["original_reports"]
        == report["oracle"]["original_reports"]
    )


def test_oracle_probe_repair_keeps_both_completed_stages_and_clock(reviewed_predecessor):
    root, allowed, previous, receipt = reviewed_predecessor
    summary = json.loads((previous / "SUMMARY.json").read_bytes())
    summary.update(
        terminal_stage="fresh_isolation",
        completed_stages=["profile_original", "host_composition"],
        error="RuntimeError: Guest Python check failed: Traceback (most recent call last):\n  File \"<string>\", line 1, in <module>\n    import hashlib; print(hashlib.sha256(open('/task/program','rb').read()).hexdigest())\n                                         ~~~~^^^^^^^^^^^^^^^^^^^^^^\nFileNotFoundError: [Errno 2] No such file or directory: '/task/program'\n",
    )
    (previous / "SUMMARY.json").write_text(json.dumps(summary))
    ledger = json.loads((allowed / "ALLOWANCE.json").read_bytes())
    ledger["elapsed_s"] = 1058.484
    for p in [allowed / "ALLOWANCE.json", previous / "SUPERVISOR_CLOCK.json"]:
        p.write_text(json.dumps(ledger))
    review = json.loads(receipt.read_bytes())
    review.update(
        status="reviewed_oracle_work_target_probe_repair",
        diagnostic_reserved_s=60,
        previous_allowance_sha256=m.file_sha(allowed / "ALLOWANCE.json"),
        frozen_previous_files={p.name: m.file_sha(p) for p in previous.iterdir()},
    )
    receipt.write_text(json.dumps(review))
    state = continuation_state(allowed, previous, receipt, root)
    assert state["completed_stages_reused"] == ["profile_original", "host_composition"]
    assert state["prior_charged_s"] == pytest.approx(1118.484)
