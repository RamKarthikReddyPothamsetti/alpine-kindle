#!/bin/sh
# Web's half on the computer: our made-up pages in a real Chrome without a window, turned into dots and measured; and the paper by itself. Last line: "N checks, M failed".
cd "$(dirname "$0")" || exit 2
T=$(mktemp -d) && trap 'rm -rf "$T"' EXIT
python3 test/take.py "$T/pages" "$T/shots" > "$T/log" 2>&1 || { tail -5 "$T/log"; echo "1 checks, 1 failed"; exit 1; }
python3 test/test_paper.py > "$T/1" 2>&1; A=$?
python3 test/test_dots.py "$T/shots" > "$T/2" 2>&1; B=$?
cat "$T/1" "$T/2"
set -- $(tail -1 "$T/1") $(tail -1 "$T/2")
echo "$(($1 + $5)) checks, $(($3 + $7)) failed"
exit $((A + B))
