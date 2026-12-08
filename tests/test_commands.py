"""How scripts are started and displayed (no window needed)."""
import os

import script_runner as s


def test_normal_run_starts_the_script_directly():
    assert s.build_command("/x/a.sh", ["one", "two words"]) == ["/x/a.sh", "one", "two words"]


def test_normal_run_without_shebang_uses_bash():
    assert s.build_command("/x/a.sh", ["1"], use_bash=True) == ["/bin/bash", "/x/a.sh", "1"]


def test_administrator_run_goes_through_sudo_with_the_askpass_dialog(monkeypatch):
    monkeypatch.setattr(s, "find_sudo", lambda: "/usr/bin/sudo")
    assert s.build_command("/x/a.sh", ["alice"], as_root=True) == [
        "/usr/bin/sudo", "-A", "--", "/x/a.sh", "alice"]


def test_administrator_run_preserves_exactly_the_sensitive_variables(monkeypatch):
    monkeypatch.setattr(s, "find_sudo", lambda: "/usr/bin/sudo")
    cmd = s.build_command("/x/a.sh", ["alice"], {"SCRIPT_ARG_5": "x", "SCRIPT_ARG_2": "y"}, as_root=True)
    assert cmd == ["/usr/bin/sudo", "-A", "--preserve-env=SCRIPT_ARG_2,SCRIPT_ARG_5",
                   "--", "/x/a.sh", "alice"]


def test_sensitive_values_never_appear_in_a_command(monkeypatch):
    monkeypatch.setattr(s, "find_sudo", lambda: "/usr/bin/sudo")
    cmd = s.build_command("/x/a.sh", ["alice", ""], {"SCRIPT_ARG_2": "hunter2"}, as_root=True)
    assert "hunter2" not in " ".join(cmd)


def test_find_sudo_returns_a_path():
    assert os.path.basename(s.find_sudo()) == "sudo"


def test_has_shebang(tmp_path):
    with_it = tmp_path / "a"; with_it.write_text("#!/bin/sh\n")
    without = tmp_path / "b"; without.write_text("echo\n")
    assert s.has_shebang(str(with_it)) and not s.has_shebang(str(without))


def test_format_args_quotes_values_but_leaves_the_mask_alone():
    assert s.format_args(["alice smith", "", s.MASK, "plain"]) == f"'alice smith' '' {s.MASK} plain"
    assert s.format_args([]) == ""
