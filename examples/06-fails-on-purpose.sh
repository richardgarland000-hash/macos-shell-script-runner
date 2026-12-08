#!/bin/bash
# Shows how failures look: text on stderr appears in the output (stdout and stderr are
# merged), and a non-zero exit code is highlighted in red and recorded in the log.

echo "About to fail..."
echo "Something went wrong (this line goes to stderr)." >&2
exit 3
