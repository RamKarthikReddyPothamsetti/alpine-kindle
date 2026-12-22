#!/bin/sh
# Builds bench.c for the Kindle:  ./bench.sh OUTPUT_FILE     then: scp it and the fonts' folder is /root/chalk/fonts there
set -e
cd "$(dirname "$0")/.."
T=$(cd ../../../tools && pwd); O=$(mktemp -d); trap 'rm -rf "$O"' EXIT
export ZIG_GLOBAL_CACHE_DIR="$T/zig-cache" ZIG_LOCAL_CACHE_DIR="$T/zig-cache"
zig() { "$T/zig-aarch64-macos-0.17.1/zig" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -static -std=c11 -D_GNU_SOURCE= -I../../app -I../../kit -I. -Ithird/libvterm/include "$@"; }
zig -Dmain=terminal_main -c terminal.c -o "$O/terminal.o"
zig -w -s -o "$1" test/bench.c "$O/terminal.o" draw.c vt.c third/libvterm/src/*.c ../../text/text.c ../../app/app.c ../../app/wire.c ../../kit/*.c -lm
