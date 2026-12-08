"""End-to-end tests that drive the real window (run under xvfb on Linux)."""
import json
import os
import stat
import sys

import pytest

import script_runner as s
from conftest import make_script

USER_SCRIPT = """#!/bin/bash
# argument 1 : Username
# argument 2 : Password
# argument 3 : Note (optional)
echo "argc=$#"
echo "arg1=[$1] arg2=[$2] arg3=[$3]"
echo "secret length=${#SCRIPT_ARG_2}"
echo "stale=${SCRIPT_ARG_9-unset}"
"""


# ---- startup, layout, history ----------------------------------------------------------------
def test_startup_shows_version_and_hides_empty_history(gui):
    assert f"Shell Script Runner {s.__version__}" in gui.output()
    assert not gui.app.hist_frame.winfo_ismapped()


def test_status_bar_is_on_screen_at_startup_and_after_selecting_a_script(gui, scripts_dir):
    body = "#!/bin/bash\n" + "".join(f"# argument {i} : Field {i}\n" for i in range(1, 9))
    make_script(scripts_dir, "many.sh", body)
    gui.open(scripts_dir)
    gui.select("many.sh")
    assert len(gui.entries()) == 8
    status = gui.app.status
    assert status.winfo_y() + status.winfo_height() <= gui.root.winfo_height()


def test_history_is_shown_at_startup_when_there_is_at_least_one_directory(launch, scripts_dir):
    gui = launch(history=[scripts_dir])
    assert gui.app.hist_frame.winfo_ismapped()
    assert list(gui.app.hist_list.get(0, "end")) == [str(scripts_dir)]


def test_missing_directories_are_dropped_from_history_at_startup(launch, scripts_dir, tmp_path):
    gui = launch(history=[tmp_path / "gone", scripts_dir])
    assert list(gui.app.hist_list.get(0, "end")) == [str(scripts_dir)]


def test_opening_a_directory_puts_it_first_and_keeps_only_ten(launch, tmp_path):
    dirs = []
    for i in range(12):
        d = tmp_path / f"d{i}"; d.mkdir(); dirs.append(d)
    gui = launch()
    for d in dirs:
        gui.open(d)
    shown = list(gui.app.hist_list.get(0, "end"))
    assert shown == [str(d) for d in reversed(dirs)][:10]
    assert json.loads(s.HISTORY_FILE.read_text()) == shown


