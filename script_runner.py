#!/usr/bin/env python3
"""
Shell Script Runner for macOS

- Lists the executable shell scripts in a directory
- Runs the selected scripts (or all of them) and shows live output in a window
- Saves each run's output as a .log file in the same directory as the script
- Remembers the last 10 directories and shows them at startup (if any exist)
- Right-click a recent directory to remove it from the list
- "Edit..." opens the selected script(s) in an application you choose (Open With)
- Reads "# argument N : description" comments in a script, shows one labeled field per
  argument, and passes the values you enter when the script is run
- Sensitive arguments (password, secret, token, ...) are NOT put on the command line, where
  other users could see them in `ps`. They are masked, never saved, and handed to the
  script as the environment variable SCRIPT_ARG_<N> (N = the argument number), e.g.
      # argument 2 : Password          ->   read it in the script with "$SCRIPT_ARG_2"
  To also support running the script by hand:  PASSWORD="${SCRIPT_ARG_2:-$2}"
- Scripts that must run as root: add a "# run as : root" comment (or "# requires : sudo") to
  the script, or tick "Run as administrator" to run every selected script that way. The
  script is started with `sudo -A`, so the standard macOS password dialog appears.

Requires Python 3.8+ with Tkinter (included with the python.org installer).
Homebrew users: brew install python-tk

Licensed under the MIT License (see the LICENSE file).
"""

__version__ = "1.0.0"

# --------------------------------------------------------------------------
# Imports
# --------------------------------------------------------------------------
import argparse
import errno
import json
import os
import queue
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, scrolledtext


# --------------------------------------------------------------------------
# Variables
# --------------------------------------------------------------------------
APP_DIR = Path.home() / "Library" / "Application Support" / "ShellScriptRunner"
HISTORY_FILE = APP_DIR / "history.json"
MAX_HISTORY = 10
FALLBACK_LOG_DIR = Path.home() / "Library" / "Logs" / "ShellScriptRunner"
ARGS_FILE = APP_DIR / "arguments.json"

# "# argument 1 : Username"  (also "# arg 2: ..." and "#argument 3 - ..."), case-insensitive.
# Only the first MAX_ARG_SCAN_LINES lines of a script are read.
ARG_COMMENT_RE = re.compile(r"^\s*#+\s*arg(?:ument)?\s*(\d+)\s*[:=\-]\s*(.*?)\s*$", re.IGNORECASE)
OPTIONAL_RE = re.compile(r"\boptional\b", re.IGNORECASE)
# Arguments whose description matches this are masked and are never written to disk.
SENSITIVE_RE = re.compile(r"passw|passphrase|secret|token|\bpin\b|api[ _-]?key|credential", re.IGNORECASE)
MAX_ARG_SCAN_LINES = 300
MAX_ARGS = 50
STOP_GRACE_SECONDS = 5.0  # how long a script gets to react to Stop before it is force-killed
MASK = "********"  # shown instead of sensitive argument values
SECRET_ENV_PREFIX = "SCRIPT_ARG_"  # sensitive argument N is passed as SCRIPT_ARG_N
# "# run as : root", "# run as: sudo", "# requires : administrator" ...
RUN_AS_RE = re.compile(
    r"^\s*#+\s*(?:run[ _-]?as|requires?)\s*[:=\-]\s*(?:root|sudo|admin(?:istrator)?)\b", re.IGNORECASE
)

SHELL_NAMES = {"sh", "bash", "zsh", "dash", "ksh"}
SHELL_EXTS = {".sh", ".bash", ".zsh", ".command"}

# Colors for the widgets whose colors are set by this program (the native macOS
# buttons already follow the system appearance). Picked automatically at startup and
# whenever the macOS appearance changes while the program is open.
THEMES = {
    "light": {
        "fg": "#1d1d1f", "list_bg": "#ffffff", "list_fg": "#000000",
        "sel_bg": "#0a5fb4", "sel_fg": "#ffffff", "out_bg": "#ffffff", "out_fg": "#000000",
        "info": "#0a5fb4", "error": "#c01c28",
    },
    "dark": {
        "fg": "#f2f2f7", "list_bg": "#1e1e1e", "list_fg": "#f2f2f7",
        "sel_bg": "#2f6fd0", "sel_fg": "#ffffff", "out_bg": "#1e1e1e", "out_fg": "#f2f2f7",
        "info": "#6cb6ff", "error": "#ff8a80",
    },
}

# macOS tools used by the "Edit..." (Open With) button
OSASCRIPT = "/usr/bin/osascript"
OPEN_CMD = "/usr/bin/open"
CHOOSE_APP_APPLESCRIPT = [
    "with timeout of 3600 seconds",
    'set theApp to choose application with title "Open With" '
    'with prompt "Choose an application to open the selected script(s):" as alias',
    "return POSIX path of theApp",
    "end timeout",
]

# Scripts run without a terminal, so `sudo` cannot ask for a password on its own.
# When "Allow sudo password prompt" is ticked, a tiny `sudo` wrapper (placed first on
# PATH for the script) adds `-A`, and sudo then calls this helper, which shows the
# standard macOS password dialog. The password goes straight from the dialog to sudo;
# it is never stored or passed through this program.
ASKPASS_SCRIPT = """#!/bin/sh
exec /usr/bin/osascript -e 'text returned of (display dialog "A script is asking for your administrator password (sudo):" default answer "" with hidden answer with icon caution buttons {"Cancel", "OK"} default button "OK")'
"""

# Leaves sudo alone if the script already uses -A, -S or -n.
SUDO_SHIM = """#!/bin/sh
for a in "$@"; do
  case "$a" in
    -A|-S|-n|--askpass|--stdin|--non-interactive) exec "@REAL_SUDO@" "$@" ;;
    -*) ;;
    *) break ;;
  esac
done
exec "@REAL_SUDO@" -A "$@"
"""


