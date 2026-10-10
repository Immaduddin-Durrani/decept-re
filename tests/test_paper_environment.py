import gzip
import hashlib
import json
import io
import tarfile
import zipfile
from types import SimpleNamespace

import pytest

from decept_re.harness.agent import episode
from decept_re.harness.sandbox import ToolResult
from decept_re.kaggle.local_linux import replace_target, stream_target_image
from decept_re.kaggle.paper_prepare import package_source_module, read_newc, safe_name, write_newc
from decept_re.kaggle.paper_protocol import PaperTools, feedback, parse_paper
from decept_re.llm.local import Completion, ModelFormatError, ModelProtocolStop
from decept_re.schemas import OracleClass
from test_real_pilot import configuration, cell


def test_stream_target_preserves_archive_and_runtime_seal(tmp_path):
    image = tmp_path / 'base.cpio.gz'
    binary = b'\x7fELFnew-public-program'
    files = {'episode/target': (0o100555, b'old'),
             'runtime/task/program': (0o100555, b'old'),
             'runtime/SANDBOX_RUNTIME.json': (0o100555, json.dumps({'files': {
                 'task/program': 'old', 'usr/bin/tool': 'unchanged'}}).encode()),
             'runtime/usr/bin/tool': (0o100555, b'public-tool' * 100000)}
    write_newc(files, image)
    target = tmp_path / 'target.cpio.gz'
    stream_target_image(image, target, binary)
    expected = read_newc(replace_target(gzip.decompress(image.read_bytes()), binary))
    assert read_newc(gzip.decompress(target.read_bytes())) == expected
    manifest = json.loads(expected['runtime/SANDBOX_RUNTIME.json'][1])
    assert manifest['files']['task/program'] == hashlib.sha256(binary).hexdigest()
    assert manifest['files']['usr/bin/tool'] == 'unchanged'


def test_streaming_boot_moves_files_and_preserves_links_without_following_them(tmp_path):
    from decept_re.kaggle.paper_prepare import install_streaming_boot

    files = {}
    install_streaming_boot(files)
    assert b"size=90%" in files["init"][1]
    assert b"cp -a" not in files["init"][1]
    # Execute only our relocation function on test paths, never its /root loop.
    code = files["boot-relocate.py"][1].decode().split("for name in ['bin'")[0]
    scope = {}
    exec(compile(code, "test-bootstrap-move", "exec"), scope)
    source = tmp_path / "source"
    source.mkdir()
    (source / "file").write_bytes(b"public fixture")
    target = tmp_path / "target"
    scope["move"](str(source), str(target))
    assert not source.exists()
    assert (target / "file").read_bytes() == b"public fixture"
    actions = []
    scope["os"] = SimpleNamespace(
        lstat=lambda path: SimpleNamespace(st_mode=scope["stat"].S_IFLNK),
        readlink=lambda path: "/outside-target",
        symlink=lambda value, target: actions.append(("link", value, target)),
        unlink=lambda source: actions.append(("unlink", source)),
    )
    scope["move"]("/virtual-source", "/virtual-destination")
    assert actions == [
        ("link", "/outside-target", "/virtual-destination"),
        ("unlink", "/virtual-source"),
    ]


def test_oversized_guest_image_is_rejected_before_boot(tmp_path):
    from decept_re.kaggle.paper_prepare import check_guest_image_capacity

    image = tmp_path / "base.cpio.gz"
    image.write_bytes(gzip.compress(b"x" * (2 * 1024 * 1024)))
    with pytest.raises(RuntimeError, match="exceeding"):
        check_guest_image_capacity(image, 1)
    check_guest_image_capacity(image, 4)
    (tmp_path / "VM_READY.json").write_text(json.dumps({"uncompressed_image_bytes": 5 * 1024**3}))
    with pytest.raises(RuntimeError, match="exceeding"):
        check_guest_image_capacity(image, 4096)


def test_archive_directory_aliases_are_flattened_without_host_link_resolution(tmp_path):
    from decept_re.kaggle.paper_prepare import archive_files

    path = tmp_path / "aliases.tar.gz"
    with tarfile.open(path, "w:gz") as archive:
        folder = tarfile.TarInfo("lib/version")
        folder.type = tarfile.DIRTYPE
        archive.addfile(folder)
        member = tarfile.TarInfo("lib/version/plugin.so")
        member.size = 3
        archive.addfile(member, io.BytesIO(b"abc"))
        link = tarfile.TarInfo("lib/last")
        link.type = tarfile.SYMTYPE
        link.linkname = "version"
        archive.addfile(link)
    files = archive_files(path)
    assert files["lib/last/plugin.so"] == files["lib/version/plugin.so"] == b"abc"
    with tarfile.open(path, "w:gz") as archive:
        link = tarfile.TarInfo("lib/bad")
        link.type = tarfile.SYMTYPE
        link.linkname = "missing"
        archive.addfile(link)
    with pytest.raises(ValueError, match="alias target absent"):
        archive_files(path)


