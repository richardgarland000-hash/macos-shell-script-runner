# Security Policy

Shell Script Runner starts scripts with your privileges (and as root on request), and it
handles passwords typed into its window, so security reports are taken seriously.

## Supported versions

| Version | Supported |
|---|---|
| 1.0.x | Yes |

## Reporting a vulnerability

**Please do not open a public issue for a security problem.**

Use GitHub's private reporting: open the repository's **Security** tab and choose
**Report a vulnerability**. Include what you found, how to reproduce it, and what an attacker
could do with it. You can expect an acknowledgement, and a fix or an explanation, as soon as the
maintainers are able.

## What is in scope

- A sensitive value (a password, token, ...) reaching a command line, a log file, the saved-arguments file, the output area, or any other place the documentation says it does not go.
- The `sudo` helper (the password dialog and the temporary files it uses), including anything that lets another user or process read, replace or abuse them.
- Running a script as administrator when the user did not ask for it, or running something other than the selected script.
- Other ways a local user could gain access or privileges through the app.

## What is out of scope

- Scripts doing harmful things. The app runs the scripts you choose, with your privileges, by design. Only run scripts you trust.
- Secrets that a script itself prints, logs or passes to other programs.
- Non-sensitive arguments being visible in `ps`, saved in `arguments.json` or written to logs. This is documented behaviour; use a sensitive label (such as *Password*) for secrets.
