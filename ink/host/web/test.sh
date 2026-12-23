#!/bin/sh
# Web's half on the computer: our made-up pages in a real Chrome without a window, turned into dots and measured. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
python3 test/take.py "$T/pages" "$T/shots" > "$T/log" 2>&1 || { tail -5 "$T/log"; echo "1 checks, 1 failed"; exit 1; }
python3 test/test_dots.py "$T/shots"
