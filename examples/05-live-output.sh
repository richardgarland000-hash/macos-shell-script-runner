#!/bin/bash
# Prints one line per second so you can watch live output and try the Stop button.
# argument 1 : Seconds to run (optional)

seconds="${1:-10}"

if ! [[ "$seconds" =~ ^[0-9]+$ ]]; then
    echo "Seconds must be a whole number, got: '$seconds'" >&2
    exit 2
fi

trap 'echo "Received a stop request, cleaning up."; exit 130' TERM INT

for ((i = 1; i <= seconds; i++)); do
    echo "Tick $i of $seconds"
    sleep 1
done
echo "Done."
