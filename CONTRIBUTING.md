# Contributing to Shell Script Runner

Thanks for your interest! Bug reports, ideas, documentation fixes and pull requests are all welcome.

## Reporting problems

Open an issue and choose the **Bug report** form. Please include your macOS version, where your
Python came from (python.org or Homebrew), and the Python and Tk versions. The first line in the
app's output area shows both. **Remove any passwords or other secrets** from output you paste.

Security problems should *not* go in a public issue. See [SECURITY.md](SECURITY.md).

## Ground rules

- **One file, no dependencies.** The application is `script_runner.py` and uses only the Python standard library. Please do not add third-party packages.
- **Python 3.8+.** Do not use syntax or library features newer than 3.8.
- **Secrets stay secret.** Sensitive argument values must never reach a command line, a log, the saved-arguments file or the output area. Changes that touch argument handling need a test showing that.
- **Handle errors.** Reading files, starting processes and writing logs can all fail. Show the user a clear message instead of crashing.
- **Keep the window responsive.** Anything slow (running scripts, waiting for `sudo` or a dialog) belongs in a background thread; the window is only updated from the main thread through the message queue.
- **Match the look of the existing code**: PEP 8-style, short docstrings, comments that explain *why*.

## Development setup

```sh
git clone https://github.com/OWNER/shell-script-runner.git
cd shell-script-runner
```

Run the app: `python3 script_runner.py`

Run the tests:

```sh
# macOS
python3 -m pip install pytest
python3 -m pytest

# Linux: needs Tk and a virtual display
sudo apt-get install python3-tk python3-pytest xvfb shellcheck
xvfb-run -a python3 -m pytest
shellcheck examples/*.sh
```

GUI tests skip themselves when no display is available. Administrator-run tests use a fake
`sudo`, so they need no special privileges.

## Before you open a pull request

1. Add or update tests for what you changed.
2. Run the whole test suite (and `shellcheck examples/*.sh` if you touched an example).
3. Update the README if behaviour changed.
4. Add a line under an `## [Unreleased]` heading at the top of [CHANGELOG.md](CHANGELOG.md) (create the heading if it is missing). Keep a Changelog headings: Added, Changed, Fixed, Removed.
5. Fill in the pull request template.

## Checks that need a real Mac

The automated tests cannot cover the parts of the app that talk to macOS itself. If your change
touches them, please try the relevant items on a Mac and say so in the pull request:

- [ ] Starts without a warning with python.org Python and with Homebrew Python.
- [ ] Looks right in light mode and in dark mode, and updates when the appearance is switched while the app is open.
- [ ] **Choose Directory…**, the recent-directories list, and the right-click menu (Control-click and two-finger click both work).
- [ ] **Edit…** shows the Open With chooser; picking an app opens the script; Cancel does nothing harmful.
- [ ] A script that calls `sudo` internally shows the macOS password dialog; cancelling it fails cleanly.
- [ ] A script with `# run as : root` shows the dialog, runs as root, receives a sensitive argument, and **Stop** ends it.
- [ ] The window is fully usable on the smallest display you can test, with the status bar visible.

## Releasing (maintainers)

1. Change `__version__` in `script_runner.py` (the packaging and `--version` read it from there).
2. Rename the `## [Unreleased]` heading in `CHANGELOG.md` to the new version and date.
3. Run the tests: `tests/test_version.py` checks that the version and the changelog agree.
4. Tag the release (`git tag vX.Y.Z`) and publish it on GitHub.

Versions follow [Semantic Versioning](https://semver.org/).
