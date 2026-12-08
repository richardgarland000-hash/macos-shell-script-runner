"""What the app saves between runs: recent directories and saved (non-sensitive) arguments."""
import json
import os
import stat

import script_runner as s


def test_history_round_trip_is_capped_at_ten(app_dirs):
    dirs = [f"/d{i}" for i in range(15)]
    assert s.save_history(dirs) is None
    assert s.load_history() == dirs[:s.MAX_HISTORY]


def test_history_missing_or_corrupt_file_gives_empty_list(app_dirs):
    assert s.load_history() == []
    app_dirs.mkdir(parents=True)
    (app_dirs / "history.json").write_text("{ not json")
    assert s.load_history() == []
    (app_dirs / "history.json").write_text(json.dumps({"a": 1}))
    assert s.load_history() == []


def test_history_ignores_non_string_entries(app_dirs):
    app_dirs.mkdir(parents=True)
    (app_dirs / "history.json").write_text(json.dumps(["/ok", 5, None, "/also-ok"]))
    assert s.load_history() == ["/ok", "/also-ok"]


def test_arg_state_round_trip(app_dirs):
    state = {"/x/a.sh": {"args": {1: "alice", 3: "note"}, "free": ""},
             "/x/b.sh": {"args": {}, "free": '--name "My Folder"'}}
    assert s.save_arg_state(state) is None
    assert s.load_arg_state() == state


def test_arg_state_drops_empty_records_and_values(app_dirs):
    s.save_arg_state({"/x/a.sh": {"args": {1: ""}, "free": ""}, "/x/b.sh": {"args": {1: "v", 2: ""}, "free": ""}})
    saved = json.loads(s.ARGS_FILE.read_text())
    assert saved == {"/x/b.sh": {"args": {"1": "v"}, "free": ""}}


def test_arg_state_file_is_owner_only(app_dirs):
    s.save_arg_state({"/x/a.sh": {"args": {1: "v"}, "free": ""}})
    assert stat.S_IMODE(os.stat(s.ARGS_FILE).st_mode) == 0o600


def test_arg_state_tolerates_garbage(app_dirs):
    app_dirs.mkdir(parents=True)
    (app_dirs / "arguments.json").write_text("][")
    assert s.load_arg_state() == {}
    (app_dirs / "arguments.json").write_text(json.dumps(
        {"/ok.sh": {"args": {"1": "x", "two": "y", "3": 7}, "free": 5}, "/bad.sh": 3}))
    assert s.load_arg_state() == {"/ok.sh": {"args": {1: "x"}, "free": ""}}
