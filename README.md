# MacOS Shell Script Runner

**Run the shell scripts in a folder from a window — with argument fields, live output, saved logs, and a password dialog for `sudo`.**

![Version 1.0.0](https://img.shields.io/badge/version-1.0.0-blue)
![License MIT](https://img.shields.io/badge/license-MIT-green)
![Platform macOS](https://img.shields.io/badge/platform-macOS-lightgrey)
![Python 3.8+](https://img.shields.io/badge/python-3.8%2B-blue)
![Dependencies none](https://img.shields.io/badge/dependencies-none-brightgreen)

![Screenshot](assets/Screenshot.png)

Shell Script Runner is a small desktop app for macOS. Point it at a directory and it lists
the executable shell scripts there. Select one (or several), fill in the arguments the script
asks for, and click **Run**. The output appears live in the window, and a log of every run is
saved next to the script.

It is aimed at people who keep a folder of small administration or deployment scripts
(account setup, network configuration, disk images, FileVault, and so on) and want to run
them without opening Terminal, remembering argument order, or typing passwords on a command line.

It is one Python file that uses only the standard library (Tkinter). There is nothing to install
besides Python itself.

## Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Quick start](#quick-start)
- [Using the app](#using-the-app)
- [Writing scripts for the runner](#writing-scripts-for-the-runner)
  - [Which files are listed](#which-files-are-listed)
  - [Declaring arguments](#declaring-arguments)
  - [Optional arguments](#optional-arguments)
  - [Sensitive arguments (passwords)](#sensitive-arguments-passwords)
  - [Scripts that need root](#scripts-that-need-root)
  - [What a script can rely on](#what-a-script-can-rely-on)
  - [A complete example](#a-complete-example)
- [Logs](#logs)
- [Where the app keeps its data](#where-the-app-keeps-its-data)
- [Troubleshooting](#troubleshooting)
- [Security notes](#security-notes)
- [Limitations](#limitations)
- [Development](#development)
- [Contributing](#contributing)
- [Versioning](#versioning)
- [License](#license)

## Features

- **Script browser.** Lists the executable shell scripts in a directory (`sh`, `bash`, `zsh`, `dash`, `ksh`).
  Scripts that look like shell scripts but are missing the executable bit are reported, with the exact `chmod +x` command to fix them.
- **Run one, several or all.** Scripts run one after another. A **Stop** button asks the running script *and everything it started* to terminate, and force-kills them if they ignore it.
- **Live output** from standard output and standard error, with errors and exit codes highlighted.
- **A log for every run**, saved next to the script (or in a fallback folder if that is not writable), never overwriting an earlier log.
- **Recent directories.** The last 10 directories are remembered and shown at startup. Right-click one to remove it from the list.
- **Edit… (Open With).** Opens the selected scripts in any application, chosen from the standard macOS chooser.
- **Argument fields read from the script itself.** Add comments such as `# argument 1 : Username` and the app shows a labeled field for each, checks that required ones are filled in, and remembers the values.
- **Safe handling of passwords.** Arguments whose description mentions a password (or secret, token, PIN, API key, credential) are masked, are **never saved**, never appear on the command line, and reach the script through the environment variable `SCRIPT_ARG_<N>`.
- **`sudo` without a terminal.** Scripts that call `sudo` get the standard macOS password dialog instead of failing with *"a terminal is required to read the password"*.
- **Run as administrator.** A `# run as : root` comment in a script (or a checkbox) starts the script through `sudo` for scripts that expect to be run as root.
- **Light and dark mode**, following the macOS appearance automatically.
- **No dependencies, no installer, no network access.** The app never contacts the internet.

## Requirements

| | |
|---|---|
| **Operating system** | macOS. The app uses `/usr/bin/osascript`, `/usr/bin/open` and `/usr/bin/sudo`. The window itself also starts on other systems with Tk, which is how the automated tests run on Linux, but **Edit…** and the macOS password dialog need macOS. |
| **Python** | Python 3.8 or newer **with Tkinter 8.6 or newer** (see below). |

> **Use a current Python, not the one Apple ships.** The Python at `/usr/bin/python3` is linked
> to an old Tk (8.5) that often draws a blank or broken window on current versions of macOS.
> Install Python from [python.org](https://www.python.org/downloads/macos/) (Tkinter is included),
> or with Homebrew: `brew install python python-tk`.
>
> Check your Python with:
>
> ```sh
> python3 -c "import tkinter; print(tkinter.TkVersion)"
> ```
>
> It should print `8.6` or higher. The app also prints its Python and Tk versions in the output
> area at startup and warns if Tk is too old. If you launch it from VS Code, choose the
> interpreter with **Python: Select Interpreter**.

## Installation

### Run it directly from the source

```sh
git clone https://github.com/OWNER/shell-script-runner.git
cd shell-script-runner
python3 script_runner.py
```

(Or use **Code → Download ZIP** on GitHub, unzip it, and run `python3 script_runner.py` in that folder.)

### Install it as a command

```sh
cd shell-script-runner
python3 -m pip install .        # or: pipx install .
shell-script-runner
```

### Command-line options

```text
shell-script-runner --version   # print the version and exit
shell-script-runner --help      # print usage and exit
```

## Quick start

1. Start the app: `python3 script_runner.py`.
2. Click **Choose Directory…** and pick the [`examples`](examples) folder from this repository.
   If the scripts do not appear, run `chmod +x examples/*.sh` first.
3. Select `02-arguments.sh`. Two required fields and one optional field appear. Fill them in and click **Run Selected**.
4. Try `03-sensitive-argument.sh` (masked password field), `05-live-output.sh` and the **Stop** button, and `04-run-as-root.sh` (macOS password dialog).
5. Look in the examples folder: every run left a `.log` file there.

The [examples README](examples/README.md) lists what each example demonstrates.

## Using the app

```text
┌────────────────────────────────────────────────────────────────────────────┐
│ [Choose Directory…]  Selected directory: /Users/me/scripts                 │
│ ┌ Recent directories (double-click to open, right-click to remove) ──────┐ │
│ │ /Users/me/scripts                                                       │ │
│ └─────────────────────────────────────────────────────────────────────────┘ │
│ ┌ Executable shell scripts in /Users/me/scripts ─────────────────────────┐ │
│ │ configureNetwork.sh                                                     │ │
│ │ createUserAccount.sh                                                    │ │
│ └─────────────────────────────────────────────────────────────────────────┘ │
│ ┌ Arguments for createUserAccount.sh — runs as administrator ────────────┐ │
│ │ Argument 1: user Name      [ ______________________________ ]           │ │
│ │ Argument 2: password (sent as $SCRIPT_ARG_2 …)  [ •••••••• ]            │ │
│ └─────────────────────────────────────────────────────────────────────────┘ │
│ [Run Selected] [Run All] [Stop] [Edit…] [Refresh] [Clear Output]           │
│                       [ ] Run as administrator  [x] Allow sudo password …  │
│ ┌ output ──────────────────────────────────────────────────────────────┐   │
│ │ === createUserAccount.sh  [2026-12-07 10:15:02] ===                   │   │
│ │ Arguments: bob '' admin 'Bob Smith' 80                                │   │
│ │ Environment: SCRIPT_ARG_2=********                                    │   │
│ │ --- exit code 0 ---                                                   │   │
│ └───────────────────────────────────────────────────────────────────────┘   │
│ Finished                                                                    │
└────────────────────────────────────────────────────────────────────────────┘
```

*(Simplified layout. The real window follows the macOS look and your light or dark setting.)*

### Directories

- **Choose Directory…** opens a folder chooser. The chosen directory is shown at the top and in the window title.
- **Recent directories** lists the last 10 directories you opened, most recent first. The list appears at startup only if there is at least one. Directories that no longer exist are dropped automatically.
  - Double-click (or press Return) to open one.
  - Right-click (or Control-click) for **Open** and **Remove from list**. Delete or Backspace also removes the selected entry. Removing an entry never touches the directory itself.

### Scripts and buttons

| Control | What it does |
|---|---|
| **Script list** | The executable shell scripts in the directory. Select one or several (⌘-click, Shift-click). Double-click runs the selection. |
| **Run Selected** | Runs the selected scripts, one after another, in list order. |
| **Run All** | Runs every script in the list. |
| **Stop** | Asks the running script and everything it started to terminate (and force-kills them after 5 seconds if they ignore the request), and skips the remaining scripts. |
| **Edit…** | Shows the macOS **Open With** chooser and opens the selected scripts in the application you pick. The app does not remember the choice, since shell scripts are plain text and any editor will do. |
| **Refresh** | Re-reads the directory (after you create, rename or `chmod` scripts). |
| **Clear Output** | Empties the output area. Logs on disk are not affected. |
| **Run as administrator** | Runs every script in this run through `sudo`, even those without a `# run as : root` comment. See [Scripts that need root](#scripts-that-need-root). |
| **Allow sudo password prompt** | On by default. Lets scripts that call `sudo` themselves show the macOS password dialog. |

### The Arguments panel

Select a single script and the **Arguments** panel shows what it needs:

- A script that [declares its arguments](#declaring-arguments) gets one labeled field per argument. Required fields must be filled in before the script will start; if one is empty, a dialog lists what is missing and nothing runs.
- A script that declares none gets a single free-form box. Anything typed there is passed to the script, and quotes work as they do in a shell: `--name "My Folder" -v` becomes three arguments.
- Values are remembered per script and restored the next time. (Sensitive values are not. See below.)
- Press Return in any field to run the selected script.
- When several scripts are selected, each runs with its own saved arguments. Select a single script to edit them. **Run All** and multi-select runs are blocked until every script that needs required arguments has them.

### Output

The output area shows each script's standard output and standard error in the order they happen.
Blue lines are information from the app (script header, arguments, exit code 0); red lines are
problems (non-zero exit codes, warnings, errors). Each run is announced with the script name and start time:

```text
=== configureNetwork.sh  [2026-12-07 10:15:02] ===
Arguments: Classroom Classroom Wi-Fi 192.168.1.100 255.255.0.0 192.168.1.1 192.168.1.1 amaranthine.in
Running as administrator (sudo)
...script output...
--- exit code 0 ---
Saved results to /Users/me/scripts/configureNetwork_20261207_101502.log
```

## Writing scripts for the runner

Scripts are ordinary shell scripts. Everything below is optional: a plain script with no special
comments works too. The conventions only make the runner more helpful.

### Which files are listed

A file in the chosen directory is listed when **all** of these are true:

1. It is a regular file whose name does not start with a dot.
2. It has the **executable bit** (`chmod +x script.sh`).
3. It looks like a shell script: it has the extension `.sh`, `.bash`, `.zsh` or `.command`, **or** its first line is a shebang for a shell, such as `#!/bin/bash`, `#!/bin/zsh`, `#!/bin/sh`, `#! /usr/bin/env zsh`.

Files that pass 1 and 3 but not 2 are reported in the output with the command that fixes them.
Python, Ruby and other non-shell scripts are not listed. A script with no shebang line at all is run with `/bin/bash`.

### Declaring arguments

Add one comment line per argument, in the first 300 lines of the script:

```bash
#!/bin/bash
# argument 1 : Username
# argument 2 : Password
# argument 3 : Home directory (optional)
```

| Rule | Detail |
|---|---|
| **Format** | `#`, the word `argument` (or `arg`), the number, a separator (`:`, `=` or `-`), then the label shown next to the field. Capitalisation, spacing and indentation are free, so `     # Argument 1: Username` works. |
| **Numbers** | 1 to 50. Numbers map straight to `$1`, `$2`, … in your script. If you skip a number, that position is passed as an empty string. If a number is declared twice, the first one wins. |
| **Where** | The first 300 lines of the file. |
| **Not declarations** | Prose such as `# arguments : none`, `# argument one : …`, or usage examples inside other comments are ignored. |

Each value is passed to the script as **exactly one argument**, so values containing spaces work without quoting.
Trailing optional arguments that are left empty are not passed at all (so `$#` reflects what you actually provided).

### Optional arguments

If the label contains the word **optional** (for example `# argument 3 : Home directory (optional)`),
the field may be left empty. Every other declared argument is required, and the script will not
start until it is filled in.

### Sensitive arguments (passwords)

If the label contains any of these words — **password** (also *passwd*, *passphrase*), **secret**,
**token**, **PIN**, **API key**, **credential** — the argument is treated as sensitive:

| | Normal argument | Sensitive argument |
|---|---|---|
| Field | plain text | masked (`••••`) |
| Saved between runs | yes | **never** (kept in memory until you quit) |
| Placed on the command line | yes (`$1`, `$2`, …) | **no**. The position is passed empty. |
| How the script receives it | `$N` | environment variable **`SCRIPT_ARG_<N>`** |
| Shown in the output and the log | yes | as `SCRIPT_ARG_2=********` |

Read it like this in your script. The fallback to `$2` keeps the script usable when you run it by hand:

```bash
# argument 2 : Password
PASSWORD="${SCRIPT_ARG_2:-$2}"
```

Why not the command line? Anything on a command line can be read by other users of the same
Mac for as long as the process runs (`ps`), and ends up in shell history and logs. An environment
variable is readable only by you and root. Any `SCRIPT_ARG_*` variables inherited from the shell that
launched the app are removed, so a script only ever sees values typed in the window.

> **Your script must not defeat this.** Do not `echo` the password (the output is shown on screen and
> saved in the log), and be aware that passing it on to another command's command line (for example
> `dscl . passwd /Users/bob "$PASSWORD"`) makes it visible to `ps` for that command's lifetime.

### Scripts that need root

Many administration scripts must be run as root (`sudo ./script.sh`). There are two ways to have the runner do that:

1. **Per script:** add a marker comment near the top (first 300 lines):

   ```bash
   # run as : root
   ```

   `# run as: sudo`, `# requires : sudo` and `# requires : administrator` are accepted too. The Arguments panel then
   says *"runs as administrator"*.
2. **Per run:** tick **Run as administrator** to run every selected script that way.

The script is started as `sudo -A --preserve-env=SCRIPT_ARG_… -- /path/to/script args…`. `-A` makes `sudo`
ask for your password with the standard macOS dialog, because the runner has no terminal to ask in.
The `--preserve-env` list names exactly the sensitive-argument variables for that script (`sudo` clears the
rest of the environment by default). The password dialog is set up for administrator runs even if
**Allow sudo password prompt** is off.

Things to know:

- If you cancel the dialog, `sudo` reports *"no password was provided"*, the script is not run, and the failure is shown and logged.
- **Stop** works on administrator scripts: the runner asks `sudo` to terminate the script's whole process group, and force-kills it if it ignores the request. If more than a few minutes have passed since the first password entry, the dialog may appear again.
- Files the script creates are owned by root. The runner's own log files are still owned by you.
- Scripts that call `sudo` *inside* (for individual commands) do not need the marker. Leave **Allow sudo password prompt** on and the dialog appears when needed. The marker is for scripts that expect to *already be* root, typically ones that begin with `if [[ $EUID -ne 0 ]]; then … exit 1; fi`.
- If your `sudoers` configuration forbids preserving environment variables, administrator runs that use sensitive arguments fail with *"you are not allowed to preserve the environment"*. The default macOS administrator rule allows it.

### What a script can rely on

| | |
|---|---|
| **Working directory** | The script's own directory. |
| **Standard input** | Closed (`/dev/null`). Anything that waits for typed input (`read`, `sudo` without the dialog) gets end-of-file instead of hanging. Take input as arguments. |
| **Output** | Standard output and standard error are shown together, line by line, and saved to the log. A program that buffers its output (such as Python without `-u`) shows it when it flushes. |
| **Environment** | The app's environment, with `SCRIPT_ARG_<N>` for sensitive arguments. |
| **Exit code** | Shown in the output and written to the log. Zero is shown as success, anything else in red. |
| **Stopping** | **Stop** sends `SIGTERM` to the script's process group, then `SIGKILL` if anything is still running 5 seconds later. Scripts may `trap` `TERM` to clean up within that time. |

### A complete example

```bash
#!/bin/bash

# Name  : createUserAccount.sh
# Scope : Creates a user account on macOS.
# argument 1 : User name
# argument 2 : Password
# argument 3 : Account type (admin or standard)
# argument 4 : Full name
# run as : root

USERNAME="$1"
PASSWORD="${SCRIPT_ARG_2:-$2}"       # delivered in the environment by the runner
ACCOUNTTYPE="$3"
REALNAME="$4"

if [[ $EUID -ne 0 ]]; then
    echo "The script must be run as root." >&2
    exit 1
fi

echo "Creating $USERNAME ($ACCOUNTTYPE)"      # never echo the password
# ...
```

## Logs

Every run is saved as `<script name>_YYYYMMDD_HHMMSS.log` in the **same directory as the script**:

```text
Script:    /Users/me/scripts/createUserAccount.sh
Arguments: bob '' admin 'Bob Smith'
Environment: SCRIPT_ARG_2=********
Run as:    administrator (sudo)
Started:   2026-12-07 10:15:02
Finished:  2026-12-07 10:15:04
Exit code: 0
------------------------------------------------------------

...everything the script printed...
```

- The `Arguments`, `Environment` and `Run as` lines appear only when they apply. Sensitive values are always masked.
- An existing log is never overwritten (a run in the same second gets `_1`, `_2`, … added).
- If the directory is not writable, the app says so when you open it, and saves the log in `~/Library/Logs/ShellScriptRunner/` instead.
- If a script prints a secret, the log contains it. The app cannot know.

## Where the app keeps its data

| What | Where |
|---|---|
| Recent directories | `~/Library/Application Support/ShellScriptRunner/history.json` |
| Saved (non-sensitive) argument values | `~/Library/Application Support/ShellScriptRunner/arguments.json` (readable only by you) |
| Run logs | Next to each script, or `~/Library/Logs/ShellScriptRunner/` |
| Temporary `sudo` helper files | A private temporary folder, deleted when the run ends |

To reset the app, quit it and delete the `ShellScriptRunner` folder in `~/Library/Application Support/`.

## Troubleshooting

**The window is blank, or lists and buttons are missing.**
You are probably running Apple's built-in Python with its old Tk 8.5. Use Python from python.org or
Homebrew (see [Requirements](#requirements)). The first line in the output area shows the Tk version in use.

**My scripts are not listed.**
Check, in this order: the executable bit (`chmod +x script.sh`), the extension or shebang line (see
[Which files are listed](#which-files-are-listed)), and the red messages in the output area, which name
scripts that were skipped and why. Click **Refresh** after changing anything.

**"Operation not permitted" when a script changes files or settings.**
This is different from "Permission denied". On macOS it usually means the *app that launched the runner*
(Terminal, VS Code or Python) does not have **Full Disk Access**, or the item is protected by the system
(System Integrity Protection) or locked with the `uchg` flag. Adding `sudo` does not help; root is blocked
too. Grant access under **System Settings → Privacy & Security → Full Disk Access**, then quit and reopen the
launching app. The same setting (or **Files and Folders**) fixes "could not save the log" for folders such as Desktop and Documents.

**"sudo: a terminal is required to read the password".**
The script calls `sudo` but the helper is turned off, or it calls `/usr/bin/sudo` by its full path, which
bypasses the helper. Tick **Allow sudo password prompt**, or mark the script `# run as : root` and remove the
inner `sudo` calls.

**"sudo: sorry, you are not allowed to preserve the environment".**
`sudoers` forbids passing the sensitive-argument variables. Allow `SETENV` for the user in `sudoers`, or
avoid sensitive arguments for that script.

**The password dialog does not appear.**
It may be behind other windows. Look for it in the Dock. If you cancel it, the run fails with *"no password was provided"*.

**The script waits for input and seems stuck.**
It cannot: standard input is closed, so `read` returns immediately. Give the value as an argument instead.

**"Could not save the log in …".**
The directory is not writable, or macOS privacy settings block it. The log was saved to
`~/Library/Logs/ShellScriptRunner/` instead (the output says where).

**Edit… does nothing.**
Edit… is macOS only. If you cancel the chooser the status bar says *"Edit cancelled"*. If the chosen
application cannot open the file, the output area shows the error.

## Security notes

Shell Script Runner runs scripts with **your** privileges, and as root when you ask it to. It is not
a sandbox. Only run scripts you have read and trust.

What the app does to protect secrets:

- Sensitive arguments are kept off command lines, never written to disk by the app, masked everywhere they are displayed, and held only in memory until you quit.
- The saved-arguments file is created readable only by you.
- The password dialog is the standard macOS dialog (`osascript … display dialog … with hidden answer`). The runner never sees the password: the dialog hands it directly to `sudo`.
- The `sudo` helper files live in a private temporary folder (mode `0700`) and are deleted when the run ends.
- The app makes no network connections.

What it cannot do for you:

- **Non-sensitive arguments are not secret.** They are on the command line, saved in `arguments.json`, and written to the logs. The "sensitive" decision is made from the words in the argument's label, so label secret fields accordingly (for example, `Password`, not `Pass`).
- The script itself, and anything it starts, can read its environment. A script that prints, logs or forwards a secret defeats the protection.
- If a script passes a secret as an argument to another program, that program's command line is visible to `ps`.

Found a security problem? Please report it privately. See [SECURITY.md](SECURITY.md).

## Limitations

- macOS only for the full feature set (**Edit…**, the password dialog and the appearance detection use macOS tools).
- One run at a time. Scripts in a run execute sequentially.
- No terminal emulation. Programs that need a terminal (`top`, `vim`, interactive prompts) do not work; standard input is closed.
- Output is shown line by line, so a long-running program that prints without newlines shows nothing until it prints a newline.
- Only the first 300 lines of a script are read for `# argument` and `# run as` comments, and at most 50 arguments are supported.
- `sudo` calls inside a script that use an absolute path (`/usr/bin/sudo`) bypass the password helper.

## Development

Everything is in [`script_runner.py`](script_runner.py) (standard library only, Python 3.8+). Tests are in [`tests`](tests).

```sh
# macOS
python3 -m pip install pytest
python3 -m pytest

# Linux (what CI does): needs Tk, a virtual display and shellcheck
sudo apt-get install python3-tk python3-pytest xvfb shellcheck
xvfb-run -a python3 -m pytest
shellcheck examples/*.sh
```

The tests cover the script parsing, saved data, command construction, the window (driven headlessly),
the log files, and administrator runs using a fake `sudo`. The GUI tests are skipped automatically
when no display is available. See [CONTRIBUTING.md](CONTRIBUTING.md) for the checks that still need a real Mac.

Project layout:

```text
script_runner.py        the application (and the `shell-script-runner` entry point)
examples/               small example scripts, one per feature
tests/                  pytest suite
.github/                CI workflow, issue and pull request templates
pyproject.toml          packaging metadata (version is read from script_runner.__version__)
CHANGELOG.md            release notes
```

## Contributing

Bug reports, ideas and pull requests are welcome. Please read [CONTRIBUTING.md](CONTRIBUTING.md) first.

## Versioning

This project follows [Semantic Versioning](https://semver.org/). The current version is **1.0.0**;
see [CHANGELOG.md](CHANGELOG.md) for release notes. `shell-script-runner --version` prints the version.

## License

[MIT](LICENSE).
