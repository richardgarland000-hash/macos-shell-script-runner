#!/bin/bash
# Shows how declared arguments turn into labeled fields.
# Every line below that looks like "# argument N : description" becomes a field.
# argument 1 : Name
# argument 2 : Number of times to repeat
# argument 3 : Greeting (optional)
#
# Argument 3 says "optional" in its description, so it may be left empty.
# Arguments 1 and 2 are required: the runner will not start the script until they are filled in.

name="$1"
times="$2"
greeting="${3:-Hello}"

if ! [[ "$times" =~ ^[0-9]+$ ]]; then
    echo "Number of times must be a whole number, got: '$times'" >&2
    exit 2
fi

for ((i = 1; i <= times; i++)); do
    echo "$greeting, $name! ($i of $times)"
done
