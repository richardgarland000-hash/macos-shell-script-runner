#!/bin/bash
# Hello, world: the simplest script Shell Script Runner can run.
#
# This script has no "# argument N : ..." comments, so the Arguments panel shows one
# optional free-form box. Anything typed there is passed to the script
# (quote values that contain spaces, e.g.  one "two words" three).

echo "Hello from $(basename "$0")!"
echo "Running as user: $(id -un) (uid $(id -u))"
echo "Working directory: $(pwd)"
echo "Arguments received: $#"
for arg in "$@"; do
    echo "  [$arg]"
done
