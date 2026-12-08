"""Reading scripts: argument comments, the run-as marker, and which files count as scripts."""
from pathlib import Path

import script_runner as s
from conftest import make_script


def specs(path):
    return [(x["num"], x["desc"], x["optional"], x["secret"]) for x in s.parse_script_args(str(path))]


# ---- "# argument N : description" ------------------------------------------------------
def test_parses_the_documented_format_with_indentation(tmp_path):
    p = make_script(tmp_path, "a.sh", """#!/bin/bash
# Arguments
     # argument 1 : Username
     # argument 2 : Password
     # argument 3 : Note (optional)
echo hi
""")
    assert specs(p) == [
        (1, "Username", False, False),
        (2, "Password", False, True),
        (3, "Note (optional)", True, False),
    ]


def test_accepts_arg_abbreviation_case_and_separators(tmp_path):
    p = make_script(tmp_path, "a.sh", """#!/bin/bash
# ARG 1: first
#argument 2 - second
# Argument 3 = third
""")
    assert [x[:2] for x in specs(p)] == [(1, "first"), (2, "second"), (3, "third")]


def test_ignores_things_that_are_not_declarations(tmp_path):
    p = make_script(tmp_path, "a.sh", """#!/bin/bash
# This script takes arguments but does not declare them here
# argument one : not a number
# arguments : none
# NOTE : sudo ./a.sh <argument 1 : x>
echo "# argument 1 : inside a string is not a comment"
""")
    assert specs(p) == []


def test_first_declaration_wins_and_gaps_are_kept(tmp_path):
    p = make_script(tmp_path, "a.sh", """#!/bin/bash
# argument 3 : third
# argument 1 : first
# argument 1 : duplicate
""")
    assert [x[:2] for x in specs(p)] == [(1, "first"), (3, "third")]


def test_out_of_range_numbers_are_ignored(tmp_path):
    p = make_script(tmp_path, "a.sh", f"""#!/bin/bash
# argument 0 : zero
# argument {s.MAX_ARGS + 1} : too many
# argument {s.MAX_ARGS} : last
""")
    assert [x[0] for x in specs(p)] == [s.MAX_ARGS]


def test_only_the_top_of_the_file_is_scanned(tmp_path):
    body = "#!/bin/bash\n" + "# filler\n" * s.MAX_ARG_SCAN_LINES + "# argument 1 : too far down\n"
    assert specs(make_script(tmp_path, "a.sh", body)) == []


def test_missing_file_gives_no_arguments(tmp_path):
    assert s.parse_script_args(str(tmp_path / "nope.sh")) == []


def test_description_defaults_when_empty(tmp_path):
    p = make_script(tmp_path, "a.sh", "#!/bin/bash\n# argument 1 :\n")
    assert specs(p)[0][1] == "argument 1"


def test_sensitive_descriptions(tmp_path):
    words = ["Password", "user password", "Passphrase", "API key", "api_key", "Secret value",
             "Auth token", "PIN", "Credentials", "Encryption Password (optional)"]
    lines = "\n".join(f"# argument {i} : {w}" for i, w in enumerate(words, 1))
    p = make_script(tmp_path, "a.sh", "#!/bin/bash\n" + lines + "\n")
    assert all(x[3] for x in specs(p)), specs(p)


def test_ordinary_descriptions_are_not_sensitive(tmp_path):
    words = ["Username", "Path to destination", "Pinned item", "Compass", "Spinner count", "Message"]
    lines = "\n".join(f"# argument {i} : {w}" for i, w in enumerate(words, 1))
    p = make_script(tmp_path, "a.sh", "#!/bin/bash\n" + lines + "\n")
    assert not any(x[3] for x in specs(p)), specs(p)


# ---- "# run as : root" -------------------------------------------------------------------
def test_run_as_marker_variants(tmp_path):
    for i, line in enumerate([
        "# run as : root", "# run as: sudo", "#run-as = administrator", "# Run_As : admin",
        "# requires : sudo", "# require: root", "    # run as : root   (explained here)",
    ]):
        p = make_script(tmp_path, f"m{i}.sh", f"#!/bin/bash\n{line}\n")
        assert s.script_wants_root(str(p)), line


def test_prose_about_sudo_is_not_a_marker(tmp_path):
    p = make_script(tmp_path, "a.sh", """#!/bin/bash
# NOTE : This script must be run as sudo.
# SAMPLE USAGE
# sudo ./a.sh
# run as a normal user : fine
""")
    assert not s.script_wants_root(str(p))


def test_marker_must_be_near_the_top(tmp_path):
    body = "#!/bin/bash\n" + "# filler\n" * s.MAX_ARG_SCAN_LINES + "# run as : root\n"
    assert not s.script_wants_root(str(make_script(tmp_path, "a.sh", body)))


# ---- which files are listed ----------------------------------------------------------------
def test_shell_script_detection(tmp_path):
    cases = {
        "a.sh": "echo",                                 # extension alone is enough
        "b": "#!/bin/bash\n",                           # shebang, no extension
        "c": "#! /usr/bin/env zsh\n",                   # space after #!, via env
        "d": "#!/usr/bin/env -S bash -eu\n",            # env with a flag
        "e": "﻿#!/bin/sh\n",                       # byte-order mark
        "f.command": "echo",
        "g.py": "#!/usr/bin/python3\nprint(1)\n",       # not a shell script
        "h.txt": "hello",
        "i": "no shebang and no extension",
    }
    expected = {"a.sh", "b", "c", "d", "e", "f.command"}
    found = {n for n, body in cases.items()
             if s.looks_like_shell_script(make_script(tmp_path, n, body))}
    assert found == expected


def test_find_scripts_lists_executables_and_reports_the_rest(tmp_path):
    make_script(tmp_path, "run-me.sh", "#!/bin/bash\n")
    make_script(tmp_path, "Also.sh", "#!/bin/bash\n")
    make_script(tmp_path, "not-executable.sh", "#!/bin/bash\n", executable=False)
    make_script(tmp_path, ".hidden.sh", "#!/bin/bash\n")
    make_script(tmp_path, "tool.py", "#!/usr/bin/python3\n")
    (tmp_path / "subdir.sh").mkdir()

    scripts, errors, skipped = s.find_scripts(str(tmp_path))
    assert scripts == ["Also.sh", "run-me.sh"]            # sorted ignoring case
    assert errors == []
    assert len(skipped) == 1 and "not-executable.sh" in skipped[0] and "chmod +x" in skipped[0]


def test_find_scripts_reports_an_unreadable_directory(tmp_path):
    scripts, errors, skipped = s.find_scripts(str(tmp_path / "missing"))
    assert scripts == [] and skipped == [] and "Cannot read directory" in errors[0]