def test_removing_a_recent_directory_updates_the_list_and_the_saved_file(launch, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"; a.mkdir(); b.mkdir()
    gui = launch(history=[a, b])
    gui.app.hist_list.selection_clear(0, "end")
    gui.app.hist_list.selection_set(1)
    gui.app._remove_selected_history()
    assert list(gui.app.hist_list.get(0, "end")) == [str(a)]
    assert json.loads(s.HISTORY_FILE.read_text()) == [str(a)]
    assert b.exists(), "removing from the list must never delete the directory"


def test_removing_the_last_recent_directory_hides_the_list(launch, tmp_path):
    a = tmp_path / "a"; a.mkdir()
    gui = launch(history=[a])
    gui.app.hist_list.selection_set(0)
    gui.app._remove_selected_history()
    gui.update()
    assert not gui.app.hist_frame.winfo_ismapped()


# ---- listing ---------------------------------------------------------------------------------------
def test_lists_executable_scripts_and_explains_the_ones_it_skips(gui, scripts_dir):
    make_script(scripts_dir, "ok.sh", "#!/bin/bash\n")
    make_script(scripts_dir, "locked.sh", "#!/bin/bash\n", executable=False)
    gui.open(scripts_dir)
    assert gui.names() == ["ok.sh"]
    assert "locked.sh (not executable; fix with: chmod +x 'locked.sh')" in gui.output()


# ---- arguments panel -----------------------------------------------------------------------------------
def test_declared_arguments_become_labeled_fields_and_secrets_are_masked(gui, scripts_dir):
    make_script(scripts_dir, "user.sh", USER_SCRIPT)
    gui.open(scripts_dir)
    gui.select("user.sh")
    assert gui.labels()[0] == "Argument 1: Username"
    assert "SCRIPT_ARG_2" in gui.labels()[1]               # tells the user how it is delivered
    shown = [str(e.cget("show")) for e in gui.entries()]
    assert shown == ["", "•", ""]


def test_required_arguments_block_the_run_and_optional_ones_do_not(gui, scripts_dir):
    make_script(scripts_dir, "user.sh", USER_SCRIPT)
    gui.open(scripts_dir)
    gui.select("user.sh")
    gui.app.run_selected()
    assert not gui.app.running
    msg = gui.dialogs[-1]
    assert "Username" in msg and "Password" in msg and "Note" not in msg


def test_arguments_are_passed_and_the_secret_goes_through_the_environment(gui, scripts_dir, monkeypatch):
    monkeypatch.setenv("SCRIPT_ARG_9", "left-over-from-the-shell")
    make_script(scripts_dir, "user.sh", USER_SCRIPT)
    gui.open(scripts_dir)
    gui.select("user.sh")
    gui.type_into(0, "alice smith")
    gui.type_into(1, "p@ss word")
    out = gui.run_selected_and_wait()

    assert "argc=1" in out and "arg1=[alice smith] arg2=[] arg3=[]" in out   # password not in argv
    assert "secret length=9" in out                                       # ...but delivered
    assert "stale=unset" in out                                           # inherited SCRIPT_ARG_* removed
    assert "Environment: SCRIPT_ARG_2=********" in out
    assert "p@ss word" not in out


def test_optional_argument_is_passed_when_filled_and_keeps_its_position(gui, scripts_dir):
    make_script(scripts_dir, "user.sh", USER_SCRIPT)
    gui.open(scripts_dir)
    gui.select("user.sh")
    gui.type_into(0, "alice"); gui.type_into(1, "pw"); gui.type_into(2, "hello")
    out = gui.run_selected_and_wait()
    assert "argc=3" in out and "arg3=[hello]" in out


def test_the_secret_is_never_written_to_disk_but_other_values_are_remembered(gui, launch, scripts_dir):
    make_script(scripts_dir, "user.sh", USER_SCRIPT)
    gui.open(scripts_dir)
    gui.select("user.sh")
    gui.type_into(0, "alice"); gui.type_into(1, "TOP-SECRET-VALUE")
    gui.run_selected_and_wait()

    on_disk = "\n".join(p.read_text() for p in [s.ARGS_FILE, s.HISTORY_FILE] if p.exists())
    on_disk += "\n".join(p.read_text() for p in scripts_dir.glob("*.log"))
    assert "TOP-SECRET-VALUE" not in on_disk
    assert "alice" in s.ARGS_FILE.read_text()
    assert stat.S_IMODE(os.stat(s.ARGS_FILE).st_mode) == 0o600

    # a fresh start remembers the username but not the password
    again = launch()
    again.open(scripts_dir)
    again.select("user.sh")
    assert [e.get() for e in again.entries()] == ["alice", "", ""]


def test_values_survive_switching_between_scripts(gui, scripts_dir):
    make_script(scripts_dir, "user.sh", USER_SCRIPT)
    make_script(scripts_dir, "other.sh", "#!/bin/bash\n")
    gui.open(scripts_dir)
    gui.select("user.sh")
    gui.type_into(0, "alice"); gui.type_into(1, "pw")
    gui.select("other.sh")
    gui.select("user.sh")
    assert [e.get() for e in gui.entries()][:2] == ["alice", "pw"]


def test_scripts_without_declared_arguments_get_a_free_form_box_that_honours_quotes(gui, scripts_dir):
    make_script(scripts_dir, "plain.sh", '#!/bin/bash\necho "argc=$#"\nfor a in "$@"; do echo "[$a]"; done\n')
    gui.open(scripts_dir)
    gui.select("plain.sh")
    assert len(gui.entries()) == 1
    gui.type_into(0, '--name "My Folder" -v')
    out = gui.run_selected_and_wait()
    assert "argc=3" in out and "[My Folder]" in out


def test_an_unmatched_quote_is_reported_and_nothing_runs(gui, scripts_dir):
    make_script(scripts_dir, "plain.sh", "#!/bin/bash\necho should-not-run\n")
    gui.open(scripts_dir)
    gui.select("plain.sh")
    gui.type_into(0, '"unterminated')
    gui.app.run_selected()
    assert not gui.app.running and "unmatched quote" in gui.dialogs[-1]
    assert "should-not-run" not in gui.output()


def test_missing_numbers_in_the_declaration_are_passed_as_empty_arguments(gui, scripts_dir):
    make_script(scripts_dir, "gap.sh", '#!/bin/bash\n# argument 1 : first\n# argument 3 : third\n'
                                       'echo "argc=$#"; for a in "$@"; do echo "[$a]"; done\n')
    gui.open(scripts_dir)
    gui.select("gap.sh")
    gui.type_into(0, "x"); gui.type_into(1, "z")
    out = gui.run_selected_and_wait()
    assert "argc=3" in out and "[x]\n[]\n[z]" in out


def test_run_all_is_blocked_if_any_script_still_needs_required_arguments(gui, scripts_dir):
    make_script(scripts_dir, "a.sh", "#!/bin/bash\necho a-ran\n")
    make_script(scripts_dir, "needs.sh", "#!/bin/bash\n# argument 1 : Thing\necho ran\n")
    gui.open(scripts_dir)
    gui.app.run_all()
    assert not gui.app.running
    assert "needs.sh" in gui.dialogs[-1] and "a.sh:" not in gui.dialogs[-1]
    assert "a-ran" not in gui.output()


def test_selecting_several_scripts_explains_each_uses_its_own_arguments(gui, scripts_dir):
    make_script(scripts_dir, "a.sh", "#!/bin/bash\n# argument 1 : x\n")
    make_script(scripts_dir, "b.sh", "#!/bin/bash\n")
    gui.open(scripts_dir)
    gui.select("a.sh", "b.sh")
    assert "2 scripts selected" in gui.labels()[0] and "a.sh (1)" in gui.labels()[0]


# ---- running, logs, stopping ------------------------------------------------------------------------------
def test_output_exit_code_and_log_file(gui, scripts_dir):
    make_script(scripts_dir, "boom.sh", "#!/bin/bash\necho out; echo err >&2; exit 3\n")
    gui.open(scripts_dir)
    gui.select("boom.sh")
    out = gui.run_selected_and_wait()
    assert "out\n" in out and "err\n" in out and "--- exit code 3 ---" in out

    logs = list(scripts_dir.glob("boom_*.log"))
    assert len(logs) == 1
    text = logs[0].read_text()
    assert text.startswith(f"Script:    {scripts_dir / 'boom.sh'}\n")
    assert "Exit code: 3" in text and "out\nerr\n" in text
    assert "Saved results to" in out


def test_logs_never_overwrite_each_other(gui, scripts_dir):
    make_script(scripts_dir, "quick.sh", "#!/bin/bash\necho hi\n")
    gui.open(scripts_dir)
    gui.select("quick.sh")
    for _ in range(3):
        gui.run_selected_and_wait()
    assert len(list(scripts_dir.glob("quick_*.log"))) == 3


@pytest.mark.skipif(not hasattr(os, "geteuid") or os.geteuid() == 0, reason="root ignores directory permissions")
def test_log_goes_to_the_fallback_folder_when_the_directory_is_read_only(gui, scripts_dir):
    make_script(scripts_dir, "quick.sh", "#!/bin/bash\necho hi\n")
    gui.open(scripts_dir)
    gui.select("quick.sh")
    scripts_dir.chmod(0o555)
    try:
        out = gui.run_selected_and_wait()
    finally:
        scripts_dir.chmod(0o755)
    assert "Could not save the log in" in out and "fallback location" in out
    assert list(s.FALLBACK_LOG_DIR.glob("quick_*.log"))


def test_a_script_without_a_shebang_is_run_with_bash(gui, scripts_dir):
    make_script(scripts_dir, "bare.sh", "echo ran-with-bash\n")
    gui.open(scripts_dir)
    gui.select("bare.sh")
    out = gui.run_selected_and_wait()
    assert "ran-with-bash" in out and "--- exit code 0 ---" in out


def test_scripts_run_in_their_own_directory_with_stdin_closed(gui, scripts_dir):
    make_script(scripts_dir, "where.sh", '#!/bin/bash\npwd\nread -r line; echo "read exit=$?"\n')
    gui.open(scripts_dir)
    gui.select("where.sh")
    out = gui.run_selected_and_wait()
    assert os.path.realpath(str(scripts_dir)) in [os.path.realpath(l) for l in out.splitlines()]
    assert "read exit=1" in out          # end-of-file, not a hang


def test_stop_ends_a_running_script_and_its_children(gui, scripts_dir):
    make_script(scripts_dir, "slow.sh", "#!/bin/bash\necho started\nsleep 60\necho finished\n")
    gui.open(scripts_dir)
    gui.select("slow.sh")
    gui.app.run_selected()
    assert gui.wait_until(lambda: "started" in gui.output())
    gui.app.stop()
    gui.wait_idle(timeout=15)
    out = gui.output()
    assert "stopped by user" in out and "finished" not in out


def test_a_script_that_ignores_the_stop_request_is_force_killed(gui, scripts_dir, monkeypatch):
    monkeypatch.setattr(s, "STOP_GRACE_SECONDS", 1.0)
    make_script(scripts_dir, "stubborn.sh", "#!/bin/bash\ntrap '' TERM\necho started\nsleep 60\necho finished\n")
    gui.open(scripts_dir)
    gui.select("stubborn.sh")
    gui.app.run_selected()
    assert gui.wait_until(lambda: "started" in gui.output())
    gui.app.stop()
    gui.wait_idle(timeout=15)
    out = gui.output()
    assert "force-killed" in out and "finished" not in out


def test_run_all_runs_every_script_in_order(gui, scripts_dir):
    make_script(scripts_dir, "a.sh", "#!/bin/bash\necho first-one\n")
    make_script(scripts_dir, "b.sh", "#!/bin/bash\necho second-one\n")
    gui.open(scripts_dir)
    gui.app.run_all()
    gui.wait_idle()
    out = gui.output()
    assert out.index("first-one") < out.index("second-one")


# ---- Edit... (Open With) ----------------------------------------------------------------------------------------
def _fake_macos_tools(tmp_path, monkeypatch, chooser_body):
    osa = tmp_path / "fake-osascript"; osa.write_text("#!/bin/sh\n" + chooser_body + "\n"); osa.chmod(0o755)
    opn = tmp_path / "fake-open"; opn.write_text('#!/bin/sh\necho "$@" > "$OPEN_LOG"\n'); opn.chmod(0o755)
    monkeypatch.setattr(s, "OSASCRIPT", str(osa))
    monkeypatch.setattr(s, "OPEN_CMD", str(opn))
    monkeypatch.setenv("OPEN_LOG", str(tmp_path / "open.log"))
    return tmp_path / "open.log"


def test_edit_opens_the_selected_script_with_the_application_the_user_picks(gui, scripts_dir, tmp_path, monkeypatch):
    log = _fake_macos_tools(tmp_path, monkeypatch, 'echo "/Applications/TextEdit.app/"')
    make_script(scripts_dir, "a.sh", "#!/bin/bash\n")
    gui.open(scripts_dir)
    gui.select("a.sh")
    gui.app.edit_selected()
    assert gui.wait_until(lambda: "Opened a.sh with TextEdit.app" in gui.output())
    assert log.read_text().strip() == f"-a /Applications/TextEdit.app/ {scripts_dir / 'a.sh'}"


def test_edit_cancelled_in_the_chooser_just_says_so(gui, scripts_dir, tmp_path, monkeypatch):
    log = _fake_macos_tools(tmp_path, monkeypatch, 'echo "execution error: User canceled. (-128)" >&2; exit 1')
    make_script(scripts_dir, "a.sh", "#!/bin/bash\n")
    gui.open(scripts_dir)
    gui.select("a.sh")
    gui.app.edit_selected()
    assert gui.wait_until(lambda: gui.app.status.cget("text") == "Edit cancelled")
    assert not log.exists()


def test_edit_without_a_selection_asks_for_one(gui, scripts_dir):
    make_script(scripts_dir, "a.sh", "#!/bin/bash\n")
    gui.open(scripts_dir)
    gui.app.edit_selected()
    assert "Select one or more scripts" in gui.dialogs[-1]


# ---- appearance -------------------------------------------------------------------------------------------------------
def test_light_and_dark_palettes_are_applied_to_every_widget(gui, scripts_dir, monkeypatch):
    make_script(scripts_dir, "user.sh", USER_SCRIPT)
    gui.open(scripts_dir)
    gui.select("user.sh")
    for name in ("dark", "light", "dark"):
        monkeypatch.setattr(gui.app, "_detect_theme", lambda n=name: n)
        gui.app._apply_theme()
        t = s.THEMES[name]
        assert gui.app.output.cget("bg") == t["out_bg"]
        assert gui.app.script_list.cget("bg") == t["list_bg"]
        assert gui.entries()[0].cget("bg") == t["list_bg"]
        assert gui.app.output.tag_cget("error", "foreground") == t["error"]
