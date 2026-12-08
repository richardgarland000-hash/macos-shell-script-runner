#!/bin/bash
# Shows how a sensitive argument is handled.
# argument 1 : Username
# argument 2 : Password
#
# Because the description of argument 2 contains the word "Password", the runner
#   * masks the field,
#   * never saves the value to disk,
#   * does NOT put it on the command line (where other users could see it with `ps`), and
#   * hands it to the script in the environment variable SCRIPT_ARG_2.
# Argument 2's position on the command line stays empty, so later arguments keep their numbers.

username="$1"

# Read the secret from the environment; fall back to $2 so the script also works by hand:
#   ./03-sensitive-argument.sh alice 's3cret'
password="${SCRIPT_ARG_2:-$2}"

if [[ -z "$password" ]]; then
    echo "No password was provided." >&2
    exit 1
fi

echo "Username: $username"
# Never print a secret: the output is shown in the window and saved in the log file.
echo "Password received: yes (${#password} characters)"
echo "Command line of this process: $(ps -o args= -p $$)"
