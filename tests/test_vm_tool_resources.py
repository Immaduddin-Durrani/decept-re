"""Cover the measured system-Python / embedded-GDB-Python mismatch."""

import shlex

from decept_re.kaggle.vm_s4_probe import GDB_PROBE_COMMAND, python_resource_dirs


def test_different_gdb_python_gets_its_own_stdlib():
    dependencies = "libpython3.12.so.1.0 => /lib/x86_64-linux-gnu/libpython3.12.so.1.0 (0x123)"
    assert python_resource_dirs("/usr/lib/python3.11", dependencies, "/usr/lib") == [
        "/usr/lib/python3.11",
        "/usr/lib/python3.12",
    ]


def test_same_python_version_is_not_copied_twice():
    assert python_resource_dirs("/usr/lib/python3.12", "libpython3.12.so.1.0", "/usr/lib") == [
        "/usr/lib/python3.12"
    ]


def test_gdb_program_counter_is_quoted_for_the_guest_shell():
    assert "-ex 'x/i $pc'" in GDB_PROBE_COMMAND
    assert "x/i $pc" in shlex.split(GDB_PROBE_COMMAND)
