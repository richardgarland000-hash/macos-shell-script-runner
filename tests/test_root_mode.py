"""Running as administrator, tested with a fake `sudo` so no real privileges are needed.

The fake sudo records its arguments, then behaves like the real one for the options the
runner uses (-A, --preserve-env=..., --) and runs the command as the current user.
"""
import pytest

import script_runner as s
from conftest import make_script

FAKE_SUDO = """#!/bin/sh
echo "$@" >> "$FAKE_SUDO_LOG"
if [ -n "$FAKE_SUDO_FAIL" ]; then
    echo "sudo: no password was provided" >&2
    exit 1
fi
while [ $# -gt 0 ]; do
    case "$1" in
        -A|--preserve-env=*) shift ;;
        --) shift; break ;;
        *) break ;;
    esac
done
exec "$@"
"""

ROOT_SCRIPT = """#!/bin/bash
# argument 1 : Username
# argument 2 : Password
# run as : root
echo "ran: arg1=[$1] argc=$# secret_len=${#SCRIPT_ARG_2}"
"""


@pytest.fixture
def fake_sudo(tmp_path, monkeypatch):
    path = tmp_path / "fake-sudo"
    path.write_text(FAKE_SUDO)
    path.chmod(0o755)
    log = tmp_path / "sudo.log"
    monkeypatch.setattr(s, "find_sudo", lambda: str(path))
    monkeypatch.setenv("FAKE_SUDO_LOG", str(log))
    return log


def fill_in(gui, scripts_dir, name="root.sh", body=ROOT_SCRIPT):
    make_script(scripts_dir, name, body)
    gui.open(scripts_dir)
    gui.select(name)
    if len(gui.entries()) == 2:
        gui.type_into(0, "alice")
        gui.type_into(1, "p@ss word")


def test_the_run_as_marker_starts_the_script_through_sudo(gui, scripts_dir, fake_sudo):
    fill_in(gui, scripts_dir)
    assert "runs as administrator" in gui.app.args_frame.cget("text")
    out = gui.run_selected_and_wait()

    assert "Running as administrator (sudo)" in out
    assert "ran: arg1=[alice] argc=1 secret_len=9" in out        # secret survived the sudo hop
    assert "p@ss word" not in out and "p@ss word" not in fake_sudo.read_text()
    assert fake_sudo.read_text().strip() == (
        f"-A --preserve-env=SCRIPT_ARG_2 -- {scripts_dir / 'root.sh'} alice")


def test_the_log_records_that_the_script_ran_as_administrator(gui, scripts_dir, fake_sudo):
    fill_in(gui, scripts_dir)
    gui.run_selected_and_wait()
    text = next(scripts_dir.glob("root_*.log")).read_text()
    assert "Run as:    administrator (sudo)" in text
    assert "Environment: SCRIPT_ARG_2=********" in text
    assert "p@ss word" not in text


def test_a_script_without_the_marker_runs_normally(gui, scripts_dir, fake_sudo):
    fill_in(gui, scripts_dir, "plain.sh", "#!/bin/bash\necho plain-run\n")
    out = gui.run_selected_and_wait()
    assert "plain-run" in out and "Running as administrator" not in out
    assert not fake_sudo.exists()


def test_the_checkbox_forces_administrator_for_every_selected_script(gui, scripts_dir, fake_sudo):
    fill_in(gui, scripts_dir, "plain.sh", "#!/bin/bash\necho plain-run\n")
    gui.app.root_var.set(True)
    out = gui.run_selected_and_wait()
    assert "plain-run" in out and "Running as administrator (sudo)" in out
    assert fake_sudo.read_text().strip() == f"-A -- {scripts_dir / 'plain.sh'}"


def test_the_password_dialog_is_set_up_even_if_the_sudo_helper_option_is_off(gui, scripts_dir, fake_sudo, monkeypatch):
    seen = {}
    real = gui.app._make_sudo_helpers
    monkeypatch.setattr(gui.app, "_make_sudo_helpers", lambda: seen.setdefault("called", True) and real())
    fill_in(gui, scripts_dir)
    gui.app.sudo_var.set(False)
    gui.run_selected_and_wait()
    assert seen.get("called")


def test_a_refused_or_cancelled_password_means_the_script_does_not_run(gui, scripts_dir, fake_sudo, monkeypatch):
    monkeypatch.setenv("FAKE_SUDO_FAIL", "1")
    fill_in(gui, scripts_dir)
    out = gui.run_selected_and_wait()
    assert "no password was provided" in out and "--- exit code 1 ---" in out
    assert "ran:" not in out


def test_the_runner_never_pretends_a_plain_run_needed_sudo(gui, scripts_dir, fake_sudo):
    fill_in(gui, scripts_dir, "note.sh", "#!/bin/bash\n# NOTE : This script must be run as sudo.\necho hi\n")
    out = gui.run_selected_and_wait()
    assert "hi" in out and "Running as administrator" not in out
