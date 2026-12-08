# Changelog

All notable changes to this project are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-07

Initial release.

### Added

- Window that lists the executable shell scripts in a chosen directory, runs the selected
  scripts (or all of them, one after another), and shows their output live. A **Stop**
  button ends the running script and everything it started.
- A `.log` file for every run, saved next to the script, with a header recording the script,
  arguments, start and finish time, and exit code. Logs are never overwritten. If the
  directory is not writable the log goes to `~/Library/Logs/ShellScriptRunner/` instead.
- Recent directories: the last 10 directories are remembered and listed at startup when
  there is at least one. Double-click to open one; right-click (or press Delete) to remove it.
- **Edit…** button that opens the selected scripts in any application chosen from the
  standard macOS "Open With" chooser.
- Script arguments declared in the script itself with `# argument N : description`
  comments: one labeled field per argument, required arguments checked before the script
  starts, `(optional)` arguments, and values remembered per script. Scripts that declare
  nothing get a free-form box that understands shell quoting.
- Sensitive arguments (descriptions mentioning password, secret, token, PIN, API key or
  credential) are masked, never saved, kept off the command line, and passed to the script in
  the environment variable `SCRIPT_ARG_<N>`.
- `sudo` support: scripts that call `sudo` themselves get the standard macOS password dialog
  instead of failing for lack of a terminal (**Allow sudo password prompt**).
- Run as administrator: a `# run as : root` comment in a script, or the **Run as
  administrator** checkbox, starts a script through `sudo`, and **Stop** works on it.
- Automatic light and dark appearance, and a window that always keeps its status bar visible.
- `--version` and `--help` command-line options.