# --------------------------------------------------------------------------
# Directory history functions
# --------------------------------------------------------------------------
def load_history():
    """Return the saved directory list, tolerating a missing/corrupt file."""
    try:
        with open(HISTORY_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, list):
            return [d for d in data if isinstance(d, str)][:MAX_HISTORY]
    except FileNotFoundError:
        pass
    except (OSError, ValueError) as exc:
        print(f"Warning: could not read history file: {exc}")
    return []


def save_history(history):
    """Write history atomically. Returns an error string or None."""
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        tmp = HISTORY_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(history[:MAX_HISTORY], f, indent=2)
        os.replace(tmp, HISTORY_FILE)
        return None
    except OSError as exc:
        return str(exc)


# --------------------------------------------------------------------------
# Script discovery functions
# --------------------------------------------------------------------------
def looks_like_shell_script(path):
    """True if the file has a shell extension or a shell shebang line."""
    if path.suffix.lower() in SHELL_EXTS:
        return True
    with open(path, "rb") as f:  # may raise OSError; caller handles it
        first = f.readline(256)
    first = first.lstrip(b"\xef\xbb\xbf")  # tolerate a UTF-8 BOM
    if not first.startswith(b"#!"):
        return False
    parts = first[2:].decode("utf-8", errors="replace").split()
    if not parts:
        return False
    interp = os.path.basename(parts[0])
    if interp == "env":
        rest = [p for p in parts[1:] if not p.startswith("-")]
        interp = rest[0] if rest else ""
    return interp in SHELL_NAMES


def find_scripts(directory):
    """Return (script names, error strings, skipped-script notes)."""
    scripts, errors, skipped = [], [], []
    try:
        entries = sorted(Path(directory).iterdir(), key=lambda p: p.name.lower())
    except OSError as exc:
        return [], [f"Cannot read directory: {exc}"], []
    for entry in entries:
        if entry.name.startswith("."):
            continue
        try:
            if not entry.is_file():
                continue
            if not looks_like_shell_script(entry):
                continue
            if os.access(entry, os.X_OK):
                scripts.append(entry.name)
            else:
                skipped.append(f"{entry.name} (not executable; fix with: chmod +x '{entry.name}')")
        except OSError as exc:
            errors.append(f"Cannot read {entry.name}: {exc}")
    return scripts, errors, skipped


# --------------------------------------------------------------------------
# Script argument functions
# --------------------------------------------------------------------------
def parse_script_args(path):
    """Read "# argument N : description" comments near the top of a script.
    Returns a list of dicts sorted by number: num, desc, optional, secret."""
    specs = {}
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for lineno, line in enumerate(f):
                if lineno >= MAX_ARG_SCAN_LINES:
                    break
                m = ARG_COMMENT_RE.match(line)
                if not m:
                    continue
                num = int(m.group(1))
                if not 1 <= num <= MAX_ARGS or num in specs:
                    continue
                desc = m.group(2) or f"argument {num}"
                specs[num] = {
                    "num": num,
                    "desc": desc,
                    "optional": bool(OPTIONAL_RE.search(desc)),
                    "secret": bool(SENSITIVE_RE.search(desc)),
                }
    except OSError:
        return []
    return [specs[n] for n in sorted(specs)]


def script_wants_root(path):
    """True if the script has a '# run as : root' (or '# requires : sudo') comment near the top."""
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            for lineno, line in enumerate(f):
                if lineno >= MAX_ARG_SCAN_LINES:
                    break
                if RUN_AS_RE.match(line):
                    return True
    except OSError:
        pass
    return False


def find_sudo():
    if os.path.exists("/usr/bin/sudo"):
        return "/usr/bin/sudo"
    return shutil.which("sudo") or "/usr/bin/sudo"


def has_shebang(path):
    try:
        with open(path, "rb") as f:
            return f.read(2) == b"#!"
    except OSError:
        return True  # let the normal error handling report the problem


def build_command(path, script_args=(), script_env=None, as_root=False, use_bash=False):
    """Return the argv used to start a script.

    Normal runs start the script directly. Administrator runs go through `sudo -A` (ask for
    the password with the macOS dialog); sudo clears the environment, so the sensitive
    argument variables (SCRIPT_ARG_<N>) are named explicitly with --preserve-env."""
    base = ["/bin/bash", path] if use_bash else [path]
    if not as_root:
        return [*base, *script_args]
    cmd = [find_sudo(), "-A"]
    if script_env:
        cmd.append("--preserve-env=" + ",".join(sorted(script_env)))
    return [*cmd, "--", *base, *script_args]


def format_args(shown_args):
    """Shell-style display of an argument list; the mask is left unquoted."""
    return " ".join(a if a == MASK else shlex.quote(a) for a in shown_args)


