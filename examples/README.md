# Example scripts

Small, harmless scripts for trying out Shell Script Runner. In the app, choose this
`examples` directory (or run `python3 script_runner.py` and pick it from **Choose Directory…**).

| Script | Shows |
|---|---|
| `01-hello.sh` | A plain script with no declared arguments (free-form arguments box) |
| `02-arguments.sh` | Declared arguments become labeled fields; required vs `(optional)` |
| `03-sensitive-argument.sh` | A password argument: masked, never saved, passed as `SCRIPT_ARG_2` |
| `04-run-as-root.sh` | The `# run as : root` marker and the macOS password dialog |
| `05-live-output.sh` | Live output, and the **Stop** button |
| `06-fails-on-purpose.sh` | stderr output, a non-zero exit code, and how it is logged |

Each run saves a `.log` file in this directory (these are ignored by git).

If the scripts do not appear in the list, they are probably missing the executable bit
(some download methods drop it). The app tells you the exact command; for all of them:

```sh
chmod +x examples/*.sh
```
