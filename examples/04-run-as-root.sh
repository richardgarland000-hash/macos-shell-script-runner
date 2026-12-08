#!/bin/bash
# Shows a script that must run as root.
# run as : root
#
# The line above makes the runner start this script with `sudo`, using the standard macOS
# password dialog. (The "Run as administrator" checkbox does the same for any script.)

if [[ $EUID -ne 0 ]]; then
    echo "This script must be run as root." >&2
    exit 1
fi

echo "Running as: $(id -un) (uid $EUID)"
echo "Files created by this script would be owned by root."