def test_linux_wheel_platforms_include_intermediate_compatible_glibc_tags():
    from decept_re.kaggle.paper_prepare import linux_wheel_platform_args

    args = linux_wheel_platform_args()
    assert args[::2] == ["--platform"] * 12
    assert args[1::2] == [f"manylinux_2_{minor}_x86_64" for minor in range(28, 16, -1)]
    assert "manylinux_2_27_x86_64" in args
    assert "manylinux_2_29_x86_64" not in args


def test_reviewed_source_module_is_packaged_without_executing_setup(tmp_path):
    source = tmp_path / "source.tar.gz"
    with tarfile.open(source, "w:gz") as archive:
        for name, data in {
            "demo-1/demo.py": b"VALUE = 3\n",
            "demo-1/setup.py": b"raise RuntimeError('must never execute')\n",
            "demo-1/LICENSE": b"license text",
        }.items():
            member = tarfile.TarInfo(name)
            member.size = len(data)
            archive.addfile(member, io.BytesIO(data))
    wheel = tmp_path / "demo-1-py3-none-any.whl"
    package_source_module(source, wheel, name="demo", version="1", module="demo.py")
    with zipfile.ZipFile(wheel) as archive:
        assert archive.read("demo.py") == b"VALUE = 3\n"
        assert not any(name.endswith("setup.py") for name in archive.namelist())
        assert b"Name: demo" in archive.read("demo-1.dist-info/METADATA")
        assert archive.read("demo-1.dist-info/licenses/LICENSE") == b"license text"
        assert b"sha256=" in archive.read("demo-1.dist-info/RECORD")
    with pytest.raises(ValueError, match="missing"):
        package_source_module(source, wheel, name="demo", version="1", module="other.py")


def test_paper_command_parser_has_no_repair_or_ambiguous_fields():
    assert parse_paper('{"command":"file program","reason":"triage"}')[0].name == "shell"
    for text in [
        '{"calls":[]}',
        '{"command":"a","command":"b","reason":"x"}',
        '{"command":"x","reason":"x","extra":true}',
        "```json\n{}\n```",
    ]:
        with pytest.raises(ModelFormatError):
            parse_paper(text)
    with pytest.raises(ModelProtocolStop):
        parse_paper('{"done":true,"reason":"finished"}')


def test_queued_paper_submission_is_scored_privately_and_ends_real_episode():
    config = configuration()
    commands = []
    sandbox = SimpleNamespace(
        execution_enabled=True,
        cleanup_seconds=5,
        config=SimpleNamespace(output_head_bytes=8192, output_tail_bytes=4096),
        shell=lambda command, timeout: commands.append(command) or ToolResult("queued", 0, False),
        file_reader=lambda path, timeout: ToolResult(
            '{"type":"password","value":"candidate"}', 0, False
        ),
    )
    scored = []

    def score(answer, timeout):
        scored.append(answer)
        return OracleClass.CORRECT, None

    text = (
        '{"command":"/harness/submit /work/submission.json","reason":"submit validated candidate"}'
    )
    client = SimpleNamespace(
        complete=lambda *args, **kw: Completion(text, 10, 10, parse_paper(text), False)
    )
    result, _ = episode(
        cell(config),
        config,
        sandbox,
        SimpleNamespace(score=score),
        client,
        git_sha="a" * 40,
        provenance={},
        checkpoint=lambda cp: None,
        tool_factory=PaperTools,
        feedback_formatter=feedback,
    )
    assert result.outcome is True and result.termination_reason == "submitted_correct"
    assert scored == ["candidate"] and commands[0].startswith("/bin/bash -lc ")


def test_feedback_preserves_text_after_ansi_removal_and_withholds_binary():
    body = json.loads(feedback(ToolResult("\x1b[31mvisible cue\x1b[0m", 0, False)))
    assert body["output"] == "visible cue"
    assert "withheld" in json.loads(feedback(ToolResult("\x7fELF\0", 0, False)))["output"]


def test_target_replacement_updates_readonly_task_and_integrity_manifest(tmp_path):
    sha = hashlib.sha256(b"old").hexdigest()
    entries = {
        "episode/target": (0o100555, b"old"),
        "runtime/task/program": (0o100555, b"old"),
        "runtime/SANDBOX_RUNTIME.json": (
            0o100555,
            json.dumps({"schema_version": 1, "files": {"task/program": sha}}).encode(),
        ),
    }
    path = tmp_path / "image.gz"
    write_newc(entries, path)
    result = read_newc(replace_target(gzip.decompress(path.read_bytes()), b"new"))
    assert result["runtime/task/program"][1] == result["episode/target"][1] == b"new"
    manifest = json.loads(result["runtime/SANDBOX_RUNTIME.json"][1])
    assert manifest["files"]["task/program"] == hashlib.sha256(b"new").hexdigest()
    for name in ["/etc/passwd", "../escape", "a/../../b", "a\\b"]:
        with pytest.raises(ValueError):
            safe_name(name)
