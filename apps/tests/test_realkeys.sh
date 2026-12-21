#!/bin/sh
# Builds and runs the tests for apps/realkeys.h under ASan and UBSan. Last line: "N checks, M failed".
set -u
HERE=$(cd "$(dirname "$0")" && pwd)
APPS=$(cd "$HERE/.." && pwd)
ROOT=$(cd "$APPS/.." && pwd)
mkdir -p "$ROOT/.tmp"
WORK=$(mktemp -d "$ROOT/.tmp/realkeys.XXXXXX") || exit 2
trap 'rm -rf "$WORK"' EXIT INT TERM
mkdir -p "$WORK/run"
BIN="$WORK/realkeys_test"
PIPE_DIR="$WORK/run/alpine"
if ! cc -std=c11 -Wall -Wextra -Werror -g -O1 -fsanitize=address,undefined -fno-omit-frame-pointer \
    -DRK_TEST_CLOCK -DRK_DIR="\"$PIPE_DIR\"" -o "$BIN" "$HERE/realkeys_test.c"; then
    echo "compile failed" >&2
    exit 1
fi
unset INK_SESSION_DIR
"$BIN" > "$WORK/main.out" 2>&1 || { cat "$WORK/main.out"; exit 1; }
# The folder can be moved by INK_SESSION_DIR (the stand-ins do): a second run of the same program, which says its own count.
INK_SESSION_DIR="$WORK/other" "$BIN" env "$WORK/other" > "$WORK/env.out" 2>&1 || { cat "$WORK/env.out"; exit 1; }
a=$(tail -1 "$WORK/main.out"); b=$(tail -1 "$WORK/env.out")
echo "$a" | awk -v b="$b" '{ split(b, y, " "); print ($1 + y[1]) " checks, " ($3 + y[3]) " failed" }'