def load_arg_state():
    """Return {script path: {"args": {n: text}, "free": text}}; tolerates a missing/corrupt file."""
    try:
        with open(ARGS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as exc:
        print(f"Warning: could not read saved arguments: {exc}")
        return {}
    state = {}
    if isinstance(data, dict):
        for path, rec in data.items():
            if not (isinstance(path, str) and isinstance(rec, dict)):
                continue
            args = {}
            raw = rec.get("args")
            for k, v in (raw.items() if isinstance(raw, dict) else []):
                if isinstance(v, str) and str(k).isdigit():
                    args[int(k)] = v
            free = rec.get("free", "")
            state[path] = {"args": args, "free": free if isinstance(free, str) else ""}
    return state


def save_arg_state(state):
    """Write saved arguments atomically (owner-only). Returns an error string or None."""
    try:
        APP_DIR.mkdir(parents=True, exist_ok=True)
        data = {}
        for path, rec in state.items():
            args = {str(n): v for n, v in rec.get("args", {}).items() if v}
            free = rec.get("free", "")
            if args or free:
                data[path] = {"args": args, "free": free}
        tmp = ARGS_FILE.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.chmod(tmp, 0o600)
        os.replace(tmp, ARGS_FILE)
        return None
    except OSError as exc:
        return str(exc)


# --------------------------------------------------------------------------
# GUI interface
# --------------------------------------------------------------------------
class App:
    def __init__(self, root):
        self.root = root
        root.title("Shell Script Runner")

        self.history = [d for d in load_history() if os.path.isdir(d)]
        self.directory = None
        self.msgs = queue.Queue()
        self.stop_event = threading.Event()
        self.proc_lock = threading.Lock()
        self.current_proc = None
        self.current_as_root = False
        self.running = False
        self.run_env = None
        self.arg_state = load_arg_state()   # saved on disk (never holds sensitive values)
        self.secret_values = {}             # sensitive values: this session only
        self.arg_dirty = False
        self._arg_flush_job = None
        self._arg_widgets = []
        self.arg_body = None

        self._build_ui()
        self._refresh_history_list()
        self._append(
            f"Shell Script Runner {__version__} (Python {sys.version.split()[0]} / Tk {tk.TkVersion}) - ready. "
            "Choose a directory to begin.\n",
            "info",
        )
        if tk.TkVersion < 8.6:
            self._append(
                "WARNING: this Python uses an old Tk (< 8.6) that often draws blank or "
                "broken windows on current macOS. Use Python from python.org or Homebrew "
                "(brew install python-tk) and select it in VS Code.\n",
                "error",
            )
        self.root.after(50, self._poll_queue)

    # ---- UI construction -------------------------------------------------
    def _build_ui(self):
        top = tk.Frame(self.root)
        top.pack(fill="x", padx=10, pady=(10, 4))
        tk.Button(top, text="Choose Directory…", command=self.choose_directory).pack(side="left")
        self.dir_title = tk.Label(top, text="Selected directory:", font=("Helvetica", 12, "bold"))
        self.dir_title.pack(side="left", padx=(12, 4))
        self.dir_label = tk.Label(
            top, text="(none selected)", anchor="w", font=("Menlo", 11)
        )
        self.dir_label.pack(side="left", fill="x", expand=True)

        # Recent directories (hidden when the history is empty)
        self.hist_frame = tk.LabelFrame(
            self.root, text="Recent directories (double-click to open, right-click to remove)"
        )
        self.hist_list = tk.Listbox(
            self.hist_frame, height=5, activestyle="none", exportselection=False,
        )
        self.hist_list.pack(fill="x", padx=6, pady=6)
        self.hist_list.bind("<Double-Button-1>", self._on_history_pick)
        self.hist_list.bind("<Return>", self._on_history_pick)
        self.hist_list.bind("<Delete>", self._remove_selected_history)
        self.hist_list.bind("<BackSpace>", self._remove_selected_history)

        # Right-click menu. On macOS the right button is Button-2 (Button-3 elsewhere);
        # Control-click is also supported.
        self.hist_menu = tk.Menu(self.root, tearoff=0)
        self.hist_menu.add_command(label="Open", command=self._on_history_pick)
        self.hist_menu.add_command(label="Remove from list", command=self._remove_selected_history)
        for seq in ("<Button-2>", "<Button-3>", "<Control-Button-1>"):
            self.hist_list.bind(seq, self._on_history_right_click)

        self.script_frame = tk.LabelFrame(self.root, text="Executable shell scripts")
        self.script_frame.pack(fill="x", padx=10, pady=4)
        self.script_list = tk.Listbox(
            self.script_frame, height=8, selectmode=tk.EXTENDED, exportselection=False,
        )
        sb = tk.Scrollbar(self.script_frame, command=self.script_list.yview)
        self.script_list.config(yscrollcommand=sb.set)
        self.script_list.pack(side="left", fill="x", expand=True, padx=(6, 0), pady=6)
        sb.pack(side="left", fill="y", pady=6, padx=(0, 6))
        self.script_list.bind("<Double-Button-1>", lambda e: self.run_selected())
        self.script_list.bind("<<ListboxSelect>>", self._on_script_select)

        # Arguments for the selected script (read from its "# argument N : ..." comments)
        self.args_frame = tk.LabelFrame(self.root, text="Arguments")
        self.args_frame.pack(fill="x", padx=10, pady=4)

        btns = tk.Frame(self.root)
        btns.pack(fill="x", padx=10, pady=4)
        self.run_sel_btn = tk.Button(btns, text="Run Selected", command=self.run_selected)
        self.run_all_btn = tk.Button(btns, text="Run All", command=self.run_all)
        self.stop_btn = tk.Button(btns, text="Stop", command=self.stop, state="disabled")
        self.edit_btn = tk.Button(btns, text="Edit…", command=self.edit_selected)
        self.refresh_btn = tk.Button(btns, text="Refresh", command=self.refresh_scripts)
        self.clear_btn = tk.Button(btns, text="Clear Output", command=self.clear_output)
        for b in (self.run_sel_btn, self.run_all_btn, self.stop_btn, self.edit_btn,
                  self.refresh_btn, self.clear_btn):
            b.pack(side="left", padx=(0, 6))
        self.sudo_var = tk.BooleanVar(master=self.root, value=True)
        self.sudo_check = tk.Checkbutton(
            btns, text="Allow sudo password prompt", variable=self.sudo_var
        )
        self.sudo_check.pack(side="right")
        self.root_var = tk.BooleanVar(master=self.root, value=False)
        self.root_check = tk.Checkbutton(
            btns, text="Run as administrator", variable=self.root_var
        )
        self.root_check.pack(side="right", padx=(0, 10))

        # The status bar is packed first and anchored to the bottom so it always keeps
        # its space; the output box (which can shrink) gets whatever room is left.
        self.status = tk.Label(self.root, text="Ready", anchor="w")
        self.status.pack(side="bottom", fill="x", padx=10, pady=(0, 8))

        self.output = scrolledtext.ScrolledText(
            self.root, wrap="word", state="disabled", font=("Menlo", 11), height=6
        )
        self.output.pack(fill="both", expand=True, padx=10, pady=4)

        self.theme_name = None
        self._render_args()
        self._apply_theme()
        self.root.after(2000, self._watch_theme)
        self._fit_window()

    def _fit_window(self):
        """Pick an initial size that shows every control (including the status bar)
        and still fits the screen; the minimum size keeps the status bar visible."""
        self.root.update_idletasks()
        need_w = self.root.winfo_reqwidth()
        need_h = self.root.winfo_reqheight()
        usable_h = max(self.root.winfo_screenheight() - 120, 300)  # menu bar + Dock
        usable_w = max(self.root.winfo_screenwidth() - 40, 500)
        width = min(max(900, need_w), usable_w)
        height = min(max(700, need_h), usable_h)
        self.root.geometry(f"{width}x{height}")
        self.root.minsize(min(need_w, usable_w), min(need_h, usable_h))

    # ---- light / dark appearance -------------------------------------------
    def _detect_theme(self):
        """Return "dark" or "light" based on the current macOS appearance."""
        try:  # brightness of the system window background, as Tk is drawing it
            r, g, b = self.root.winfo_rgb("systemWindowBackgroundColor")
            return "dark" if (0.299 * r + 0.587 * g + 0.114 * b) / 65535 < 0.5 else "light"
        except tk.TclError:
            pass
        try:  # fallback: ask macOS directly
            res = subprocess.run(
                ["/usr/bin/defaults", "read", "-g", "AppleInterfaceStyle"],
                capture_output=True, text=True, timeout=2,
            )
            return "dark" if "dark" in res.stdout.lower() else "light"
        except Exception:
            return "light"

    def _apply_theme(self, force=False):
        name = self._detect_theme()
        if name == self.theme_name and not force:
            return
        self.theme_name = name
        t = THEMES[name]
        for w in (self.dir_title, self.dir_label, self.status):
            w.config(fg=t["fg"])
        self.dir_label.config(fg=t["info"])
        for w in (self.hist_frame, self.script_frame):
            w.config(fg=t["fg"])
        self.sudo_check.config(fg=t["fg"], activeforeground=t["fg"])
        self.root_check.config(fg=t["fg"], activeforeground=t["fg"])
        self.args_frame.config(fg=t["fg"])
        self._style_arg_widgets()
        for lb in (self.hist_list, self.script_list):
            lb.config(bg=t["list_bg"], fg=t["list_fg"],
                      selectbackground=t["sel_bg"], selectforeground=t["sel_fg"])
        self.output.config(bg=t["out_bg"], fg=t["out_fg"], insertbackground=t["out_fg"])
        self.output.tag_config("info", foreground=t["info"])
        self.output.tag_config("error", foreground=t["error"])

    def _watch_theme(self):
        """Pick up light/dark changes made in System Settings while the program is open."""
        try:
            self._apply_theme()
        finally:
            self.root.after(2000, self._watch_theme)

    # ---- helpers -----------------------------------------------------------
    def _append(self, text, tag=None):
        self.output.config(state="normal")
        self.output.insert("end", text, tag)
        self.output.see("end")
        self.output.config(state="disabled")

    def clear_output(self):
        self.output.config(state="normal")
        self.output.delete("1.0", "end")
        self.output.config(state="disabled")

    def _set_running(self, running):
        self.running = running
        state = "disabled" if running else "normal"
        for b in (self.run_sel_btn, self.run_all_btn, self.refresh_btn):
            b.config(state=state)
        self.stop_btn.config(state="normal" if running else "disabled")

    # ---- history ---------------------------------------------------------
    def _refresh_history_list(self):
        self.hist_list.delete(0, "end")
        for d in self.history:
            self.hist_list.insert("end", d)
        if self.history:
            self.hist_frame.pack(fill="x", padx=10, pady=4, before=self.script_frame)
            if self.directory in self.history:
                self.hist_list.selection_set(self.history.index(self.directory))
            elif self.directory is None:
                self.hist_list.selection_set(0)
        else:
            self.hist_frame.pack_forget()

    def _remember(self, directory):
        if directory in self.history:
            self.history.remove(directory)
        self.history.insert(0, directory)
        del self.history[MAX_HISTORY:]
        err = save_history(self.history)
        if err:
            self._append(f"Warning: could not save directory history: {err}\n", "error")
        self._refresh_history_list()

    def _on_history_pick(self, _event=None):
        sel = self.hist_list.curselection()
        if sel:
            self.open_directory(self.hist_list.get(sel[0]))

    def _on_history_right_click(self, event):
        """Select the row under the pointer and show the Open / Remove menu."""
        lb = self.hist_list
        if lb.size() == 0:
            return "break"
        idx = lb.nearest(event.y)
        bbox = lb.bbox(idx)
        # Ignore clicks in the empty space below the last row
        if not bbox or not (bbox[1] <= event.y <= bbox[1] + bbox[3]):
            return "break"
        lb.selection_clear(0, "end")
        lb.selection_set(idx)
        lb.activate(idx)
        try:
            self.hist_menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.hist_menu.grab_release()
        return "break"

    def _remove_selected_history(self, _event=None):
        """Remove the selected directory from the recent list (nothing is deleted on disk)."""
        sel = self.hist_list.curselection()
        if not sel:
            return "break"
        directory = self.hist_list.get(sel[0])
        if directory in self.history:
            self.history.remove(directory)
        err = save_history(self.history)
        if err:
            self._append(f"Warning: could not save directory history: {err}\n", "error")
        self._refresh_history_list()
        self.status.config(text=f"Removed from recent directories: {directory}")
        return "break"

    # ---- directory / script list -----------------------------------------
    def choose_directory(self):
        start = self.directory or (self.history[0] if self.history else str(Path.home()))
        chosen = filedialog.askdirectory(initialdir=start, title="Choose a directory of shell scripts")
        if chosen:
            self.open_directory(chosen)

    def open_directory(self, directory):
        if not os.path.isdir(directory):
            messagebox.showerror("Directory not found", f"{directory}\n\nThis directory no longer exists.")
            if directory in self.history:
                self.history.remove(directory)
                save_history(self.history)
                self._refresh_history_list()
            return
        self.directory = directory
        self.dir_label.config(text=directory)
        self.root.title(f"Shell Script Runner — {directory}")
        self.script_frame.config(text=f"Executable shell scripts in {directory}")
        self._append(f"\nSelected directory: {directory}\n", "info")
        if not os.access(directory, os.W_OK | os.X_OK):
            self._append(
                "Note: this directory is not writable, so logs will be saved to "
                f"{FALLBACK_LOG_DIR} instead.\n"
                f"  To save logs here, run in Terminal: chmod u+w '{directory}'\n",
                "error",
            )
        self.refresh_scripts()
        self._remember(directory)

    def refresh_scripts(self):
        if not self.directory:
            return
        scripts, errors, skipped = find_scripts(self.directory)
        self.script_list.delete(0, "end")
        for name in scripts:
            self.script_list.insert("end", name)
        for e in errors:
            self._append(e + "\n", "error")
        if skipped:
            self._append("Shell scripts skipped because they are not executable:\n", "error")
            for s in skipped:
                self._append(f"  {s}\n", "error")
        self._render_args()
        self.status.config(text=f"{len(scripts)} executable shell script(s) found")
        if not scripts and not errors and not skipped:
            self._append("No shell scripts found in this directory.\n", "info")
        elif not scripts:
            self._append("No executable shell scripts to list.\n", "info")

    # ---- editing (Open With) ---------------------------------------------
    def edit_selected(self):
        names = [self.script_list.get(i) for i in self.script_list.curselection()]
        if not names or not self.directory:
            messagebox.showinfo("Nothing selected", "Select one or more scripts to edit.")
            return
        paths = [os.path.join(self.directory, n) for n in names]
        # The application picker blocks until the user answers, so keep it off the GUI thread.
        threading.Thread(target=self._edit_worker, args=(paths,), daemon=True).start()

    def _edit_worker(self, paths):
        """Show the macOS application chooser, then open the scripts with the chosen app."""
        def out(text, tag=None):
            self.msgs.put(("out", text, tag))

        args = [OSASCRIPT]
        for line in CHOOSE_APP_APPLESCRIPT:
            args += ["-e", line]
        try:
            pick = subprocess.run(args, capture_output=True, text=True, timeout=3700)
        except FileNotFoundError:
            out("Edit is only available on macOS (osascript was not found).\n", "error")
            return
        except (OSError, subprocess.SubprocessError) as exc:
            out(f"Could not show the application chooser: {exc}\n", "error")
            return

        if pick.returncode != 0:
            err = (pick.stderr or "").strip()
            if "-128" in err or "cancel" in err.lower():  # user pressed Cancel
                self.msgs.put(("status", "Edit cancelled", None))
            else:
                out(f"Could not choose an application: {err or 'unknown error'}\n", "error")
            return

        app_path = pick.stdout.strip()
        if not app_path:
            out("No application was chosen.\n", "error")
            return
        app_name = os.path.basename(app_path.rstrip("/"))

        try:
            res = subprocess.run(
                [OPEN_CMD, "-a", app_path, *paths],
                capture_output=True, text=True, timeout=30,
            )
        except (OSError, subprocess.SubprocessError) as exc:
            out(f"Could not open the script(s) with {app_name}: {exc}\n", "error")
            return
        if res.returncode != 0:
            out(f"{app_name} could not open the script(s): {(res.stderr or '').strip()}\n", "error")
            return
        names = ", ".join(os.path.basename(p) for p in paths)
        out(f"Opened {names} with {app_name}\n", "info")

    # ---- script arguments --------------------------------------------------
    def _style_arg_widgets(self):
        t = THEMES[self.theme_name or "light"]
        for w, kind in self._arg_widgets:
            if kind == "label":
                w.config(fg=t["fg"])
            elif kind == "entry":
                w.config(bg=t["list_bg"], fg=t["list_fg"], insertbackground=t["list_fg"])

    def _arg_note(self, text):
        lbl = tk.Label(self.arg_body, text=text, anchor="w", justify="left", wraplength=820)
        lbl.pack(fill="x")
        self._arg_widgets.append((lbl, "label"))

    def _render_args(self):
        """Rebuild the Arguments panel for the current script selection."""
        if self.arg_body is not None:
            self.arg_body.destroy()
        self._arg_widgets = []
        self.arg_body = tk.Frame(self.args_frame)
        self.arg_body.pack(fill="x", padx=6, pady=(2, 6))
        sel = self.script_list.curselection()

        if not self.directory or not sel:
            self.args_frame.config(text="Arguments")
            self._arg_note("Select a script to see the arguments it needs.")
        elif len(sel) > 1:
            names = [self.script_list.get(i) for i in sel]
            self.args_frame.config(text=f"Arguments ({len(names)} scripts selected)")
            needy = []
            for n in names:
                count = len(parse_script_args(os.path.join(self.directory, n)))
                if count:
                    needy.append(f"{n} ({count})")
            note = (f"{len(names)} scripts selected. Each runs with its own saved arguments; "
                    "select a single script to edit them.")
            if needy:
                shown = ", ".join(needy[:8]) + (", …" if len(needy) > 8 else "")
                note += f"\nScripts that take arguments: {shown}"
            self._arg_note(note)
        else:
            self._build_arg_rows(self.script_list.get(sel[0]))
        self._style_arg_widgets()

    def _build_arg_rows(self, name):
        path = os.path.join(self.directory, name)
        specs = parse_script_args(path)
        body = self.arg_body
        suffix = " — runs as administrator" if script_wants_root(path) else ""
        if specs:
            self.args_frame.config(text=f"Arguments for {name}{suffix}")
            body.columnconfigure(1, weight=1)
            for row, spec in enumerate(specs):
                text = f"Argument {spec['num']}: {spec['desc']}"
                if spec["secret"]:
                    text += f"  (sent as ${SECRET_ENV_PREFIX}{spec['num']}, not on the command line)"
                lbl = tk.Label(body, text=text, anchor="w")
                lbl.grid(row=row, column=0, sticky="w", padx=(0, 10), pady=2)
                var = tk.StringVar(master=self.root, value=self._get_value(path, spec))
                ent = tk.Entry(body, textvariable=var, show="•" if spec["secret"] else "")
                ent.grid(row=row, column=1, sticky="ew", pady=2)
                ent.bind("<Return>", lambda e: self.run_selected())
                var.trace_add("write", lambda *_a, p=path, sp=spec, v=var:
                              self._set_value(p, sp, v.get()))
                self._arg_widgets += [(lbl, "label"), (ent, "entry")]
        else:
            self.args_frame.config(text=f"Arguments for {name}{suffix}")
            body.columnconfigure(1, weight=1)
            lbl = tk.Label(
                body, anchor="w",
                text='No "# argument N : description" comments found. '
                     "Optional arguments (quote any that contain spaces):",
            )
            lbl.grid(row=0, column=0, columnspan=2, sticky="w")
            var = tk.StringVar(master=self.root, value=self.arg_state.get(path, {}).get("free", ""))
            ent = tk.Entry(body, textvariable=var)
            ent.grid(row=1, column=0, columnspan=2, sticky="ew", pady=2)
            ent.bind("<Return>", lambda e: self.run_selected())
            var.trace_add("write", lambda *_a, p=path, v=var: self._set_free(p, v.get()))
            self._arg_widgets += [(lbl, "label"), (ent, "entry")]

    def _on_script_select(self, _event=None):
        self._render_args()
        self._grow_to_fit()

    def _grow_to_fit(self):
        """Make the window taller if the Arguments panel needs more room (never shrinks)."""
        self.root.update_idletasks()
        need = self.root.winfo_reqheight()
        usable = max(self.root.winfo_screenheight() - 120, 300)
        if need > self.root.winfo_height():
            self.root.geometry(f"{self.root.winfo_width()}x{min(need, usable)}")

    def _get_value(self, path, spec):
        if spec["secret"]:
            return self.secret_values.get(path, {}).get(spec["num"], "")
        return self.arg_state.get(path, {}).get("args", {}).get(spec["num"], "")

    def _set_value(self, path, spec, text):
        if spec["secret"]:  # kept in memory only
            self.secret_values.setdefault(path, {})[spec["num"]] = text
            return
        rec = self.arg_state.setdefault(path, {"args": {}, "free": ""})
        rec["args"][spec["num"]] = text
        self._schedule_arg_flush()

    def _set_free(self, path, text):
        rec = self.arg_state.setdefault(path, {"args": {}, "free": ""})
        rec["free"] = text
        self._schedule_arg_flush()

    def _schedule_arg_flush(self):
        self.arg_dirty = True
        if self._arg_flush_job:
            self.root.after_cancel(self._arg_flush_job)
        self._arg_flush_job = self.root.after(800, self._flush_arg_state)

    def _flush_arg_state(self):
        """Write saved (non-sensitive) arguments to disk if anything changed."""
        if self._arg_flush_job:
            try:
                self.root.after_cancel(self._arg_flush_job)
            except tk.TclError:
                pass
            self._arg_flush_job = None
        if not self.arg_dirty:
            return
        self.arg_dirty = False
        err = save_arg_state(self.arg_state)
        if err:
            self._append(f"Warning: could not save arguments: {err}\n", "error")

    def _resolve_args(self, name):
        """Return (args, shown_args, env, shown_env, problems) for running one script.
        Sensitive arguments are not put in args: their slot is left empty (so later arguments
        keep their numbers) and the value goes in env as SCRIPT_ARG_<N>. shown_* are for
        display only and never contain a sensitive value."""
        path = os.path.join(self.directory, name)
        specs = parse_script_args(path)
        if not specs:  # no declared arguments: use the free-form box, if anything is in it
            free = self.arg_state.get(path, {}).get("free", "")
            try:
                args = shlex.split(free)
            except ValueError as exc:
                return [], [], {}, [], [f"cannot read the arguments ({exc}); check for an unmatched quote"]
            return args, list(args), {}, [], []
        values, shown, env, shown_env, problems = {}, {}, {}, [], []
        for spec in specs:
            raw = self._get_value(path, spec)
            val = raw if spec["secret"] else raw.strip()
            num = spec["num"]
            if spec["secret"]:
                values[num] = shown[num] = ""        # keep the position, hide the value
                if val:
                    env[f"{SECRET_ENV_PREFIX}{num}"] = val
                    shown_env.append(f"{SECRET_ENV_PREFIX}{num}={MASK}")
            else:
                values[num] = shown[num] = val
            if not val.strip() and not spec["optional"]:
                problems.append(f"argument {num} ({spec['desc']}) is required")
        last = max(values)
        args = [values.get(i, "") for i in range(1, last + 1)]
        shown_list = [shown.get(i, "") for i in range(1, last + 1)]
        while args and args[-1] == "":  # drop trailing empty optional arguments
            args.pop()
            shown_list.pop()
        return args, shown_list, env, shown_env, problems

    # ---- running ---------------------------------------------------------
    def run_selected(self):
        names = [self.script_list.get(i) for i in self.script_list.curselection()]
        if not names:
            messagebox.showinfo("Nothing selected", "Select one or more scripts to run.")
            return
        self._start(names)

    def run_all(self):
        names = list(self.script_list.get(0, "end"))
        if not names:
            messagebox.showinfo("No scripts", "There are no scripts to run.")
            return
        self._start(names)

    def _start(self, names):
        if self.running or not self.directory:
            return
        plan, problems = {}, []
        for name in names:
            args, shown, env, shown_env, probs = self._resolve_args(name)
            problems += [f"{name}: {p}" for p in probs]
            as_root = self.root_var.get() or script_wants_root(os.path.join(self.directory, name))
            plan[name] = (args, shown, env, shown_env, as_root)
        if problems:
            messagebox.showwarning(
                "Arguments needed",
                "Fill in the required arguments before running:\n\n  "
                + "\n  ".join(problems)
                + "\n\nSelect a script in the list to enter its arguments.",
            )
            return
        self._flush_arg_state()
        self.stop_event.clear()
        self._set_running(True)
        threading.Thread(
            target=self._worker,
            # a run as administrator needs the password dialog, whatever the checkbox says
            args=(self.directory, names,
                  self.sudo_var.get() or any(p[4] for p in plan.values()), plan),
            daemon=True,
        ).start()

    def stop(self):
        self.stop_event.set()
        with self.proc_lock:
            proc = self.current_proc
            as_root = self.current_as_root
        if proc and proc.poll() is None:
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError, OSError):
                pass
            if as_root:  # part of the process group belongs to root; only root can stop it
                threading.Thread(target=self._stop_root, args=(proc,), daemon=True).start()
            else:
                threading.Thread(target=self._force_stop, args=(proc,), daemon=True).start()

    def _force_stop(self, proc):
        """Kill the script's process group if it is still running STOP_GRACE_SECONDS after the
        polite request (a script may trap or ignore SIGTERM)."""
        deadline = time.time() + STOP_GRACE_SECONDS
        while time.time() < deadline:
            if proc.poll() is not None:
                return
            time.sleep(0.1)
        try:
            os.killpg(proc.pid, signal.SIGKILL)
            self.msgs.put(("out", "The script did not stop when asked; it was force-killed.\n", "error"))
        except (ProcessLookupError, PermissionError, OSError):
            pass

    def _stop_root(self, proc):
        """Stop a script running as administrator by asking sudo to signal its whole process
        group (TERM first, then KILL if it is still running a few seconds later)."""
        kill = "/bin/kill" if os.path.exists("/bin/kill") else (shutil.which("kill") or "/bin/kill")
        for sig, grace in (("TERM", STOP_GRACE_SECONDS), ("KILL", 0.0)):
            if proc.poll() is not None:
                return
            try:
                res = subprocess.run(
                    [find_sudo(), "-A", kill, "-s", sig, "--", f"-{proc.pid}"],
                    env=self.run_env, stdin=subprocess.DEVNULL,
                    capture_output=True, text=True, timeout=300,
                )
                if res.returncode != 0 and proc.poll() is None:
                    self.msgs.put(("out", f"Could not stop the administrator script: "
                                          f"{(res.stderr or '').strip()}\n", "error"))
                    return
            except (OSError, subprocess.SubprocessError) as exc:
                self.msgs.put(("out", f"Could not stop the administrator script: {exc}\n", "error"))
                return
            deadline = time.time() + grace
            while time.time() < deadline and proc.poll() is None:
                time.sleep(0.1)

    def _make_sudo_helpers(self):
        """Create a temp dir with the askpass helper and sudo wrapper.
        Returns (tmp_dir, env) or raises OSError."""
        real_sudo = shutil.which("sudo") or "/usr/bin/sudo"
        tmp = tempfile.mkdtemp(prefix="scriptrunner_")
        try:
            askpass = os.path.join(tmp, "askpass.sh")
            shim_dir = os.path.join(tmp, "bin")
            os.mkdir(shim_dir)
            shim = os.path.join(shim_dir, "sudo")
            with open(askpass, "w", encoding="utf-8") as f:
                f.write(ASKPASS_SCRIPT)
            with open(shim, "w", encoding="utf-8") as f:
                f.write(SUDO_SHIM.replace("@REAL_SUDO@", real_sudo))
            os.chmod(askpass, 0o700)
            os.chmod(shim, 0o700)
        except OSError:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
        env = os.environ.copy()
        env["PATH"] = shim_dir + os.pathsep + env.get("PATH", "")
        env["SUDO_ASKPASS"] = askpass
        return tmp, env

    def _worker(self, directory, names, allow_sudo=True, plan=None):
        """Runs in a background thread; talks to the GUI only through self.msgs."""
        tmp_dir = None
        self.run_env = None
        if allow_sudo:
            try:
                tmp_dir, self.run_env = self._make_sudo_helpers()
            except OSError as exc:
                self.msgs.put((
                    "out",
                    f"Could not set up the sudo password prompt ({exc}); "
                    "scripts that call sudo will fail.\n",
                    "error",
                ))
        try:
            for name in names:
                if self.stop_event.is_set():
                    self.msgs.put(("out", "\nStopped before running remaining scripts.\n", "info"))
                    break
                args, shown, env, shown_env, as_root = (plan or {}).get(name, ([], [], {}, [], False))
                self._run_one(directory, name, args, shown, env, shown_env, as_root)
        except Exception as exc:  # last-resort safety net
            self.msgs.put(("out", f"Unexpected error: {exc!r}\n", "error"))
        finally:
            if tmp_dir:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            self.run_env = None
            self.msgs.put(("done", "", None))

    def _spawn(self, args, directory, script_env=None):
        env = dict(self.run_env if self.run_env is not None else os.environ)
        for key in [k for k in env if k.startswith(SECRET_ENV_PREFIX)]:
            del env[key]  # never pass on a stale value from the shell that launched us
        if script_env:
            env.update(script_env)
        return subprocess.Popen(
            args,
            cwd=directory,
            env=env,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            start_new_session=True,  # lets Stop kill the whole process group
        )

    def _run_one(self, directory, name, script_args=(), shown_args=(), script_env=None, shown_env=(),
                 as_root=False):
        path = os.path.join(directory, name)
        started = datetime.now()
        captured = []

        def emit(text, tag=None):
            captured.append(text)
            self.msgs.put(("out", text, tag))

        emit(f"\n=== {name}  [{started:%Y-%m-%d %H:%M:%S}] ===\n", "info")
        self.msgs.put(("status", f"Running {name}…", None))
        if shown_args:
            self.msgs.put(("out", f"Arguments: {format_args(shown_args)}\n", "info"))
        if shown_env:
            self.msgs.put(("out", f"Environment: {' '.join(shown_env)}\n", "info"))
        if as_root:
            self.msgs.put(("out", "Running as administrator (sudo)\n", "info"))

        returncode = None
        try:
            try:
                proc = self._spawn(
                    build_command(path, script_args, script_env, as_root,
                                  use_bash=as_root and not has_shebang(path)),
                    directory, script_env)
            except OSError as exc:
                if exc.errno == errno.ENOEXEC:
                    # No shebang line: fall back to bash
                    emit("(no valid shebang; running with /bin/bash)\n", "info")
                    proc = self._spawn(
                        build_command(path, script_args, script_env, as_root, use_bash=True),
                        directory, script_env)
                else:
                    raise

            with self.proc_lock:
                self.current_proc = proc
                self.current_as_root = as_root
            try:
                for line in proc.stdout:
                    emit(line)
                returncode = proc.wait()
            finally:
                with self.proc_lock:
                    self.current_proc = None
                    self.current_as_root = False
                if proc.stdout:
                    proc.stdout.close()

            if self.stop_event.is_set():
                emit("--- stopped by user ---\n", "error")
            emit(f"--- exit code {returncode} ---\n",
                 "info" if returncode == 0 else "error")

        except PermissionError as exc:
            emit(f"Permission denied running {name}: {exc}\n", "error")
        except FileNotFoundError as exc:
            emit(f"Could not run {name} (script or its interpreter not found): {exc}\n", "error")
        except OSError as exc:
            emit(f"Could not run {name}: {exc}\n", "error")

        # Save results beside the script
        self._save_log(directory, name, started, "".join(captured), returncode, shown_args, shown_env, as_root)

    def _save_log(self, directory, name, started, text, returncode, shown_args=(), shown_env=(),
                  as_root=False):
        stem = Path(name).stem
        base = f"{stem}_{started:%Y%m%d_%H%M%S}"
        arg_line = f"Arguments: {format_args(shown_args)}\n" if shown_args else ""
        if shown_env:
            arg_line += f"Environment: {' '.join(shown_env)}\n"
        if as_root:
            arg_line += "Run as:    administrator (sudo)\n"
        header = (
            f"Script:    {os.path.join(directory, name)}\n"
            f"{arg_line}"
            f"Started:   {started:%Y-%m-%d %H:%M:%S}\n"
            f"Finished:  {datetime.now():%Y-%m-%d %H:%M:%S}\n"
            f"Exit code: {returncode if returncode is not None else 'n/a (did not run)'}\n"
            f"{'-' * 60}\n"
        )
        content = header + text

        # 1) Preferred location: the same directory as the script
        try:
            log_path = self._write_log(directory, base, content)
            self.msgs.put(("out", f"Saved results to {log_path}\n", "info"))
            return
        except OSError as exc:
            self.msgs.put((
                "out",
                f"Could not save the log in {directory}: {exc}\n"
                "  (check the folder's permissions, or on macOS grant your editor/Python "
                "access under System Settings > Privacy & Security > Files and Folders)\n",
                "error",
            ))

        # 2) Fallback: a folder in your home directory that is always writable
        try:
            log_path = self._write_log(str(FALLBACK_LOG_DIR), base, content)
            self.msgs.put(("out", f"Saved results to fallback location instead: {log_path}\n", "info"))
        except OSError as exc:
            self.msgs.put(("out", f"Could not save results for {name} anywhere: {exc}\n", "error"))

    @staticmethod
    def _write_log(folder, base, content):
        """Create a new log file in folder (never overwrites) and return its path."""
        os.makedirs(folder, exist_ok=True)
        for n in range(100):
            log_path = os.path.join(folder, f"{base}{'' if n == 0 else f'_{n}'}.log")
            try:
                with open(log_path, "x", encoding="utf-8") as f:
                    f.write(content)
                return log_path
            except FileExistsError:
                continue
        raise OSError("could not find a free log file name")

    # ---- GUI queue pump --------------------------------------------------
    def _poll_queue(self):
        try:
            while True:
                kind, text, tag = self.msgs.get_nowait()
                if kind == "out":
                    self._append(text, tag)
                elif kind == "status":
                    self.status.config(text=text)
                elif kind == "done":
                    self._set_running(False)
                    self.status.config(text="Finished")
        except queue.Empty:
            pass
        self.root.after(50, self._poll_queue)


# --------------------------------------------------------------------------
# Main function
# --------------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="shell-script-runner",
        description="Run the executable shell scripts in a directory from a window, "
                    "with argument fields, live output and saved logs (macOS).",
    )
    parser.add_argument("--version", action="version", version=f"Shell Script Runner {__version__}")
    parser.parse_args(argv)

    root = tk.Tk()

    def report_error(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        print(text, file=sys.stderr)
        try:
            messagebox.showerror("Unexpected error", text[-1500:])
        except Exception:
            pass

    root.report_callback_exception = report_error
    app = App(root)

    def on_close():
        if app.running and not messagebox.askyesno(
            "Quit", "A script is still running. Stop it and quit?"
        ):
            return
        app.stop()
        app._flush_arg_state()
        root.destroy()

    root.protocol("WM_DELETE_WINDOW", on_close)
    root.mainloop()


# App initialization
if __name__ == "__main__":
    main()
