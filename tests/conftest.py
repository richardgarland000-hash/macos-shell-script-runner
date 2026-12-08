"""Shared fixtures for the Shell Script Runner tests.

The GUI tests need a display (on Linux CI: run under `xvfb-run`). They are skipped
automatically when Tk cannot open a window.
"""
import os
import stat
import sys
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

tk = pytest.importorskip("tkinter", reason="Tkinter is not installed")
import script_runner as s  # noqa: E402  (needs the sys.path entry above)


def make_script(directory, name, body, executable=True):
    """Write a script into `directory` and return its path."""
    path = Path(directory) / name
    path.write_text(body, encoding="utf-8")
    mode = path.stat().st_mode
    path.chmod(mode | (stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH) if executable
               else mode & ~(stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH))
    return path


@pytest.fixture
def app_dirs(tmp_path, monkeypatch):
    """Point every file the app writes (history, saved arguments, fallback logs) at tmp_path."""
    home = tmp_path / "app-data"
    monkeypatch.setattr(s, "APP_DIR", home)
    monkeypatch.setattr(s, "HISTORY_FILE", home / "history.json")
    monkeypatch.setattr(s, "ARGS_FILE", home / "arguments.json")
    monkeypatch.setattr(s, "FALLBACK_LOG_DIR", tmp_path / "fallback-logs")
    return home


@pytest.fixture
def scripts_dir(tmp_path):
    d = tmp_path / "scripts"
    d.mkdir()
    return d


class Harness:
    """Small helper around a running App for driving it from tests."""

    def __init__(self, root, app):
        self.root = root
        self.app = app
        self.dialogs = []  # text of warning/info dialogs the app tried to show

    # -- driving the UI -------------------------------------------------------------
    def update(self):
        self.root.update()

    def open(self, directory):
        self.app.open_directory(str(directory))
        self.update()

    def names(self):
        return list(self.app.script_list.get(0, "end"))

    def select(self, *names):
        """Select scripts by name (as the user would click them)."""
        listed = self.names()
        self.app.script_list.selection_clear(0, "end")
        for name in names:
            self.app.script_list.selection_set(listed.index(name))
        self.app._on_script_select()
        self.update()

    def entries(self):
        return [w for w, kind in self.app._arg_widgets if kind == "entry"]

    def labels(self):
        return [w.cget("text") for w, kind in self.app._arg_widgets if kind == "label"]

    def type_into(self, index, text):
        entry = self.entries()[index]
        self.root.setvar(str(entry.cget("textvariable")), text)
        self.update()

    def wait_until(self, condition, timeout=20.0):
        end = time.time() + timeout
        while time.time() < end:
            self.update()
            if condition():
                return True
            time.sleep(0.02)
        self.update()
        return condition()

    def wait_idle(self, timeout=20.0):
        """Wait until the current run has finished."""
        assert self.wait_until(lambda: not self.app.running, timeout), "run did not finish"

    def output(self):
        return self.app.output.get("1.0", "end")

    def run_selected_and_wait(self):
        self.app.run_selected()
        self.wait_idle()
        return self.output()


@pytest.fixture
def launch(app_dirs, monkeypatch):
    """Factory: start the app (optionally with a pre-existing history) and return a Harness."""
    created = []

    def _launch(history=None):
        if history is not None:
            app_dirs.mkdir(parents=True, exist_ok=True)
            import json
            (app_dirs / "history.json").write_text(json.dumps([str(h) for h in history]))
        try:
            root = tk.Tk()
        except tk.TclError as exc:
            pytest.skip(f"no display available for Tk ({exc})")
        harness = Harness(root, s.App(root))
        monkeypatch.setattr(s.messagebox, "showwarning", lambda t, m, **k: harness.dialogs.append(m))
        monkeypatch.setattr(s.messagebox, "showinfo", lambda t, m, **k: harness.dialogs.append(m))
        monkeypatch.setattr(s.messagebox, "showerror", lambda t, m, **k: harness.dialogs.append(m))
        harness.update()
        created.append(root)
        return harness

    yield _launch
    for root in created:
        try:
            for job in root.tk.splitlist(root.tk.call("after", "info")):
                root.after_cancel(job)
            root.destroy()
        except tk.TclError:
            pass


@pytest.fixture
def gui(launch):
    """A running app with no history."""
    return launch()
