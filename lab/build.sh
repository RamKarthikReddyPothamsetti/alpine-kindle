#!/bin/sh
# Builds the Lab app and its pictures into lab/out/. Touches nothing on the Kindle.
set -e
cd "$(dirname "$0")"
ROOT=$(cd .. && pwd)
export ZIG_GLOBAL_CACHE_DIR="$ROOT/tools/zig-cache" ZIG_LOCAL_CACHE_DIR="$ROOT/tools/zig-cache"
mkdir -p out
"$ROOT/tools/zig-aarch64-macos-0.17.1/zig" cc -target arm-linux-musleabihf -mcpu=cortex_a9 -O2 -Wall -Wextra -Wno-missing-field-initializers -static -s -o out/lab lab.c
[ "$1" = code ] && exit 0

CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT
URL="file://$(pwd | sed 's/ /%20/g')/screens.html"
for d in page waiting bars; do
    "$CHROME" --headless=new --disable-gpu --no-first-run --user-data-dir="$TMP/$d" --force-device-scale-factor=1 --hide-scrollbars \
        --window-size=1072,1448 --screenshot="$TMP/$d.png" "$URL?d=$d" >/dev/null 2>&1 &
done
wait
# monow: one bit per pixel, 1 = black, leftmost pixel in the top bit
bits() { ffmpeg -v error -y -i "$1" ${3:+-vf "$3"} -f rawvideo -pix_fmt monow "out/$2.bit"; }
BW="format=gray,lut=y='if(gt(val,110),255,0)'"
bits ../design/desktop.png home
bits "$TMP/page.png" page
bits "$TMP/waiting.png" waiting
bits ../design/references/touch-the-sky-tubes-bw.png tubes "$BW"
bits "$TMP/bars.png" bar-none "crop=1072:96:0:0"
bits "$TMP/bars.png" bar-wipe "crop=1072:96:0:96"
bits "$TMP/bars.png" bar-flash "crop=1072:96:0:192"
ls -l out
